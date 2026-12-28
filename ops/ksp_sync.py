"""根据同一快照和当前数据库生成差异。确认时在事务内重算，不接受客户端字段值。"""

import hashlib
import json
import math
from collections import Counter

from django.core import signing
from django.db import transaction
from django.utils import timezone

from spaceflight.models import Spacecraft

from .ksp import build_preview
from .models import Save

MANAGED = (
    "name", "craft_type", "body", "situation", "crew_count",
    "sma", "eccentricity", "inclination",
)
SALT = "ops.ksp.sync"
MAX_AGE = 15 * 60


class SyncError(ValueError):
    """可展示给玩家的同步错误。"""


def _display(craft, field):
    value = getattr(craft, field)
    if value is None:
        return "空"
    if field in ("craft_type", "situation"):
        return getattr(craft, f"get_{field}_display")()
    return str(value)


def _match(row, by_pid, by_name, names, occupied):
    name = row.craft.name
    target = by_pid.get(row.raw.pid)
    owner = by_name.get(name)
    if names[name] > 1:
        row.reasons = ["本批航天器重名，请调整名称后重新预览。"]
        return "conflict"
    if name in occupied:
        row.reasons = ["其他存档已占用此名称。"]
        return "conflict"
    if owner and owner != target:
        if target or owner.ksp_pid:
            row.reasons = ["当前存档的其他航天器已占用此名称，无法自动合并。"]
            return "conflict"
        target = owner

    if target is None:
        return "add"
    row.target = target
    if error := target.source_error():
        row.reasons = [error, "请先在主页核对并修正来源。"]
        return "pending"
    for field in MANAGED:
        if getattr(target, field) != getattr(row.craft, field):
            row.changes.append((
                Spacecraft._meta.get_field(field).verbose_name,
                _display(target, field), _display(row.craft, field),
            ))
    if not target.ksp_pid:
        row.reasons.insert(0, "绑定当前存档的同名手工记录，保留备注、在役状态和来源。")
        return "bind"
    if row.changes:
        return "update"
    row.reasons = []
    return "unchanged"


def _check_time(preview):
    save = preview["save"]
    try:
        ut = float(preview["header"].get("UT", ""))
    except ValueError:
        ut = None
    if ut is None or not math.isfinite(ut) or ut < 0:
        preview["warnings"].append("游戏 UT 缺失或无效，无法判断是否回档。")
        return None
    if save.ksp_last_ut is not None and ut < save.ksp_last_ut:
        preview["warnings"].append("游戏 UT 早于上次同步，所选记录将回到较早的状态。")
    elif save.ksp_synced_at and save.ksp_last_ut is None:
        preview["warnings"].append("上次同步的 UT 未知，无法判断是否回档。")
    return ut


def plan_sync(snapshot, save, stock_refs, *, lock=False):
    preview = build_preview(snapshot, save, stock_refs=stock_refs)
    preview["ut"] = _check_time(preview)
    fleet = save.spacecraft.select_related("body", "source_flight")
    if lock:
        fleet = fleet.select_for_update(of=("self",))
    by_name = {craft.name: craft for craft in fleet}
    by_pid = {craft.ksp_pid: craft for craft in by_name.values() if craft.ksp_pid}
    names = Counter(row.craft.name for row in preview["candidates"])
    # 跨档只查询本批名称是否被占用。
    occupied = set(Spacecraft.objects.exclude(program=save).filter(
        name__in=names.keys(),
    ).values_list("name", flat=True))
    for group in ("add", "update", "bind", "conflict", "unchanged"):
        preview[group] = []
    options = {}
    for row in preview["candidates"]:
        group = _match(row, by_pid, by_name, names, occupied)
        preview[group].append(row)
        if group in ("add", "update", "bind"):
            row.selection = f"{group}:{row.raw.pid}"
            options[row.selection] = row

    # 必须使用完整标识集合。被过滤或校验失败的对象仍可能在游戏中。
    seen = {v.pid for v in snapshot.vessels}
    preview["missing"] = []
    if (options or preview["unchanged"]) and None not in seen and not preview["warnings"]:
        preview["missing"] = [obj for pid, obj in by_pid.items() if pid not in seen]
    preview["options"] = options
    return preview


def _fingerprint(plan, digest):
    save = plan["save"]
    state = [
        digest, plan["stock_refs"], save.pk, save.name, save.game_mode,
        save.ksp_last_ut, save.ksp_synced_at, plan["warnings"],
        [(obj.pk, obj.ksp_pid, obj.name) for obj in plan["missing"]],
    ]
    for row in plan["candidates"]:
        # 连同手工字段检查并发编辑，只把摘要送往浏览器。
        old = row.target
        prior = [f.value_from_object(old) for f in old._meta.fields] if old else None
        body = row.craft.body
        state.append([
            row.raw.pid, row.selection, row.changes, row.reasons, prior,
            [Spacecraft._meta.get_field(field).value_from_object(row.craft) for field in MANAGED],
            body.name, body.radius, body.mu,
        ])
    data = json.dumps(state, ensure_ascii=False, default=str).encode()
    return hashlib.sha256(data).hexdigest()


def preview_token(plan, digest):
    return signing.dumps(_fingerprint(plan, digest), salt=SALT)


@transaction.atomic
def confirm_sync(snapshot, pk, stock_refs, digest, token, selected, acknowledged):
    try:
        expected = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature:
        raise SyncError("预览已过期或无效，请重新预览。") from None
    try:
        save = Save.objects.select_for_update().get(pk=pk)
    except Save.DoesNotExist:
        raise SyncError("目标存档已不存在，请返回存档列表。") from None
    plan = plan_sync(snapshot, save, stock_refs, lock=True)
    if expected != _fingerprint(plan, digest):
        raise SyncError("文件、目标存档或数据已变化，请重新预览。")
    if plan["warnings"] and not acknowledged:
        raise SyncError("请先核对快照时间与目标存档。")
    options = plan["options"]
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= options.keys():
        raise SyncError("所选记录无效，请重新预览。")

    counts = Counter()
    for key in selected:
        row = options[key]
        craft = row.target or row.craft
        if row.target:
            for field in MANAGED:
                setattr(craft, field, getattr(row.craft, field))
        craft.ksp_pid = row.raw.pid
        craft.full_clean()
        if row.target:
            craft.save(update_fields=(*MANAGED, "ksp_pid"))
        else:
            craft.save(force_insert=True)
        counts[key.split(":")[0]] += 1

    save.ksp_last_ut = plan["ut"]
    save.ksp_synced_at = timezone.now()
    save.save(update_fields=["ksp_last_ut", "ksp_synced_at"])
    counts["skipped"] = plan["total"] - len(selected)
    return counts
