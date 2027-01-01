"""界面外壳测试，覆盖主题与图标、弹窗、悬浮按钮及空状态文案
（文档 12 第 8.2 节、文档 13 第 5 节、文档 15、16 和 18）。

这些断言只看 HTML 外壳，不碰业务逻辑，所以集中放在这里；各 app 的 tests.py 只测自己的增删改。
"""

import re
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from core.models import Body
from core.templatetags.icons import CRAFT_ICONS, ICONS, PAYLOAD_ICONS, icon
from fleet.models import PayloadType, Rocket, RocketStage
from ops.models import FlightLog, FlightState, Save
from spaceflight.models import CraftType, Site, Situation, Spacecraft


def app_css():
    return Path(finders.find("css/app.css")).read_text(encoding="utf-8")


def css_block(css, selector):
    """取出项目样式里某个选择器的声明块（用来断言关键声明在位）。

    只看「有没有这几条声明」，不比较整块 CSS 的写法，所以调整顺序/缩进/换行都不会误报。
    """
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return match.group(1) if match else ""


class ThemeTests(TestCase):
    def test_dark_default_and_local_assets(self):
        html = self.client.get(reverse("core:save_list")).content.decode()
        self.assertIn('data-bs-theme="dark"', html)
        self.assertIn('id="theme-toggle"', html)
        self.assertNotRegex(html, r'(?:src|href)="(?:https?:)?//')
        styles = ["vendor/tabler-core/tabler.min.css", "css/app.css"]
        self.assertLess(html.index("js/theme.js"), html.index(styles[0]))
        self.assertLess(html.index(styles[0]), html.index(styles[1]))
        for asset in ["js/theme.js", "js/navigation.js", "js/actions.js", *styles]:
            self.assertIn(asset, html)
            self.assertTrue(finders.find(asset), asset)
        fonts = re.findall(r'url\("\.\./(vendor/[^"]+\.woff2)"\)', app_css())
        self.assertEqual(len(fonts), 2)
        for font in fonts:
            self.assertEqual(Path(finders.find(font)).read_bytes()[:4], b"wOF2")

    def test_icons_are_local_and_complete(self):
        self.assertEqual(set(CRAFT_ICONS), set(CraftType.values))
        self.assertEqual(set(PAYLOAD_ICONS), set(PayloadType.values))
        for path in {*ICONS.values(), *CRAFT_ICONS.values(), *PAYLOAD_ICONS.values()}:
            with self.subTest(path=path):
                svg = path.read_text(encoding="utf-8")
                self.assertIn('viewBox="0 0 24 24"', svg)
                self.assertIn('stroke="currentColor"', svg)
                self.assertNotRegex(svg, r"<script|<foreignObject|\son\w+=|href=")

    def test_craft_icons_keep_labels_and_fall_back_for_unknown_types(self):
        save = Save.objects.create(name="类型测试")
        body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        for kind in CraftType:
            Spacecraft.objects.create(name=kind.value, craft_type=kind, program=save, body=body)
        html = self.client.get(reverse("ops:save_home", args=[save.pk])).content.decode()
        for kind in CraftType:
            svg = icon("craft", kind)
            self.assertIn('aria-hidden="true"', svg)
            self.assertIn(svg, html)
            self.assertIn(kind.label, html)
        self.assertEqual(icon("craft", "../../file"), icon("spacecraft"))
        self.assertEqual(icon("payload", "UNKNOWN"), icon("payloads"))
        self.assertEqual(icon("../file"), "")


class NavigationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.save = Save.objects.create(name="探索 & 观测")
        cls.rocket = Rocket.objects.create(program=cls.save, name="曙光 <II>")

    def test_topbar_and_active_links(self):
        home = reverse("ops:save_home", args=[self.save.pk])
        engines = reverse("parts:engine_list")
        cases = [
            ("/", "主页", ["/"]),
            ("/saves/", "存档", ["/saves/"]),
            ("/schedule/", "发射日程", ["/schedule/"]),
            (home, "探索 &amp; 观测", ["/saves/", home]),
            (reverse("ops:save_by_name", args=[self.save.name]), "探索 &amp; 观测", ["/saves/", home]),
        ]
        for slug, label in (("rockets", "火箭"), ("payloads", "载荷"), ("sites", "发射场")):
            url = f"{home}{slug}/"
            cases.append((url, label, ["/saves/", url]))
        for slug, label in (("engines", "引擎"), ("fueltanks", "燃料罐"),
                            ("instruments", "科学设备"), ("bodies", "天体")):
            url = f"/reference/{slug}/"
            cases.append((url, label, [engines, url]))
        for url, title, active in cases:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                self.assertEqual(re.findall(r"<h1[^>]*>(.*?)</h1>", html), [title])
                self.assertEqual(html.count('id="primary-nav"'), 1)
                self.assertIn('aria-controls="nav-drawer"', html)
                self.assertIn('aria-label="面包屑"', html)
                self.assertEqual(re.findall(r'<a [^>]*href="([^"]+)"\s+aria-current=', html), active)
                sidebar = html.split('<aside class="app-sidebar"', 1)[1].split("</aside>", 1)[0]
                self.assertEqual(sidebar.count("aria-current="), 1)
                self.assertIn('sidebar-item active"', sidebar)

    def test_workspace_entries_match_sidebar_with_and_without_a_selected_save(self):
        expected = [reverse("core:save_list"), reverse("parts:engine_list"), reverse("ops:schedule")]
        for selected in (False, True):
            if selected:
                self.client.post("/", {"save_id": self.save.pk})
            html = self.client.get("/").content.decode()
            primary = html.split('id="primary-nav"', 1)[1].split("</nav>", 1)[0]
            entries = html.split('aria-label="工作台入口"', 1)[1].split("</nav>", 1)[0]
            for group in (primary, entries):
                self.assertEqual(re.findall(r'<a [^>]*href="([^"]+)"', group), expected)
            self.assertNotRegex(entries, r'<button|tabindex=')
            self.assertEqual(re.findall(r'class="module-index" aria-hidden="true">(\d+)', entries),
                             ["01", "02", "03"])
            for label in ("管理发射任务、航天器和火箭", "查阅引擎、燃料罐、科学设备和天体", "查看跨存档的待发任务"):
                self.assertIn(label, entries)
            if selected:
                self.assertLess(html.index("最近发射"), html.index("工作台入口"))
            else:
                self.assertIn("进入工作台", html)
                self.assertNotIn('class="save-panel workspace-metrics"', html)

    def test_empty_workspace_links_to_create_in_the_archive(self):
        self.save.delete()
        response = self.client.get("/")
        self.assertContains(response, "前往新建存档")
        self.assertNotContains(response, 'id="workspace-save"')
        self.assertNotContains(response, 'data-open-dialog="dlg-new"')

    def test_page_captions_leave_the_chinese_heading_and_navigation_labels_intact(self):
        for url, title, caption in [
            ("/", "主页", "WORKSPACE"),
            ("/saves/", "存档", "SAVE ARCHIVE"),
            ("/schedule/", "发射日程", "LAUNCH SCHEDULE"),
        ]:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertIn(f'aria-current="page">{title}</h1>', html)
                header = html.split('<header class="app-topbar">', 1)[1].split("</header>", 1)[0]
                self.assertIn(f'lang="en" aria-hidden="true">{caption}</small>', header)
                self.assertIn('aria-hidden="true">MISSION CONTROL</small>', html)
                self.assertIn('<span class="sidebar-label">收起侧栏</span>', html)

    def test_detail_links_use_the_rocket_program(self):
        other = Save.objects.create(name="另一个存档")
        url = reverse("fleet:rocket_detail", args=[self.rocket.pk])
        html = self.client.get(url, {"save": other.pk}).content.decode()
        header = html.split("<main", 1)[0]
        home = reverse("ops:save_home", args=[self.save.pk])
        self.assertNotIn(reverse("ops:save_home", args=[other.pk]), header)
        self.assertIn("曙光 &lt;II&gt;", header)
        self.assertRegex(header, r'<h1 class="[^"]*model-name"[^>]*>曙光 &lt;II&gt;</h1>')
        self.assertIn("探索 &amp; 观测", header)
        trail = header.split('aria-label="面包屑"', 1)[1].split("</nav>", 1)[0]
        self.assertEqual(re.findall(r'href="([^"]+)"', trail),
                         ["/", "/saves/", home, home + "rockets/"])
        self.assertRegex(header, f'href="{home}rockets/"' + r'\s+aria-current="location"')

    def test_skip_links_lead_to_focusable_content(self):
        html = self.client.get(reverse("ops:save_home", args=[self.save.pk])).content.decode()
        first_link = re.search(r'<a\s[^>]+>', html).group()
        self.assertIn('href="#main-content"', first_link)
        for target in ("main-content", "flights", "spacecraft"):
            with self.subTest(target=target):
                self.assertIn(f'href="#{target}"', html)
                self.assertRegex(html, rf'<(?:main|section) [^>]*id="{target}"[^>]*tabindex="-1"')


