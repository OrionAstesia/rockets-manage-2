"""KSP ConfigNode 存档的只读投影。仅保留档头和直属航天器所需的字段。"""

from dataclasses import dataclass, field
from functools import cached_property
from io import TextIOWrapper
from uuid import UUID

MAX_BYTES = 64 * 1024 * 1024


class SaveFileError(ValueError):
    """可直接向玩家显示的文件错误，不包含存档内容。"""


@dataclass
class Vessel:
    fields: dict = field(default_factory=dict)
    orbit: dict = field(default_factory=dict)
    crew_count: int = 0

    @cached_property
    def pid(self):
        try:
            return UUID(self.fields.get("pid", "")).hex
        except ValueError:
            return None


@dataclass
class Snapshot:
    header: dict = field(default_factory=dict)
    vessels: list[Vessel] = field(default_factory=list)


def read_snapshot(upload):
    if not upload.name.lower().endswith(".sfs"):
        raise SaveFileError("请选择扩展名为 .sfs 的游戏存档。")
    # Django 的内存与临时文件上传均支持 seek。独立核对实际字节数。
    source = upload.file
    if (upload.size or 0) > MAX_BYTES or source.seek(0, 2) > MAX_BYTES:
        raise SaveFileError("文件超过 64 MiB，请重新选择较小的存档。")
    source.seek(0)
    lines = TextIOWrapper(source, encoding="utf-8-sig", newline=None)
    try:
        return _parse(lines)
    except UnicodeDecodeError:
        raise SaveFileError("无法按 UTF-8 读取，请重新选择完整的 .sfs 文件。") from None
    finally:
        lines.detach()  # 上传文件由 Django 在请求结束时释放。


def _parse(lines):
    snapshot = Snapshot()
    stack = []
    pending = None
    games = states = 0
    flight = ["GAME", "FLIGHTSTATE"]
    vessel = flight + ["VESSEL"]
    orbit = vessel + ["ORBIT"]
    part = vessel + ["PART"]

    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        if pending is not None and line == "{":
            stack.append(pending)
            pending = None
            if stack == ["GAME"]:
                games += 1
            elif stack == flight:
                states += 1
            elif stack == vessel:
                current = Vessel()
                snapshot.vessels.append(current)
        elif pending is not None or line == "{" or (line == "}" and not stack):
            raise SaveFileError(f"第 {number} 行节点或括号不匹配，请重新选择完整存档。")
        elif line == "}":
            stack.pop()
        elif "=" not in line:
            pending = line
        elif not stack:
            raise SaveFileError(f"第 {number} 行不在存档节点内，请重新选择完整存档。")
        elif len(stack) <= 4:
            key, value = line.split("=", 1)
            key = key.strip()
            if stack == ["GAME"] and key in ("Title", "Mode", "version"):
                snapshot.header[key] = value.strip()
            elif stack == flight and key == "UT":
                snapshot.header[key] = value.strip()
            elif stack == vessel and key in ("pid", "name", "type", "sit"):
                current.fields[key] = value.strip()
            elif stack == orbit and key in ("IDENT", "REF", "SMA", "ECC", "INC"):
                current.orbit[key] = value.strip()
            elif stack == part and key == "crew" and value.strip():
                current.crew_count += 1

    if stack or pending is not None:
        raise SaveFileError("存档不完整，节点或括号未闭合，请重新选择完整存档。")
    if games != 1 or states != 1:
        raise SaveFileError("存档必须包含唯一的 GAME 和直属 FLIGHTSTATE 节点。")
    return snapshot
