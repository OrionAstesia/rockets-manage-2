"""按命名路由构造前台导航。只使用当前视图已经校验过的存档或火箭。"""

from django import template
from django.urls import reverse

register = template.Library()

# 入口路由、名称、图标业务键。模块的默认入口也可以是它的第一个子页面。
MODULES = (
    ("core:save_list", "存档", "saves"),
    ("parts:engine_list", "参考数据", "reference"),
    ("ops:schedule", "发射日程", "schedule"),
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

PAGE_CAPTIONS = {
    "core:save_list": "SAVE ARCHIVE",
    "ops:schedule": "LAUNCH SCHEDULE",
}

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
    for route, label, icon in entries:
        yield {
            "label": label, "icon": icon, "url": reverse(route, args=args),
            "active": route == active, "current": route == page,
        }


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
    if page == "ops:save_home":
        title = context["save"].name
    elif page == "fleet:rocket_detail":
        title = context["rocket"].name
    else:
        title = next((link["label"] for link in tabs or modules if link["current"]), "主页")
    return {
        "modules": modules, "tabs": tabs, "parents": parents, "title": title,
        "home_active": page == "core:home",
        "rocket_detail": page == "fleet:rocket_detail",
        "caption": PAGE_CAPTIONS.get(page),
        "add_label": ADD_LABELS.get(page),
    }
