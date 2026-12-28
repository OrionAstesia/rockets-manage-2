"""将 KSP 快照映射为未保存的航天器，供存档主页核对。"""

import math
from collections import Counter
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError

from core.models import Body
from services.ksp import Vessel
from services.orbital import period_text
from spaceflight.models import CraftType, Situation, Spacecraft

from .models import GameMode

MODES = {
    "CAREER": GameMode.CAREER,
    "SCIENCE_SANDBOX": GameMode.SCIENCE,
    "SANDBOX": GameMode.SANDBOX,
}
TYPES = {
    "Relay": CraftType.RELAY_SAT,
    "Probe": CraftType.PROBE,
    "Rover": CraftType.ROVER,
    "Station": CraftType.STATION,
    "Lander": CraftType.LANDER,
    "Ship": CraftType.OTHER,
}
IGNORED = {"Debris": "残骸", "SpaceObject": "太空物体", "Flag": "旗帜"}
SITUATIONS = {
    Situation.ORBITING, Situation.LANDED, Situation.SPLASHED,
    Situation.FLYING, Situation.ESCAPING,
}
# 只回退到已复验的原版编号。编号与 Body 主键无关。
REFS = {"0": "Kerbol", "1": "Kerbin", "2": "Mun", "3": "Minmus", "5": "Eve", "6": "Duna"}
STOCK = {
    "Kerbin", "Mun", "Minmus", "Moho", "Eve", "Gilly", "Duna", "Ike",
    "Dres", "Jool", "Laythe", "Vall", "Tylo", "Bop", "Pol", "Eeloo",
}
IDENTS = {f"Squad/{name}": name for name in STOCK}
IDENTS["Squad/Sun"] = "Kerbol"


@dataclass
class PreviewRow:
    raw: Vessel
    kind: str | None
    state: str | None
    body: str | None = None
    reasons: list[str] = field(default_factory=list)
    craft: Spacecraft | None = None
    period: str = "—"
    target: Spacecraft | None = None
    changes: list[tuple] = field(default_factory=list)
    selection: str = ""


def _body(orbit, bodies, stock_refs, reasons):
    ident = orbit.get("IDENT")
    ref = REFS.get(orbit.get("REF"))
    if ident:
        name = IDENTS.get(ident)
        if not name:
            reasons.append("无法识别天体标识。")
            return
        if ref and name != ref:
            reasons.append("天体标识与原版编号冲突。")
            return
    elif not ref:
        reasons.append("天体标识缺失，编号缺失或未知。")
        return
    elif not stock_refs:
        reasons.append("缺少 IDENT，请核对后勾选原版天体编号。")
        return
    else:
        name = ref
    if name not in bodies:
        reasons.append(f"项目中没有天体 {name}。")
    return bodies.get(name)


def _orbit(orbit, reasons):
    params = {}
    for key, attr, label in (
        ("SMA", "sma", "半长轴"),
        ("ECC", "eccentricity", "离心率"),
        ("INC", "inclination", "倾角"),
    ):
        try:
            value = float(orbit.get(key, ""))
        except ValueError:
            reasons.append(f"{label}缺失或格式错误。")
            continue
        if not math.isfinite(value):
            reasons.append(f"{label}必须为有限数值。")
        elif key == "SMA" and value <= 0:
            reasons.append("半长轴必须为正。")
        else:
            params[attr] = value
    return params


def _classify(raw, save, bodies, stock_refs, pids):
    fields = raw.fields
    kind = fields.get("type")
    state = fields.get("sit")
    craft_type = TYPES.get(kind)
    row = PreviewRow(
        raw, craft_type.label if craft_type else IGNORED.get(kind, kind),
        Situation(state).label if state in SITUATIONS else state,
    )
    errors = []
    body = _body(raw.orbit, bodies, stock_refs, errors)
    row.body = body.name if body else raw.orbit.get("IDENT") or raw.orbit.get("REF")
    if kind in IGNORED:
        row.reasons = [f"{IGNORED[kind]}不纳入航天器清单。"]
        return row

    if not raw.pid:
        errors.append("pid 缺失或无效。")
    elif pids[raw.pid] > 1:
        errors.append("文件内 pid 重复，整组跳过。")
    if not craft_type:
        errors.append("航天器类型缺失或不支持。")
    if state not in SITUATIONS:
        errors.append("运行状态缺失或不支持。")
    params = _orbit(raw.orbit, errors) if state == Situation.ORBITING else {}
    craft = Spacecraft(
        program=save, name=fields.get("name", ""), craft_type=craft_type,
        situation=state, body=body, crew_count=raw.crew_count, **params,
    )
    # 外键取自已查询的记录，类型和状态已单独检查。名称占用留给匹配阶段。
    try:
        craft.full_clean(
            exclude=["program", "body", "craft_type", "situation"], validate_unique=False,
        )
    except ValidationError as exc:
        for key, messages in exc.message_dict.items():
            errors.extend(f"{craft._meta.get_field(key).verbose_name} · {msg}" for msg in messages)
    if errors:
        row.reasons = errors
        return row
    try:
        row.period = period_text(craft)
    except (OverflowError, ValueError):
        row.reasons.append("轨道参数超出周期计算范围。")
        return row
    row.craft = craft
    if state != Situation.ORBITING:
        row.reasons.append("非环绕状态，同步时将清空半长轴、离心率和倾角。")
    return row


def build_preview(snapshot, save, *, stock_refs=False):
    header = snapshot.header
    title = header.get("Title", "")
    mode = header.get("Mode", "")
    warnings = []
    if save.name not in (title, title.removesuffix(f" ({mode})")):
        warnings.append("游戏标题与目标存档名称不符或缺失，请核对别名。")
    if MODES.get(mode) != save.game_mode:
        warnings.append("游戏模式与目标存档不符或无法识别。")

    bodies = Body.objects.in_bulk(field_name="name")
    pids = Counter(v.pid for v in snapshot.vessels)
    candidates, pending, ignored = [], [], {}
    for raw in snapshot.vessels:
        row = _classify(raw, save, bodies, stock_refs, pids)
        if raw.fields.get("type") in IGNORED:
            ignored.setdefault(row.kind, []).append(row)
        elif row.craft:
            candidates.append(row)
        else:
            pending.append(row)
    return {
        "save": save, "header": header, "mode": MODES[mode].label if mode in MODES else mode,
        "warnings": warnings, "stock_refs": stock_refs,
        "total": len(snapshot.vessels), "crew": sum(v.crew_count for v in snapshot.vessels),
        "candidates": candidates, "pending": pending, "ignored": ignored,
        "ignored_count": sum(map(len, ignored.values())),
    }