class ModalShellTests(TestCase):
    """JS 引入、每个列表页都有弹窗、FAB 该有的有/该没有的没有、旧入口已清掉。"""

    def setUp(self):
        self.save = Save.objects.create(name="生涯存档")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.rocket = Rocket.objects.create(name="测试火箭", program=self.save)
        RocketStage.objects.create(rocket=self.rocket, stage_order=1, structure_mass=0.1)
        self.site = Site.objects.create(name="发射场", program=self.save, body=self.body)

    def fab_pages(self):
        """应该有「新增」悬浮按钮的页面。"""
        return [
            reverse("core:save_list"),
            reverse("ops:save_rockets", args=[self.save.pk]),
            reverse("ops:save_payloads", args=[self.save.pk]),
            reverse("ops:save_sites", args=[self.save.pk]),
            reverse("fleet:rocket_detail", args=[self.rocket.pk]),
            reverse("parts:engine_list"),
            reverse("parts:fueltank_list"),
            reverse("parts:instrument_list"),
        ]

    def test_modal_js_is_included(self):
        for url in (reverse("core:save_list"), reverse("fleet:rocket_detail", args=[self.rocket.pk])):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "js/modal.js")

    def test_accessible_references_resolve_to_unique_elements(self):
        # 同页会渲染多个编辑表单。逐个检查标签、说明、菜单和弹窗没有指向丢失或重复的 ID。
        FlightLog.objects.create(program=self.save, rocket=self.rocket, site=self.site, name="晨星")
        home = reverse("ops:save_home", args=[self.save.pk])
        for url in [*self.fab_pages(), home, home + "?action=plan", reverse("ops:schedule")]:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                ids = re.findall(r'\sid="([^"]+)"', html)
                self.assertEqual(len(ids), len(set(ids)))
                references = re.findall(
                    r'\s(?:aria-labelledby|aria-describedby|aria-controls|for|popovertarget|'
                    r'commandfor|data-open-dialog)="([^"]+)"',
                    html,
                )
                self.assertFalse({key for ref in references for key in ref.split()} - set(ids))

    def test_pages_load_only_local_styles_and_scripts(self):
        pages = [
            *self.fab_pages(), reverse("core:home"), reverse("ops:save_home", args=[self.save.pk]),
            reverse("ops:schedule"), reverse("parts:body_list"),
        ]
        for url in pages:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                assets = re.findall(r'<(?:script|link)\b[^>]*?\s(?:src|href)="([^"]+)"', html)
                self.assertTrue(assets)
                for asset in assets:
                    self.assertTrue(asset.startswith(settings.STATIC_URL), asset)
                    self.assertTrue(finders.find(asset.removeprefix(settings.STATIC_URL)), asset)

    def test_checkbox_and_text_share_one_click_target(self):
        html = self.client.get(reverse("ops:save_sites", args=[self.save.pk])).content.decode()
        labels = re.findall(r'<label class="form-check" for="([^"]+)">(.*?)</label>', html, re.S)
        self.assertEqual(len(labels), 2)  # 新增与编辑
        for target, content in labels:
            self.assertIn('type="checkbox"', content)
            self.assertIn(f'id="{target}"', content)
            self.assertIn("可用", content)

    def test_stage_table_is_the_only_region_named_by_stage_title(self):
        html = self.client.get(reverse("fleet:rocket_detail", args=[self.rocket.pk])).content.decode()
        self.assertEqual(html.count('aria-labelledby="stage-title"'), 1)
        self.assertIn('tabindex="0" role="region" aria-labelledby="stage-title"', html)
        self.assertEqual(html.count('aria-controls="stage-readout"'), 2)

    def test_section_captions_are_decorative(self):
        pages = [
            (reverse("ops:save_home", args=[self.save.pk]), ["FLIGHT LOG", "SPACECRAFT"]),
            (reverse("fleet:rocket_detail", args=[self.rocket.pk]), ["LIFTOFF PERFORMANCE", "STAGE ANALYSIS"]),
        ]
        for url, captions in pages:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertEqual(re.findall(r'<small class="section-code" aria-hidden="true">([^<]+)</small>', html),
                                 captions)

    def test_manual_mass_hint_remains_available_with_a_validation_error(self):
        url = reverse("fleet:rocket_detail", args=[self.rocket.pk])
        html = self.client.get(url, {"payload_mass": "-1"}).content.decode()
        field = re.search(r'<input [^>]*name="payload_mass"[^>]*>', html).group()
        self.assertIn('aria-invalid="true"', field)
        described_by = re.search(r'aria-describedby="([^"]+)"', field).group(1).split()
        self.assertCountEqual(described_by, ["id_payload_mass_helptext", "id_payload_mass_error"])
        self.assertIn('id="id_payload_mass_helptext">与已有载荷二选一。', html)

    def test_every_fab_page_has_a_dialog_and_the_button(self):
        for url in self.fab_pages():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'id="dlg-new"')                    # 新建弹窗
                self.assertContains(response, 'data-open-dialog="dlg-new"')      # 悬浮按钮打开它
                self.assertContains(response, 'name="action"')                   # action 分流字段

    def test_fab_has_aria_label(self):
        labels = ["新增存档", "新增火箭", "新增载荷", "新增发射场",
                  "新增一级", "新增引擎", "新增燃料罐", "新增科学设备"]
        for url, label in zip(self.fab_pages(), labels, strict=True):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), f'aria-label="{label}"')

    def test_fab_is_absent_where_there_is_nothing_to_add(self):
        """主页、发射日程、天体页（只读）没有「新增」语义，右下角不放按钮。"""
        for url in (reverse("core:home"), reverse("ops:schedule"), reverse("parts:body_list")):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'data-open-dialog="dlg-new"')

    def test_row_controls_and_confirmation_identify_the_same_object(self):
        self.save.name = '探索 <II> & "B"'
        self.save.save()
        html = self.client.get(reverse("core:save_list")).content.decode()
        name = "探索 &lt;II&gt; &amp; &quot;B&quot;"
        for verb in ("编辑", "删除"):
            self.assertIn(f'aria-label="{verb}存档 {name}"', html)
        dialog_id = f"dlg-del-{self.save.pk}"
        confirmation = html.split(f'id="{dialog_id}"')[1].split("</dialog>")[0]
        self.assertIn(f'aria-labelledby="{dialog_id}-title"', confirmation)
        self.assertIn(f"删除存档 · {name}", confirmation)
        self.assertIn("此操作不可恢复", confirmation)
        self.assertIn("确认删除", confirmation)

    def test_invalid_input_keeps_values_and_links_error_to_control(self):
        response = self.client.post(reverse("core:save_list"), {
            "action": "create", "prefix": "new", "new-name": "",
            "new-game_mode": "SCIENCE", "new-start_date": "2026-02-01",
        })
        self.assertContains(response, 'id="dlg-new" data-open="1"')
        self.assertContains(response, 'value="2026-02-01"')
        self.assertContains(response, 'value="SCIENCE" selected')
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'class="alert alert-danger error-summary" role="alert" tabindex="-1"')
        self.assertContains(response, 'href="#id_new-name"')
        self.assertContains(response, 'aria-describedby="id_new-name_error"')
        self.assertContains(response, 'id="id_new-name_error"', count=1)

    def test_stage_actions_disable_only_out_of_bounds_directions(self):
        RocketStage.objects.create(rocket=self.rocket, stage_order=2, structure_mass=0.2)
        html = self.client.get(reverse("fleet:rocket_detail", args=[self.rocket.pk])).content.decode()
        buttons = re.findall(r'<button [^>]*value="(?:up|down)"[^>]*>', html)
        self.assertEqual(len(buttons), 4)
        for label in ("上移第 1 级", "下移第 1 级", "上移第 2 级", "下移第 2 级"):
            tag = next(button for button in buttons if f'aria-label="{label}"' in button)
            self.assertEqual("disabled" in tag, label in ("上移第 2 级", "下移第 1 级"))
        for pk in self.rocket.stages.values_list("pk", flat=True):
            self.assertIn(f'popovertarget="stage-actions-{pk}"', html)
            menu = html.split(f'id="stage-actions-{pk}"')[1].split("</div>")[0]
            self.assertIn('name="action" value="copy_stage"', menu)
            self.assertIn(f'data-open-dialog="dlg-del-{pk}"', menu)

    def test_flight_menu_and_status_are_distinct_from_deletion_and_result(self):
        url = reverse("ops:save_home", args=[self.save.pk])
        flight = FlightLog.objects.create(program=self.save, rocket=self.rocket, site=self.site, name="晨星")
        menu_id = f"flight-actions-{flight.pk}"
        html = self.client.get(url).content.decode()
        self.assertIn(f'popovertarget="{menu_id}"', html)
        self.assertIn('aria-label="执行发射 晨星"', html)
        self.assertIn('aria-label="取消计划 晨星"', html)
        menu = html.split(f'id="{menu_id}"')[1].split("</div>")[0]
        self.assertIn("取消计划", menu)
        self.assertIn("删除日志", menu)
        flight.state = FlightState.LAUNCHED
        flight.result_code = 0
        flight.save()
        Spacecraft.objects.create(program=self.save, name="飞船", body=self.body,
                                  is_active=False, situation=Situation.DESTROYED)
        html = self.client.get(url).content.decode()
        self.assertNotIn("取消计划", html)
        for label in ("已发射", "结果 成功", "已退役", "已损毁"):
            self.assertIn(label, html)

    def test_flight_panels_keep_record_anchors_and_highlight_only_next_dated_plan(self):
        url = reverse("ops:save_home", args=[self.save.pk])
        common = {"program": self.save, "rocket": self.rocket, "site": self.site, "name": "同名任务"}
        undated = FlightLog.objects.create(**common)
        failed = FlightLog.objects.create(**common, state=FlightState.FAILED, result_code=-1)
        html = self.client.get(url).content.decode()
        self.assertNotIn("mission-next", html)
        self.assertIn("结果 失败", html)

        later = FlightLog.objects.create(**common, planned_date="2027-02-10")
        first = FlightLog.objects.create(**common, planned_date="2027-02-01")
        html = self.client.get(url).content.decode()
        self.assertEqual(html.count('class="save-panel mission-group"'), 2)
        self.assertEqual(re.findall(r'id="flight-(\d+)"', html),
                         [str(f.pk) for f in (first, later, undated, failed)])
        self.assertEqual(html.count("mission-next"), 1)
        self.assertIn(f'class="mission mission-next" id="flight-{first.pk}"', html)

    def test_old_new_entry_links_are_gone(self):
        """旧的「右上角 + 新增 / + 新增一级」链接不该再出现。"""
        for url in self.fab_pages():
            with self.subTest(url=url):
                content = self.client.get(url).content.decode()
                self.assertNotIn("+ 新增", content)
                self.assertNotIn("点右上角", content)

    def test_dialogs_do_not_borrow_bootstraps_modal_class(self):
        """⚠️ 回归：`<dialog>` **不能**带 Bootstrap 的 `modal` 类。

        Bootstrap 的 `.modal { display: none }` 是留给 div 版模态的（靠它自己的 JS 加 `.show`），
        而原生 `showModal()` 只加 `open` 属性 —— 于是弹窗在「已进入模态」的状态下不可见：
        表现为点按钮什么也不出现、整页点不动、只能刷新。
        """
        for url in self.fab_pages():
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                tags = re.findall(r"<dialog[^>]*>", html)
                self.assertIn('class="app-dialog"', html)
                for tag in tags:
                    classes = re.search(r'class="([^"]*)"', tag)
                    if 'id="nav-drawer"' in tag:
                        self.assertNotIn("modal", classes.group(1).split() if classes else [])
                    else:
                        self.assertIsNotNone(classes, tag)
                        self.assertEqual(classes.group(1).strip(), "app-dialog")

    def test_base_css_forces_the_open_dialog_visible(self):
        """项目样式里要显式写死打开状态的 display，别指望某个库替我们显示。"""
        css = app_css()
        self.assertIn("dialog.app-dialog[open] { display: block; }", css)

    def test_dialogs_do_not_reuse_bootstraps_modal_classes(self):
        """⚠️ 回归 2：也**不要**复用 `.modal-dialog` / `.modal-content` 等类。

        它们的背景色/边框/圆角取自 `--tblr-modal-*` 变量，而那一组变量定义在 `.modal` 上
        （我们不用那个类）→ 面板会变成「无背景、无边框、无圆角」，只剩里面的白底输入框。
        弹窗骨架一律用本项目自己的 `app-dialog-*` 类。
        """
        banned = ("modal-dialog", "modal-content", "modal-header", "modal-body", "modal-footer")
        for url in self.fab_pages():
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertIn('class="app-dialog-panel"', html)
                for name in banned:
                    self.assertNotIn(name, html)

    def test_panel_styling_is_self_contained(self):
        """面板的主题背景/圆角/阴影由我们自己的 CSS 提供，不依赖 Bootstrap 的 modal 变量。"""
        css = app_css()
        self.assertIn(".app-dialog-panel {", css)
        self.assertIn("background-color: var(--tblr-bg-surface)", css_block(css, ".app-dialog-panel"))
        self.assertIn(".app-dialog-header {", css)
        self.assertIn(".app-dialog-footer {", css)

    def test_header_and_footer_stay_fixed_while_body_scrolls(self):
        """面板竖排：头/脚固定高度，只有中间 body 滚动（body 必须 min-height:0 才会出现内部滚动条）。"""
        css = app_css()
        panel = css_block(css, ".app-dialog-panel")
        self.assertIn("display: flex", panel)
        self.assertIn("flex-direction: column", panel)
        self.assertIn("overflow: hidden", panel)
        self.assertIn("max-height:", panel)
        for selector in (".app-dialog-header", ".app-dialog-footer"):
            with self.subTest(selector=selector):
                self.assertIn("flex: 0 0 auto", css_block(css, selector))
        body = css_block(css, ".app-dialog-body")
        self.assertIn("flex: 1 1 auto", body)
        self.assertIn("min-height: 0", body)
        self.assertIn("overflow-y: auto", body)

    def test_modal_js_uses_the_same_class_as_the_markup(self):
        """modal.js 里点遮罩关闭用的选择器必须与 `_dialog.html` 的类名一致。"""
        js = (Path(settings.BASE_DIR) / "static" / "js" / "modal.js").read_text(encoding="utf-8")
        self.assertIn("dialog.app-dialog", js)
        self.assertNotIn("dialog.modal", js)


