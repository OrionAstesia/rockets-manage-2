"""模板只提供业务键，内联 SVG 的路径全部来自项目内的固定映射。"""

from functools import lru_cache

from django import template
from django.conf import settings
from django.utils.safestring import mark_safe

from fleet.models import PayloadType
from spaceflight.models import CraftType

register = template.Library()

TABLER = settings.BASE_DIR / "static/vendor/tabler-icons"
SPACE = settings.BASE_DIR / "static/icons/space"

ICONS = {
    "close": TABLER / "x.svg",
    "edit": TABLER / "pencil.svg",
    "copy": TABLER / "copy.svg",
    "delete": TABLER / "trash.svg",
    "more": TABLER / "dots.svg",
    "up": TABLER / "arrow-up.svg",
    "down": TABLER / "arrow-down.svg",
    "renumber": TABLER / "list-numbers.svg",
    "planned": TABLER / "clock.svg",
    "cancel": TABLER / "ban.svg",
    "restore": TABLER / "restore.svg",
    "success": TABLER / "circle-check.svg",
    "warning": TABLER / "alert-triangle.svg",
    "info": TABLER / "info-circle.svg",
    "error": TABLER / "alert-circle.svg",
    "retired": TABLER / "circle-minus.svg",
    "save": TABLER / "check.svg",
    "calculate": TABLER / "calculator.svg",
    "mass": TABLER / "weight.svg",
    "thrust": TABLER / "flame.svg",
    "twr": TABLER / "gauge.svg",
    "total_dv": TABLER / "sum.svg",
    "stages": TABLER / "stack-2.svg",
    "retry": TABLER / "refresh.svg",
    "plan": TABLER / "calendar-plus.svg",
    "destroyed": TABLER / "flame.svg",
    "open_menu": TABLER / "menu-2.svg",
    "close_menu": TABLER / "x.svg",
    "collapse": TABLER / "layout-sidebar-left-collapse.svg",
    "expand": TABLER / "layout-sidebar-left-expand.svg",
    "engines": TABLER / "engine.svg",
    "tanks": TABLER / "barrel.svg",
    "instruments": TABLER / "flask.svg",
    "bodies": TABLER / "world.svg",
    "brand": TABLER / "planet.svg",
    "saves": TABLER / "folder.svg",
    "reference": TABLER / "database.svg",
    "schedule": TABLER / "calendar-event.svg",
    "save_home": TABLER / "layout-dashboard.svg",
    "rockets": TABLER / "rocket.svg",
    "payloads": TABLER / "package.svg",
    "sites": TABLER / "map-pin.svg",
    "flights": TABLER / "clipboard-list.svg",
    "spacecraft": TABLER / "satellite.svg",
    "add": TABLER / "plus.svg",
    "light": TABLER / "sun.svg",
    "dark": TABLER / "moon.svg",
}
CRAFT_ICONS = {
    CraftType.STATION: SPACE / "station.svg",
    CraftType.PROBE: SPACE / "probe.svg",
    CraftType.RELAY_SAT: SPACE / "relay-sat.svg",
    CraftType.ROVER: SPACE / "rover.svg",
    CraftType.LANDER: SPACE / "lander.svg",
    CraftType.CREWED: SPACE / "crewed.svg",
    CraftType.OTHER: SPACE / "other.svg",
}
PAYLOAD_ICONS = {
    PayloadType.CREW_CAPSULE: CRAFT_ICONS[CraftType.CREWED],
    PayloadType.CARGO: ICONS["payloads"],
    PayloadType.SATELLITE: ICONS["spacecraft"],
    PayloadType.PROBE: CRAFT_ICONS[CraftType.PROBE],
    PayloadType.LANDER: CRAFT_ICONS[CraftType.LANDER],
    PayloadType.OTHER: CRAFT_ICONS[CraftType.OTHER],
}


@lru_cache(maxsize=None)
def _svg(path):
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    # 仅信任上述已审核的本地文件。名称和类型等用户数据不拼入 HTML。
    return mark_safe(source.strip().replace('<svg', '<svg aria-hidden="true" focusable="false"', 1))


@register.simple_tag
def icon(name, kind=None):
    """图标只作装饰，模板同时提供可见名称或按钮标签。"""
    if name == "craft":
        path = CRAFT_ICONS.get(kind)
        return (path and _svg(path)) or _svg(ICONS["spacecraft"])
    if name == "payload":
        path = PAYLOAD_ICONS.get(kind)
        return (path and _svg(path)) or _svg(ICONS["payloads"])
    return _svg(ICONS[name]) if name in ICONS else ""
