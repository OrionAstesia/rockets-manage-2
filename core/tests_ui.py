"""界面外壳测试：弹窗与悬浮按钮的取舍、旧入口清理、空状态文案
（文档 12 第 8.2 节 + 文档 13 第 5 节）。

这些断言只看 HTML 外壳，不碰业务逻辑，所以集中放在这里；各 app 的 tests.py 只测自己的增删改。
"""

import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from core.models import Body
from fleet.models import Rocket, RocketStage
from ops.models import Save
from spaceflight.models import Site


def css_block(html, selector):
    """取出内联样式里某个选择器的声明块（用来断言关键声明在位）。

    只看「有没有这几条声明」，不比较整块 CSS 的写法，所以调整顺序/缩进/换行都不会误报。
    """
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", html)
    return match.group(1) if match else ""


class ModalShellTests(TestCase):
    """JS 引入、每个列表页都有弹窗、FAB 该有的有/该没有的没有、旧入口已清掉。"""

    def setUp(self):
        self.save = Save.objects.create(name="生涯存档")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.rocket = Rocket.objects.create(name="测试火箭", program=self.save)
        RocketStage.objects.create(rocket=self.rocket, stage_order=1, structure_mass=0.1)
        self.site = Site.objects.create(name="发射场", program=self.save, body=self.body)

    def fab_pages(self):
        """应该有「新增」悬浮按钮的 10 个页面。"""
        return [
            reverse("core:save_list"),
            reverse("ops:save_rockets", args=[self.save.pk]),
            reverse("ops:save_payloads", args=[self.save.pk]),
            reverse("ops:save_sites", args=[self.save.pk]),
            reverse("ops:save_spacecraft", args=[self.save.pk]),
            reverse("ops:save_flights", args=[self.save.pk]),
            reverse("fleet:rocket_detail", args=[self.rocket.pk]),
            reverse("parts:engine_list"),
            reverse("parts:fueltank_list"),
            reverse("parts:instrument_list"),
        ]

    def test_modal_js_is_included(self):
        for url in (reverse("core:save_list"), reverse("fleet:rocket_detail", args=[self.rocket.pk])):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "js/modal.js")

    def test_every_fab_page_has_a_dialog_and_the_button(self):
        for url in self.fab_pages():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'id="dlg-new"')                    # 新建弹窗
                self.assertContains(response, 'data-open-dialog="dlg-new"')      # 悬浮按钮打开它
                self.assertContains(response, 'name="action"')                   # action 分流字段

    def test_fab_has_aria_label(self):
        self.assertContains(self.client.get(reverse("core:save_list")), 'aria-label="新增"')

    def test_fab_is_absent_where_there_is_nothing_to_add(self):
        """主页、发射日程、天体页（只读）：没有「新增」语义，右下角不放按钮。

        注意不能拿 `app-fab` 当判据 —— 那个类名也出现在 base.html 的 <style> 里，
        永远能匹配到。这里用按钮自身才有的 `data-open-dialog="dlg-new"`。
        """
        for url in (reverse("core:home"), reverse("ops:schedule"), reverse("parts:body_list")):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'data-open-dialog="dlg-new"')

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
                # 只看标记：<style> 里的注释里可能出现字面量 "<dialog>"，会干扰这条断言
                markup = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
                tags = re.findall(r"<dialog[^>]*>", markup)
                self.assertTrue(tags, "页面里应该至少有一个 dialog 元素")
                for tag in tags:
                    classes = re.search(r'class="([^"]*)"', tag)
                    self.assertIsNotNone(classes, tag)
                    self.assertEqual(classes.group(1).strip(), "app-dialog")

    def test_base_css_forces_the_open_dialog_visible(self):
        """base.html 的样式里要显式写死打开状态的 display，别指望某个库替我们显示。"""
        html = self.client.get(reverse("core:save_list")).content.decode()
        self.assertIn("dialog.app-dialog[open] { display: block; }", html)

    def test_dialogs_do_not_reuse_bootstraps_modal_classes(self):
        """⚠️ 回归 2：也**不要**复用 `.modal-dialog` / `.modal-content` 等类。

        它们的背景色/边框/圆角取自 `--bs-modal-*` 变量，而那一组变量定义在 `.modal` 上
        （我们不用那个类）→ 面板会变成「无背景、无边框、无圆角」，只剩里面的白底输入框。
        弹窗骨架一律用本项目自己的 `app-dialog-*` 类。
        """
        banned = ("modal-dialog", "modal-content", "modal-header", "modal-body", "modal-footer")
        for url in self.fab_pages():
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                markup = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
                self.assertIn('class="app-dialog-panel"', markup)
                for name in banned:
                    self.assertNotIn(name, markup)

    def test_panel_styling_is_self_contained(self):
        """面板的白底/圆角/阴影由我们自己的 CSS 提供，不依赖 Bootstrap 的 modal 变量。"""
        html = self.client.get(reverse("core:save_list")).content.decode()
        self.assertIn(".app-dialog-panel {", html)
        self.assertIn("background-color: #fff;", html)
        self.assertIn(".app-dialog-header {", html)
        self.assertIn(".app-dialog-footer {", html)

    def test_header_and_footer_stay_fixed_while_body_scrolls(self):
        """面板竖排：头/脚固定高度，只有中间 body 滚动（body 必须 min-height:0 才会出现内部滚动条）。"""
        html = self.client.get(reverse("core:save_list")).content.decode()
        panel = css_block(html, ".app-dialog-panel")
        self.assertIn("display: flex", panel)
        self.assertIn("flex-direction: column", panel)
        self.assertIn("overflow: hidden", panel)
        self.assertIn("max-height:", panel)
        for selector in (".app-dialog-header", ".app-dialog-footer"):
            with self.subTest(selector=selector):
                self.assertIn("flex: 0 0 auto", css_block(html, selector))
        body = css_block(html, ".app-dialog-body")
        self.assertIn("flex: 1 1 auto", body)
        self.assertIn("min-height: 0", body)
        self.assertIn("overflow-y: auto", body)

    def test_modal_js_uses_the_same_class_as_the_markup(self):
        """modal.js 里点遮罩关闭用的选择器必须与 `_dialog.html` 的类名一致。"""
        js = (Path(settings.BASE_DIR) / "static" / "js" / "modal.js").read_text(encoding="utf-8")
        self.assertIn("dialog.app-dialog", js)
        self.assertNotIn("dialog.modal", js)


class EmptyStateWordingTests(TestCase):
    """空状态文案必须指向右下角的悬浮按钮（文档 13 §2.5 列了 10 处）。"""

    def setUp(self):
        self.save = Save.objects.create(name="空存档")

    def test_save_list_pages_point_to_the_corner_button(self):
        for name in (
            "save_rockets", "save_payloads", "save_sites", "save_spacecraft", "save_flights",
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
        html = self.client.get(self.url).content.decode()
        zone = css_block(html, ".app-toast-zone")
        for expected in ("position: fixed", "top: 1rem", "left: 50%",
                         "translateX(-50%)", "z-index: 1040"):
            self.assertIn(expected, zone)
        self.assertIn("@keyframes app-toast-in", html)
        self.assertIn("@keyframes app-toast-out", html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertIn("app-toast-out", css_block(html, ".app-toast--leaving"))

        js = (Path(settings.BASE_DIR) / "static" / "js" / "modal.js").read_text(encoding="utf-8")
        self.assertIn("[data-toast]", js)
        self.assertIn("app-toast--leaving", js)