class EmptyStateWordingTests(TestCase):
    """空状态文案必须指向右下角的悬浮按钮。"""

    def setUp(self):
        self.save = Save.objects.create(name="空存档")

    def test_save_list_pages_point_to_the_corner_button(self):
        for name in (
            "save_rockets", "save_payloads", "save_sites",
        ):
            with self.subTest(url_name=name):
                response = self.client.get(reverse(f"ops:{name}", args=[self.save.pk]))
                self.assertContains(response, "右下角")
                self.assertNotContains(response, "右上角")

    def test_reference_pages_point_to_the_corner_button(self):
        for name in ("parts:engine_list", "parts:fueltank_list", "parts:instrument_list"):
            with self.subTest(url_name=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, "右下角")
                self.assertNotContains(response, "右上角")

    def test_rocket_detail_points_to_the_corner_button(self):
        rocket = Rocket.objects.create(name="空火箭", program=self.save)
        response = self.client.get(reverse("fleet:rocket_detail", args=[rocket.pk]))
        self.assertContains(response, "右下角")
        self.assertNotContains(response, "右上角")

    def test_save_list_empty_state_does_not_mention_the_old_inline_form(self):
        Save.objects.all().delete()                  # 空状态只在真的没有存档时出现
        response = self.client.get(reverse("core:save_list"))
        self.assertContains(response, "还没有存档")
        self.assertContains(response, "右下角")
        self.assertNotContains(response, "上面的表单")


