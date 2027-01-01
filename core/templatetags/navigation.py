"""按命名路由构造前台导航。只使用当前视图已经校验过的存档或火箭。"""

from django import template
from django.urls import reverse

register = template.Library()

# 首页与侧栏共用入口、顺序和名称。图标键也用于选择首页线稿。
MODULES = (
    ("core:save_list", "存档", "saves", "SAVE ARCHIVE", "管理发射任务、航天器和火箭"),
    ("parts:engine_list", "参考数据", "reference", "REFERENCE", "查阅引擎、燃料罐、科学设备和天体"),
    ("ops:schedule", "发射日程", "schedule", "LAUNCH SCHEDULE", "查看跨存档的待发任务"),
)
SAVE_TABS = (
    ("ops:save_home", "存档主页", "save_home"),
    ("ops:save_rockets", "火箭", "rockets"),
    ("ops:save_payloads", "载荷", "payloads"),
    ("ops:save_sites", "发射场", "sites"),
)
REFERENCE_TABS = (
    ("parts:engine_list", "引擎", "engines"),
    ("parts:fueltank_list", "燃料罐", "tanks"),
    ("parts:instrument_list", "科学设备", "instruments"),
    ("parts:body_list", "天体", "bodies"),
)

ADD_LABELS = {
    "core:save_list": "新增存档",
    "ops:save_rockets": "新增火箭",
    "ops:save_payloads": "新增载荷",
    "ops:save_sites": "新增发射场",
    "fleet:rocket_detail": "新增一级",
    "parts:engine_list": "新增引擎",
    "parts:fueltank_list": "新增燃料罐",
    "parts:instrument_list": "新增科学设备",
}


def _links(entries, active, page, *args):
    for route, label, icon, *details in entries:
        link = {
            "label": label, "icon": icon, "url": reverse(route, args=args),
            "active": route == active, "current": route == page,
        }
        if details:
            link["caption"], link["description"] = details
        yield link


@register.simple_tag(takes_context=True)
def navigation(context):
    page = context["request"].resolver_match.view_name
    if page == "ops:save_by_name":
        page = "ops:save_home"

    module = page
    tabs = []
    parents = []
    if page != "core:home":
        parents.append(("主页", reverse("core:home")))

    if page.startswith("parts:"):
        module = "parts:engine_list"
        tabs = list(_links(REFERENCE_TABS, page, page))
        parents.append(("参考数据", reverse(module)))
    elif page == "fleet:rocket_detail" or page.startswith("ops:save_"):
        module = "core:save_list"
        save = context["save"]
        tab = "ops:save_rockets" if page == "fleet:rocket_detail" else page
        tabs = list(_links(SAVE_TABS, tab, page, save.pk))
        parents.append(("存档", reverse(module)))
        if page != "ops:save_home":
            parents.append((save.name, reverse("ops:save_home", args=[save.pk])))
        if page == "fleet:rocket_detail":
            parents.append(("火箭", reverse(tab, args=[save.pk])))

    modules = list(_links(MODULES, module, page))
    current = next((link for link in tabs or modules if link["current"]), {})
    if page == "ops:save_home":
        title = context["save"].name
    elif page == "fleet:rocket_detail":
        title = context["rocket"].name
    else:
        title = current.get("label", "主页")
    return {
        "modules": modules, "tabs": tabs, "parents": parents, "title": title,
        "home_active": page == "core:home",
        "rocket_detail": page == "fleet:rocket_detail",
        "caption": "WORKSPACE" if page == "core:home" else current.get("caption"),
        "add_label": ADD_LABELS.get(page),
    }