class ToastTests(TestCase):
    """增删改的成功/失败提示改成上方居中的 toast（文档 12 §7.4）。"""

    def setUp(self):
        self.save = Save.objects.create(name="生涯存档")
        self.url = reverse("ops:save_payloads", args=[self.save.pk])

    def payload(self, **overrides):
        data = {"action": "create", "prefix": "new", "new-name": "载荷 A",
                "new-payload_type": "PROBE", "new-mass": "1", "new-diameter": "",
                "new-crew_capacity": "0", "new-cost": "0", "new-note": ""}
        data.update(overrides)
        return data

    def test_success_message_becomes_a_success_toast(self):
        response = self.client.post(self.url, self.payload(), follow=True)
        self.assertContains(response, 'class="app-toast app-toast--success"')
        self.assertContains(response, "已新增。")
        self.assertNotContains(response, "alert alert-")      # 旧的方框提示不再出现

    def test_error_message_becomes_an_error_toast(self):
        # 带 confirmed 但 pk 不存在 → 走「要删除的记录不存在。」
        response = self.client.post(
            self.url, {"action": "delete", "pk": 999, "confirmed": "yes"}, follow=True,
        )
        self.assertContains(response, 'class="app-toast app-toast--error"')
        self.assertContains(response, "要删除的记录不存在。")
        self.assertNotContains(response, "alert alert-")

    def test_unconfirmed_delete_warns_and_keeps_the_object(self):
        response = self.client.post(self.url, {"action": "delete", "pk": 999}, follow=True)
        self.assertContains(response, 'class="app-toast app-toast--error"')
        self.assertContains(response, "删除未确认。")

    def test_toast_zone_always_exists_but_is_empty_without_messages(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'id="app-toasts"')
        self.assertContains(response, 'aria-live="polite"')
        self.assertNotContains(response, "data-toast")

    def test_toast_carries_a_close_button(self):
        response = self.client.post(self.url, self.payload(), follow=True)
        self.assertContains(response, "data-toast-close")

    def test_toast_css_and_js_contract(self):
        """定位（上方居中）、两个 keyframes、reduced-motion 兜底、JS 的滑出钩子都在位。"""
        css = app_css()
        zone = css_block(css, ".app-toast-zone")
        for expected in ("position: fixed", "top: 1rem", "left: 50%",
                         "translateX(-50%)", "z-index: 1040"):
            self.assertIn(expected, zone)
        self.assertIn("@keyframes app-toast-in", css)
        self.assertIn("@keyframes app-toast-out", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn("app-toast-out", css_block(css, ".app-toast--leaving"))

        js = (Path(settings.BASE_DIR) / "static" / "js" / "modal.js").read_text(encoding="utf-8")
        self.assertIn("[data-toast]", js)
        self.assertIn("app-toast--leaving", js)
