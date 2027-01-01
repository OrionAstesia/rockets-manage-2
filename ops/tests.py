"""存档、发射日志的校验与删除策略测试（规格 §4.10–§4.12、§9）。"""

import re
from datetime import date
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from core.models import Body
from fleet.models import Payload, Rocket, RocketStage
from spaceflight.models import Site, Spacecraft

from .forms import FlightLogForm, LaunchForm
from .models import FlightLog, FlightState, GameMode, Save


def subnav_link(html, href):
    """取出指向 href 的 `<a>` 开标签（用来断言 active，不看别的活动元素）。"""
    match = re.search(r'<a[^>]*href="%s"[^>]*>' % re.escape(href), html)
    return match.group(0) if match else ""


class SaveModelTests(TestCase):
    def test_default_game_mode_is_career(self):
        self.assertEqual(Save.objects.create(name="新存档").game_mode, GameMode.CAREER)

    def test_game_mode_has_three_choices(self):
        self.assertEqual(len(GameMode.choices), 3)
        self.assertEqual(GameMode.SANDBOX.label, "沙盒模式")

    def test_name_is_globally_unique(self):
        Save.objects.create(name="存档 A")
        with self.assertRaises(Exception):
            Save.objects.create(name="存档 A")

    def test_model_save_method_is_not_shadowed(self):
        """规格 §4.11 的警告：外键必须叫 program，否则 Model.save() 被遮蔽。"""
        save = Save(name="用 Model.save() 存盘")
        save.save()
        self.assertIsNotNone(save.pk)


class FlightLogCleanTests(TestCase):
    """规格 §4.10 的三条校验。clean() 不碰外键，所以可以只构造不落库。"""

    def make(self, **kwargs):
        defaults = {"name": "任务", "state": FlightState.PLANNED}
        defaults.update(kwargs)
        return FlightLog(**defaults)

    def test_planned_must_not_have_actual_date(self):
        with self.assertRaises(ValidationError) as ctx:
            self.make(state=FlightState.PLANNED, actual_date=date(2026, 1, 1)).clean()
        self.assertIn("actual_date", ctx.exception.message_dict)

    def test_planned_without_actual_date_is_fine(self):
        self.make(state=FlightState.PLANNED).clean()

    def test_launched_requires_actual_date(self):
        with self.assertRaises(ValidationError) as ctx:
            self.make(state=FlightState.LAUNCHED).clean()
        self.assertIn("actual_date", ctx.exception.message_dict)

    def test_failed_requires_actual_date(self):
        with self.assertRaises(ValidationError) as ctx:
            self.make(state=FlightState.FAILED).clean()
        self.assertIn("actual_date", ctx.exception.message_dict)

    def test_launched_with_actual_date_is_fine(self):
        self.make(state=FlightState.LAUNCHED, actual_date=date(2026, 1, 1)).clean()

    def test_cancelled_does_not_require_actual_date(self):
        self.make(state=FlightState.CANCELLED).clean()

    def test_result_code_below_minus_one_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            self.make(result_code=-2).clean()
        self.assertIn("result_code", ctx.exception.message_dict)

    def test_valid_result_codes(self):
        for code in (None, -1, 0, 1, 3):
            state = FlightState.LAUNCHED if code in (None, 0) else FlightState.FAILED
            self.make(state=state, actual_date=date(2026, 1, 1), result_code=code).clean()

    def test_rest_dv_zero_differs_from_null(self):
        # rest_dv 可空：NULL = 未记录，与「剩余 0」不同（§4.10）
        self.make(rest_dv=0).clean()
        self.make(rest_dv=None).clean()


class SaveDeletePolicyTests(TestCase):
    """规格 §4.12：Save → 五个子表是 CASCADE；Rocket/Payload/Site → FlightLog 是 PROTECT。"""

    def setUp(self):
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.save = Save.objects.create(name="要被删掉的存档", game_mode=GameMode.SANDBOX)
        self.rocket = Rocket.objects.create(name="测试火箭", program=self.save)
        self.payload = Payload.objects.create(name="测试载荷", program=self.save)
        self.site = Site.objects.create(name="测试发射场", program=self.save, body=self.body)
        self.flight = FlightLog.objects.create(
            name="测试任务", rocket=self.rocket, payload=self.payload,
            site=self.site, program=self.save,
        )
        self.spacecraft = Spacecraft.objects.create(
            name="测试航天器", program=self.save, body=self.body, source_flight=self.flight,
        )
        self.stage = RocketStage.objects.create(
            rocket=self.rocket, stage_order=1, structure_mass=1,
        )

    def test_deleting_save_cascades_to_everything_inside(self):
        self.save.delete()
        self.assertFalse(Save.objects.exists())
        self.assertFalse(Rocket.objects.exists())
        self.assertFalse(RocketStage.objects.exists())
        self.assertFalse(Payload.objects.exists())
        self.assertFalse(Site.objects.exists())
        self.assertFalse(Spacecraft.objects.exists())
        self.assertFalse(FlightLog.objects.exists())

    def test_delete_purges_spacecraft_and_flights_before_the_rest(self):
        """规格 §4.11：必须先删在轨航天器与发射日志，否则会被 PROTECT 挡住。"""
        self.save.delete()
        self.assertFalse(FlightLog.objects.exists())
        self.assertFalse(Spacecraft.objects.exists())
        self.assertFalse(Rocket.objects.exists())

    def test_delete_is_atomic_when_a_foreign_flight_blocks_it(self):
        """别的存档的任务引用了本存档的火箭 → 仍应被 PROTECT 拦住，且不留下半删状态。"""
        other = Save.objects.create(name="另一个存档")
        FlightLog.objects.create(
            name="跨存档任务", rocket=self.rocket, site=self.site, program=other
        )
        with self.assertRaises(ProtectedError):
            self.save.delete()
        self.assertTrue(Save.objects.filter(pk=self.save.pk).exists())
        self.assertTrue(FlightLog.objects.filter(program=self.save).exists())
        self.assertTrue(Spacecraft.objects.filter(program=self.save).exists())

    def test_rocket_used_by_flight_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.rocket.delete()

    def test_payload_used_by_flight_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.payload.delete()

    def test_site_used_by_flight_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.site.delete()

    def test_body_used_by_site_and_spacecraft_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.body.delete()

    def test_deleting_flight_sets_spacecraft_source_flight_to_null(self):
        self.flight.delete()
        self.spacecraft.refresh_from_db()
        self.assertIsNone(self.spacecraft.source_flight)

    def test_standalone_rocket_can_be_deleted_with_its_stages(self):
        self.flight.delete()          # 先解除 PROTECT
        self.rocket.delete()
        self.assertFalse(RocketStage.objects.filter(pk=self.stage.pk).exists())


class SchedulePageTests(TestCase):
    """规格 §8.2：/schedule/ 只列 state=PLANNED，按 planned_date 升序；空则显示空状态。"""

    def setUp(self):
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.save = Save.objects.create(name="生涯存档")
        self.rocket = Rocket.objects.create(name="火箭 A", program=self.save)
        self.site = Site.objects.create(name="发射场", program=self.save, body=self.body)

    def make_flight(self, name, state, planned_date):
        return FlightLog.objects.create(
            name=name, state=state, planned_date=planned_date,
            actual_date=None if state == FlightState.PLANNED else date(2026, 1, 1),
            rocket=self.rocket, site=self.site, program=self.save,
        )

    def test_only_planned_flights_in_ascending_order(self):
        self.make_flight("十月任务", FlightState.PLANNED, date(2026, 10, 10))
        self.make_flight("八月任务", FlightState.PLANNED, date(2026, 8, 5))
        self.make_flight("已发射任务", FlightState.LAUNCHED, date(2026, 7, 1))
        self.make_flight("失败任务", FlightState.FAILED, date(2026, 7, 2))
        self.make_flight("取消任务", FlightState.CANCELLED, date(2026, 7, 3))

        response = self.client.get(reverse("ops:schedule"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [f.name for f in response.context["flights"]], ["八月任务", "十月任务"]
        )
        self.assertNotContains(response, "已发射任务")
        self.assertNotContains(response, "取消任务")

    def test_undated_planned_flight_sorts_last(self):
        self.make_flight("日期未定任务", FlightState.PLANNED, None)
        self.make_flight("八月任务", FlightState.PLANNED, date(2026, 8, 5))
        self.make_flight("十月任务", FlightState.PLANNED, date(2026, 10, 10))
        response = self.client.get(reverse("ops:schedule"))
        self.assertEqual(
            [f.name for f in response.context["flights"]],
            ["八月任务", "十月任务", "日期未定任务"],
        )

    def test_page_links_to_rocket_detail(self):
        self.make_flight("八月任务", FlightState.PLANNED, date(2026, 8, 5))
        response = self.client.get(reverse("ops:schedule"))
        self.assertContains(response, reverse("fleet:rocket_detail", args=[self.rocket.pk]))

    def test_same_day_and_name_links_target_each_saves_own_log(self):
        first = self.make_flight("极轨测绘", FlightState.PLANNED, date(2026, 8, 5))
        other = Save.objects.create(name="科研存档")
        second = other.flights.create(
            name=first.name, planned_date=first.planned_date,
            rocket=other.rockets.create(name="火箭 B"),
            site=other.sites.create(name="发射场 B", body=self.body),
        )
        response = self.client.get(reverse("ops:schedule"))
        self.assertEqual(list(response.context["flights"]), [first, second])
        for flight in (first, second):
            home = reverse("ops:save_home", args=[flight.program_id])
            self.assertContains(response, f'href="{home}#flight-{flight.pk}"', count=2)
            self.assertContains(response, reverse("fleet:rocket_detail", args=[flight.rocket_id]))
        self.assertContains(response, 'datetime="2026-08-05"', count=1)
        for flight in (first, second):
            self.assertContains(response, f'aria-describedby="date-{first.pk} program-{flight.pk}"')
        self.assertContains(response, "无载荷", count=2)
        self.assertContains(response, "乘员 0 人", count=2)
        self.assertContains(response, '<form method="get"')
        self.assertNotContains(response, '<form method="post"')

    def test_timeline_groups_by_year_month_then_day_and_keeps_undated_last(self):
        for name, day in (
            ("未定甲", None), ("次年", date(2027, 1, 1)), ("月底", date(2026, 1, 31)),
            ("月初", date(2026, 1, 2)), ("未定乙", None), ("二月", date(2026, 2, 1)),
        ):
            self.make_flight(name, FlightState.PLANNED, day)
        page = self.client.get(reverse("ops:schedule"))
        html = page.content.decode()
        self.assertContains(page, "日期未定", count=1)
        self.assertContains(page, 'class="schedule-date"', count=4)
        self.assertContains(page, '<section class="schedule-month">', count=3)
        labels = ("2026 年 01 月", "月初", "月底", "2026 年 02 月", "二月",
                  "2027 年 01 月", "次年", "日期未定", "未定甲", "未定乙")
        positions = [html.index(label) for label in labels]
        self.assertEqual(positions, sorted(positions))

    def test_undated_only_has_no_invented_date(self):
        self.make_flight("待定", FlightState.PLANNED, None)
        page = self.client.get(reverse("ops:schedule"))
        self.assertContains(page, "日期未定", count=1)
        self.assertNotContains(page, "<time")

    def test_empty_state(self):
        response = self.client.get(reverse("ops:schedule"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "目前没有计划中的发射")


class SaveListPagesTests(TestCase):
    """存档主页和三个独立列表只显示本存档的数据。"""

    def setUp(self):
        self.save_a = Save.objects.create(name="存档 A")
        self.save_b = Save.objects.create(name="存档 B")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.rocket_a = Rocket.objects.create(name="A 的火箭", program=self.save_a)
        self.rocket_b = Rocket.objects.create(name="B 的火箭", program=self.save_b)
        self.site_a = Site.objects.create(name="A 的发射场", program=self.save_a, body=self.body)
        self.site_b = Site.objects.create(name="B 的发射场", program=self.save_b, body=self.body)
        FlightLog.objects.create(
            name="A 的任务", rocket=self.rocket_a, site=self.site_a, program=self.save_a,
        )
        self.flight_b = FlightLog.objects.create(
            name="B 的任务", rocket=self.rocket_b, site=self.site_b, program=self.save_b,
        )
        Spacecraft.objects.create(
            name="A 的航天器", program=self.save_a, body=self.body,
            sma=700000, eccentricity=0.0,
        )
        Spacecraft.objects.create(
            name="B 的航天器", program=self.save_b, body=self.body,
        )

    def test_all_save_pages_render(self):
        for name in (
            "save_rockets", "save_payloads", "save_sites", "save_home",
        ):
            with self.subTest(url_name=name):
                response = self.client.get(reverse(f"ops:{name}", args=[self.save_a.pk]))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "存档 A")

    def test_pages_are_program_scoped(self):
        """每页只出现本存档的数据（文档 11 §8.2「只显示本存档的数据」）。"""
        expectations = {
            "save_rockets": ("A 的火箭", "B 的火箭"),
            "save_sites": ("A 的发射场", "B 的发射场"),
            "save_home": ("A 的任务", "B 的任务"),
        }
        for name, (mine, others) in expectations.items():
            with self.subTest(url_name=name):
                response = self.client.get(reverse(f"ops:{name}", args=[self.save_a.pk]))
                self.assertContains(response, mine)
                self.assertNotContains(response, others)

    def test_payloads_page_is_program_scoped(self):
        Payload.objects.create(name="A 的载荷", program=self.save_a)
        Payload.objects.create(name="B 的载荷", program=self.save_b)
        response = self.client.get(reverse("ops:save_payloads", args=[self.save_a.pk]))
        self.assertContains(response, "A 的载荷")
        self.assertNotContains(response, "B 的载荷")

    def test_spacecraft_page_shows_period_computed_live(self):
        # Kerbin 100 km 圆轨：sma = 700000（= 600 km 半径 + 100 km 高度）→ 1958.128 s
        response = self.client.get(reverse("ops:save_home", args=[self.save_a.pk]))
        self.assertContains(response, "1,958.1 s")
        self.assertContains(response, "0.0909 Kerbin 天")

    def test_spacecraft_period_is_dash_when_not_computable(self):
        Spacecraft.objects.create(name="A 的未知轨道", program=self.save_a, body=self.body)
        response = self.client.get(reverse("ops:save_home", args=[self.save_a.pk]))
        rows = {craft.name: craft.period for craft in response.context["spacecraft"]}
        self.assertEqual(rows["A 的未知轨道"], "—")
        self.assertNotEqual(rows["A 的航天器"], "—")

    def test_flights_page_result_text(self):
        FlightLog.objects.create(
            name="失败任务", state=FlightState.FAILED, actual_date=date(2026, 1, 1),
            result_code=-1, rocket=self.rocket_a, site=self.site_a, program=self.save_a,
        )
        FlightLog.objects.create(
            name="三级失效任务", result_code=3,
            rocket=self.rocket_a, site=self.site_a, program=self.save_a,
        )
        response = self.client.get(reverse("ops:save_home", args=[self.save_a.pk]))
        rows = {flight.name: flight.result for flight in response.context["flights"]}
        self.assertEqual(rows["失败任务"], "失败")
        self.assertEqual(rows["三级失效任务"], "第 3 级失效")
        self.assertEqual(rows["A 的任务"], "—")

    def test_each_page_has_its_own_empty_state(self):
        empty = Save.objects.create(name="空存档")
        expectations = {
            "save_rockets": "还没有火箭",
            "save_payloads": "还没有载荷",
            "save_sites": "还没有发射场",
            "save_home": "还没有发射日志",
        }
        for name, text in expectations.items():
            with self.subTest(url_name=name):
                response = self.client.get(reverse(f"ops:{name}", args=[empty.pk]))
                self.assertContains(response, text)

    def test_each_page_has_exactly_one_table(self):
        """拆页回归：一页只显示一张表（文档 11 §8.2）。"""
        for name in (
            "save_rockets", "save_payloads", "save_sites",
        ):
            with self.subTest(url_name=name):
                content = self.client.get(
                    reverse(f"ops:{name}", args=[self.save_a.pk])
                ).content.decode()
                self.assertEqual(content.count("<table"), 1)

    def test_rockets_page_does_not_show_other_sections(self):
        response = self.client.get(reverse("ops:save_rockets", args=[self.save_a.pk]))
        self.assertNotContains(response, "在轨航天器")

    def test_site_list_distinguishes_zero_coordinates_and_missing_values(self):
        self.site_a.latitude = 0
        self.site_a.longitude = None
        self.site_a.is_operational = False
        self.site_a.save()
        page = self.client.get(reverse("ops:save_sites", args=[self.save_a.pk]))
        self.assertContains(page, 'data-label="纬度 (°)">0.0</td>')
        self.assertContains(page, 'data-label="经度 (°)">—</td>')
        self.assertContains(page, 'data-label="最大起飞质量 (t)">—</td>')
        self.assertContains(page, "停用")
        self.assertContains(page, 'aria-label="编辑发射场 A 的发射场"')
        self.assertContains(page, "删除发射场 · A 的发射场")

    def test_catalog_uses_recorded_vehicle_and_site_parameters(self):
        self.save_a.rockets.update(is_reusable=True)
        self.save_a.payloads.create(name="对接舱", diameter=1.25, has_docking_port=True, mass=2.5)
        self.save_a.sites.update(max_mass=0)
        for route, label, value in (
            ("save_rockets", "可回收复用", "是"),
            ("save_payloads", "最小整流罩直径 (m)", "1.25"),
            ("save_payloads", "对接端口", "有"),
            ("save_payloads", "质量 (t)", "2.500"),
            ("save_sites", "最大起飞质量 (t)", "0.000"),
        ):
            with self.subTest(label=label):
                page = self.client.get(reverse(f"ops:{route}", args=[self.save_a.pk]))
                self.assertContains(page, f'data-label="{label}">{value}</td>')

    def test_payload_list_preserves_type_and_reopens_invalid_edit(self):
        payload = self.save_a.payloads.create(name="远征", payload_type="PROBE", mass=2.5)
        url = reverse("ops:save_payloads", args=[self.save_a.pk])
        prefix = f"e{payload.pk}"
        page = self.client.post(url, {
            "action": "update", "prefix": prefix, "pk": payload.pk,
            f"{prefix}-name": "远征改", f"{prefix}-mass": "-1", f"{prefix}-payload_type": "PROBE",
            f"{prefix}-crew_capacity": "0", f"{prefix}-cost": "0",
        })
        self.assertContains(page, 'data-label="类型">探测器</td>')
        self.assertContains(page, f'id="dlg-edit-{payload.pk}" data-open="1"')
        self.assertContains(page, 'value="远征改"')
        self.assertContains(page, "载荷质量不能为负")
        payload.refresh_from_db()
        self.assertEqual(payload.mass, 2.5)

    def test_unknown_save_is_404(self):
        response = self.client.get(reverse("ops:save_rockets", args=[99999]))
        self.assertEqual(response.status_code, 404)

    def test_save_subnav_exists_and_highlights_current_page(self):
        content = self.client.get(
            reverse("ops:save_rockets", args=[self.save_a.pk])
        ).content.decode()
        subnav = content[content.index('class="app-subnav border-bottom"'):content.index("<main")]
        self.assertIn(f'href="/saves/{self.save_a.pk}/"', subnav)
        slugs = ("rockets", "payloads", "sites")
        for slug in slugs:
            with self.subTest(slug=slug):
                self.assertIn(f'href="/saves/{self.save_a.pk}/{slug}/"', subnav)
        self.assertIn("active", subnav_link(subnav, f"/saves/{self.save_a.pk}/rockets/"))
        self.assertNotIn("active", subnav_link(subnav, f"/saves/{self.save_a.pk}/payloads/"))
        # 侧栏「存档」在存档模块的任何页面上都高亮
        self.assertIn("active", subnav_link(content, "/saves/"))

    def test_no_admin_entry_anywhere(self):
        """文档 10 第 8.1 节：页面里没有「在后台编辑」按钮，导航里没有后台入口。"""
        for url in (
            reverse("core:home"),
            reverse("core:save_list"),
            reverse("ops:save_rockets", args=[self.save_a.pk]),
            reverse("ops:schedule"),
            reverse("fleet:rocket_detail", args=[self.rocket_a.pk]),
        ):
            content = self.client.get(url).content.decode()
            self.assertNotIn("在后台编辑", content)
            self.assertNotIn("/admin/", content)


class DialogProtocolTests(TestCase):
    """action 分流、缺参/非法参、以及跨存档越权（文档 12 第 4.2 / 8.2 节）。"""

    def setUp(self):
        self.save_a = Save.objects.create(name="存档 A")
        self.save_b = Save.objects.create(name="存档 B")
        self.rocket_a = Rocket.objects.create(name="A 的火箭", program=self.save_a)
        self.rocket_b = Rocket.objects.create(name="B 的火箭", program=self.save_b)
        self.url = reverse("ops:save_rockets", args=[self.save_a.pk])

    def test_missing_action_is_refused(self):
        response = self.client.post(self.url, {"name": "没有 action"})
        self.assertRedirects(response, self.url)
        self.assertEqual(Rocket.objects.count(), 2)          # 什么都没建

    def test_unknown_action_is_refused(self):
        response = self.client.post(self.url, {"action": "hack", "pk": self.rocket_a.pk})
        self.assertRedirects(response, self.url)
        self.assertTrue(Rocket.objects.filter(pk=self.rocket_a.pk).exists())

    def test_cross_save_update_is_refused(self):
        """拿别的存档的 pk 来改 → 拒绝，对方数据不变（防越权）。"""
        response = self.client.post(
            self.url,
            {"action": "update", "pk": self.rocket_b.pk, "prefix": f"e{self.rocket_b.pk}",
             f"e{self.rocket_b.pk}-name": "被篡改", f"e{self.rocket_b.pk}-series": "",
             f"e{self.rocket_b.pk}-manufacturer": "", f"e{self.rocket_b.pk}-diameter": "",
             f"e{self.rocket_b.pk}-first_flight_date": "",
             f"e{self.rocket_b.pk}-crew_capacity": "0", f"e{self.rocket_b.pk}-cost": "0",
             f"e{self.rocket_b.pk}-note": ""},
        )
        self.assertRedirects(response, self.url)
        self.rocket_b.refresh_from_db()
        self.assertEqual(self.rocket_b.name, "B 的火箭")

    def test_cross_save_delete_is_refused(self):
        response = self.client.post(
            self.url, {"action": "delete", "pk": self.rocket_b.pk, "confirmed": "yes"},
        )
        self.assertRedirects(response, self.url)
        self.assertTrue(Rocket.objects.filter(pk=self.rocket_b.pk).exists())

    def test_delete_without_confirmation_is_refused(self):
        response = self.client.post(self.url, {"action": "delete", "pk": self.rocket_a.pk})
        self.assertRedirects(response, self.url)
        self.assertTrue(Rocket.objects.filter(pk=self.rocket_a.pk).exists())



class FlightLogCrudTests(TestCase):
    """发射日志弹窗提交到存档主页。"""

    def setUp(self):
        self.save = Save.objects.create(name="生涯存档")
        self.other = Save.objects.create(name="另一个存档")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.rocket = Rocket.objects.create(name="本存档火箭", program=self.save)
        self.other_rocket = Rocket.objects.create(name="别人家的火箭", program=self.other)
        self.site = Site.objects.create(name="本存档发射场", program=self.save, body=self.body)
        self.url = reverse("ops:save_home", args=[self.save.pk])

    def payload(self, **overrides):
        data = {
            "name": "新任务", "state": FlightState.PLANNED, "planned_date": "2026-11-01",
            "actual_date": "", "rocket": self.rocket.pk, "payload": "", "site": self.site.pk,
            "crew_count": "0", "result_code": "", "rest_dv": "", "cost": "0", "detail": "",
        }
        data.update(overrides)
        return data

    def test_list_pages_render_without_program_field(self):
        """弹窗里没有「所属存档」字段。"""
        for name in (
            "save_rockets", "save_payloads", "save_sites",
        ):
            with self.subTest(url_name=name):
                response = self.client.get(reverse(f"ops:{name}", args=[self.save.pk]))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "所属存档")

    def test_date_inputs_render_as_native_date_type(self):
        html = self.client.get(self.url, {"action": "create", "entity": "flight"}).content.decode()
        # 「新增日志」弹窗，里面是 planned_date / actual_date 两个日期字段
        dialog = html.split('id="dlg-task"', 1)[1].split("</dialog>", 1)[0]
        self.assertEqual(dialog.count('type="date"'), 2)
        self.assertNotIn('type="text" name="planned_date"', html)

    def test_form_has_no_program_field(self):
        self.assertNotIn("program", FlightLogForm().fields)

    def test_form_limits_fk_choices_to_the_program(self):
        form = FlightLogForm(program=self.save)
        self.assertIn(self.rocket, form.fields["rocket"].queryset)
        self.assertNotIn(self.other_rocket, form.fields["rocket"].queryset)

    def test_create_flight_from_dialog(self):
        response = self.client.post(
            self.url, {"action": "create", "entity": "flight", **self.payload()},
        )
        self.assertRedirects(response, self.url)
        self.assertEqual(FlightLog.objects.get(name="新任务").program_id, self.save.pk)

    def test_log_and_launch_check_real_stage_numbers_not_stage_count(self):
        self.rocket.stages.create(stage_order=1)
        self.rocket.stages.create(stage_order=3)
        self.other_rocket.stages.create(stage_order=2)
        flight = self.save.flights.create(name="测试", rocket=self.rocket, site=self.site)
        for code, valid in ((-1, True), (1, True), (2, False), (3, True), (4, False)):
            with self.subTest(code=code):
                data = self.payload(state=FlightState.FAILED, actual_date="2026-11-01", result_code=code)
                self.assertEqual(FlightLogForm(data, program=self.save).is_valid(), valid)
                self.assertEqual(LaunchForm(data, flight=flight).is_valid(), valid)

    def test_changing_rocket_rechecks_failed_stage_and_keeps_input(self):
        self.rocket.stages.create(stage_order=3)
        other = self.save.rockets.create(name="另一个型号")
        flight = self.save.flights.create(
            name="旧任务", state=FlightState.FAILED, rocket=self.rocket, site=self.site,
            actual_date=date(2026, 11, 1), result_code=3,
        )
        data = self.payload(state="FAILED", actual_date="2026-11-01", result_code=3,
                            rocket=other.pk, detail="保留备注")
        response = self.client.post(self.url, {"action": "update", "entity": "flight", "pk": flight.pk, **data})
        self.assertContains(response, "所选火箭没有第 3 级")
        self.assertContains(response, "保留备注")
        self.assertContains(response, 'data-open="1"')
        flight.refresh_from_db()
        self.assertEqual(flight.rocket, self.rocket)

    def test_audit_reports_conflicts_without_rewriting_history(self):
        old = self.save.flights.create(name="旧计划", rocket=self.rocket, site=self.site,
                                       actual_date=date(2026, 1, 1), result_code=0)
        self.save.flights.create(name="缺失结果", state="LAUNCHED", rocket=self.rocket,
                                 site=self.site, actual_date=date(2026, 2, 1))
        self.save.flights.create(name="异常级序", state="FAILED", rocket=self.rocket,
                                 site=self.site, result_code=8)
        self.save.spacecraft.create(name="来源未发射", source_flight=old, body=self.body)
        self.other.spacecraft.create(name="跨存档来源", source_flight=old, body=self.body)
        before = list(FlightLog.objects.order_by("pk").values()), list(Spacecraft.objects.values())
        output = StringIO()
        call_command("audit_flights", stdout=output)
        for text in ("尚未执行的任务不能有实际发射日期", "尚未执行的任务不能有结果",
                     "未记录结果", "没有第 8 级", "必须填写实际发射日期", "来源发射必须属于当前存档",
                     "来源发射必须是已发射的任务", "5 条记录待人工确认"):
            self.assertIn(text, output.getvalue())
        self.assertEqual(before, (list(FlightLog.objects.order_by("pk").values()), list(Spacecraft.objects.values())))

    def test_create_flight_invalid_state_date_reopens_dialog(self):
        """模型 clean() 的规则要显示在弹窗里（200 + data-open），而不是 500 / 302。"""
        response = self.client.post(
            self.url,
            {"action": "create", "entity": "flight",
             **self.payload(state=FlightState.LAUNCHED, actual_date="")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "必须填写实际发射日期")
        self.assertContains(response, 'data-open="1"')
        self.assertFalse(FlightLog.objects.exists())

    def test_update_flight_from_dialog(self):
        flight = FlightLog.objects.create(
            name="旧任务", rocket=self.rocket, site=self.site, program=self.save,
        )
        response = self.client.post(
            self.url,
            {"action": "update", "pk": flight.pk, "entity": "flight",
             **self.payload(name="改过的任务")},
        )
        self.assertRedirects(response, self.url)
        flight.refresh_from_db()
        self.assertEqual(flight.name, "改过的任务")

    def test_delete_flight_from_dialog(self):
        flight = FlightLog.objects.create(
            name="要删的任务", rocket=self.rocket, site=self.site, program=self.save,
        )
        response = self.client.post(
            self.url, {"action": "delete", "entity": "flight", "pk": flight.pk, "confirmed": "yes"},
        )
        self.assertRedirects(response, self.url)
        self.assertFalse(FlightLog.objects.filter(pk=flight.pk).exists())


class SaveHomeTests(TestCase):
    def setUp(self):
        self.save = Save.objects.create(name="生涯 A")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.rocket = Rocket.objects.create(name="箭", program=self.save)
        self.site = Site.objects.create(name="场", program=self.save, body=self.body)
        self.flight = self.save.flights.create(name="登月", rocket=self.rocket, site=self.site)
        self.url = reverse("ops:save_home", args=[self.save.pk])

    def submit(self, action, **fields):
        return self.client.post(self.url, {"action": action, "pk": self.flight.pk, **fields})

    def test_home_replaces_old_lists(self):
        page = self.client.get(self.url)
        for slug in ("flights", "spacecraft"):
            path = f"{self.url}{slug}/"
            self.assertNotContains(page, path)
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.client.post(path).status_code, 404)
        schedule = self.client.get(reverse("ops:schedule"))
        self.assertContains(schedule, f'href="{self.url}#flight-{self.flight.pk}">登月</a>')
        self.assertContains(page, f'id="flight-{self.flight.pk}"')

    def test_next_launch_uses_first_dated_plan_and_skips_cancelled_flights(self):
        fields = {"rocket": self.rocket, "site": self.site}
        later = self.save.flights.create(name="后续", planned_date=date(2026, 4, 2), **fields)
        first = self.save.flights.create(name="首次", planned_date=date(2026, 4, 1), **fields)
        cancelled = self.save.flights.create(
            name="取消", state=FlightState.CANCELLED, planned_date=date(2026, 3, 1), **fields,
        )
        page = self.client.get(self.url)
        self.assertEqual(page.context["next_launch"], first)
        self.assertContains(page, "下次发射", count=1)
        self.assertContains(page, "待发计划", count=1)
        self.assertContains(page, "历史记录", count=1)
        html = page.content.decode()
        positions = [html.index(f'id="flight-{f.pk}"') for f in (first, later, self.flight, cancelled)]
        self.assertEqual(positions, sorted(positions))

    def test_no_next_launch_for_undated_plans(self):
        self.save.flights.create(name="待定", rocket=self.rocket, site=self.site)
        page = self.client.get(self.url)
        self.assertNotContains(page, "下次发射")
        self.assertNotContains(page, "历史记录")
        self.assertContains(page, "未定", count=2)

    def test_same_name_flights_have_separate_spacecraft_groups(self):
        self.submit("launch", actual_date="2026-04-01", result_code=0)
        second = self.save.flights.create(
            name=self.flight.name, rocket=self.rocket, site=self.site,
            state=FlightState.LAUNCHED, actual_date=date(2026, 4, 2), result_code=0,
        )
        for name, source in (("甲", self.flight), ("乙", self.flight), ("丙", second), ("独立", None)):
            self.save.spacecraft.create(name=name, body=self.body, source_flight=source)
        page = self.client.get(self.url)
        self.assertEqual([(f.pk, f.craft_count) for f in page.context["flights"]],
                         [(second.pk, 1), (self.flight.pk, 2)])
        self.assertContains(page, 'class="mission-select"', count=2)
        self.assertContains(page, 'data-source=', count=3)
        for flight, count in ((self.flight, 2), (second, 1)):
            self.assertContains(page, f'data-source="flight-{flight.pk}"', count=count)
            self.assertContains(page, f'href="{self.url}#flight-{flight.pk}"', count=count)

    def test_clearing_source_removes_link_and_count_but_keeps_craft(self):
        self.submit("launch", actual_date="2026-04-01", result_code=0)
        craft = self.save.spacecraft.create(name="独立卫星", body=self.body, source_flight=self.flight)
        self.assertContains(self.client.get(self.url), 'class="mission-count"')
        craft.source_flight = None
        craft.save(update_fields=["source_flight"])
        page = self.client.get(self.url)
        self.assertContains(page, craft.name)
        self.assertNotContains(page, 'class="mission-count"')
        self.assertNotContains(page, 'data-source=')
        self.assertNotContains(page, f'#flight-{self.flight.pk}')

    def test_source_links_only_target_local_flights(self):
        self.submit("launch", actual_date="2026-04-01", result_code=0)
        self.save.spacecraft.create(name="本地", body=self.body, source_flight=self.flight)
        other = Save.objects.create(name="其他存档")
        foreign = other.flights.create(
            name="其他任务", rocket=other.rockets.create(name="火箭"),
            site=other.sites.create(name="其他场", body=self.body),
        )
        self.save.spacecraft.create(name="旧记录", body=self.body, source_flight=foreign)
        other.spacecraft.create(name="外部卫星", body=self.body, source_flight=self.flight)
        page = self.client.get(self.url)
        self.assertEqual(page.context["flights"][0].craft_count, 1)
        self.assertContains(page, 'data-source=', count=1)
        self.assertNotContains(page, "外部卫星")
        self.assertContains(page, f'href="{self.url}#flight-{self.flight.pk}">登月</a>')
        self.assertNotContains(page, f'#flight-{foreign.pk}')
        self.assertNotContains(page, foreign.name)

    def test_home_opens_only_the_selected_record_dialog(self):
        craft = self.save.spacecraft.create(name="卫星", body=self.body)
        home = self.client.get(self.url)
        for entity, obj in (("flight", self.flight), ("spacecraft", craft)):
            for action in ("create", "update", "delete"):
                with self.subTest(entity=entity, action=action):
                    query = f"?action={action}&entity={entity}"
                    if action != "create":
                        query += f"&pk={obj.pk}"
                    self.assertContains(home, f'href="{query.replace("&", "&amp;")}"')
                    page = self.client.get(self.url + query)
                    self.assertContains(page, 'data-open="1"', count=1)
                    self.assertContains(page, f'name="entity" value="{entity}"')
                    self.assertNotContains(page, 'name="program"')
                    if action == "delete":
                        self.assertContains(page, f"「{obj.name}」")
                        self.assertContains(page, 'name="confirmed" value="yes"')
                    elif action == "update":
                        self.assertContains(page, f'value="{obj.name}"')

    def test_record_actions_are_save_scoped(self):
        other = Save.objects.create(name="另一存档")
        craft = self.save.spacecraft.create(name="卫星", body=self.body)
        url = reverse("ops:save_home", args=[other.pk])
        for entity, obj in (("flight", self.flight), ("spacecraft", craft)):
            for action in ("update", "delete"):
                params = {"action": action, "entity": entity, "pk": obj.pk, "confirmed": "yes"}
                self.assertEqual(self.client.get(url, params).status_code, 404)
                self.assertEqual(self.client.post(url, params).status_code, 404)
            self.submit("delete", entity=entity, pk=obj.pk)
            obj.refresh_from_db()

    def test_deleting_log_preserves_linked_spacecraft(self):
        self.submit("launch", result_code=0, actual_date="2026-12-01")
        craft = self.save.spacecraft.create(name="卫星", body=self.body, source_flight=self.flight)
        self.assertRedirects(self.submit("delete", entity="flight", confirmed="yes"), self.url)
        craft.refresh_from_db()
        self.assertIsNone(craft.source_flight_id)
        page = self.client.get(self.url)
        self.assertContains(page, f'id="spacecraft-{craft.pk}"')
        self.assertNotContains(page, 'data-source=')

    def test_home_routes_and_isolation(self):
        other = Save.objects.create(name="其他")
        other.spacecraft.create(name="外部卫星", body=self.body)
        self.save.spacecraft.create(name="本地卫星", body=self.body)
        for path in [self.url, reverse("ops:save_by_name", args=[self.save.name])]:
            page = self.client.get(path)
            self.assertContains(page, "登月")
            self.assertContains(page, "本地卫星")
            self.assertNotContains(page, "外部卫星")
        self.assertEqual(self.client.get("/saves/missing/").status_code, 404)
        self.assertEqual(self.client.post(reverse("ops:save_home", args=[other.pk]),
                                          {"action": "cancel", "pk": self.flight.pk}).status_code, 404)

    def test_launch_and_register(self):
        page = self.client.get(self.url, {"action": "launch", "pk": self.flight.pk})
        self.assertContains(page, 'data-open="1"')
        self.assertRedirects(self.submit("launch", result_code=0, actual_date="2026-12-01", rest_dv=0), self.url)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.state, FlightState.LAUNCHED)
        self.assertEqual(self.flight.rest_dv, 0)
        page = self.client.get(self.url, {"action": "register", "pk": self.flight.pk})
        self.assertContains(page, 'value="登月"')
        self.assertRedirects(self.submit("register", name="月球探测器", craft_type="PROBE",
                             body=self.body.pk, situation="ORBITING", crew_count=0,
                             source_flight=9999, is_active="on"), self.url)
        self.assertEqual(self.flight.spacecraft.get().name, "月球探测器")
        self.submit("launch", result_code=-1, actual_date="2026-12-02")
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.result_code, 0)

    def test_plan_and_reschedule(self):
        self.assertRedirects(self.submit("plan", name="新计划", rocket=self.rocket.pk,
                            site=self.site.pk, crew_count=0, cost=0, state="FAILED"), self.url)
        self.assertEqual(self.save.flights.get(name="新计划").state, FlightState.PLANNED)
        self.assertRedirects(self.submit("reschedule", planned_date="2026-12-12"), self.url)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.planned_date, date(2026, 12, 12))
        page = self.client.get(self.url, {"action": "reschedule", "pk": self.flight.pk})
        self.assertContains(page, 'value="2026-12-12"')

    def test_cancel_restore(self):
        params = {"action": "cancel", "pk": self.flight.pk}
        self.assertContains(self.client.get(self.url, params), "确认变更")
        self.assertRedirects(self.submit("cancel"), self.url)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.state, FlightState.CANCELLED)
        self.submit("launch", result_code=0, actual_date="2026-12-01")
        self.assertRedirects(self.submit("restore"), self.url)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.state, FlightState.PLANNED)
        self.assertIsNone(self.flight.actual_date)

    def test_quick_actions_do_not_overwrite_conflicting_history(self):
        self.flight.result_code = 2
        self.flight.save()
        self.submit("launch", result_code=0, actual_date="2026-12-01")
        self.submit("cancel")
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.state, FlightState.PLANNED)
        self.assertEqual(self.flight.result_code, 2)
        self.assertIsNone(self.flight.actual_date)

    def test_failure_retry_keeps_history(self):
        invalid = self.submit("launch", result_code=9, detail="保留输入")
        self.assertContains(invalid, "保留输入")
        self.assertContains(invalid, 'data-open="1"')
        self.assertRedirects(self.submit("launch", result_code=-1, actual_date="2026-12-01"), self.url)
        self.assertContains(self.client.get(self.url, {"action": "retry", "pk": self.flight.pk}), 'value="登月"')
        self.assertRedirects(self.submit("retry", name="重试", rocket=self.rocket.pk,
                            site=self.site.pk, crew_count=0, cost=0), self.url)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.state, FlightState.FAILED)
        retry = self.save.flights.get(name="重试")
        self.assertEqual(retry.state, FlightState.PLANNED)
        self.assertIsNone(retry.result_code)

    def test_invalid_combinations(self):
        for state, code in [(FlightState.PLANNED, 0), (FlightState.CANCELLED, -1),
                            (FlightState.LAUNCHED, 1), (FlightState.FAILED, 0)]:
            self.flight.state = state
            self.flight.result_code = code
            with self.assertRaises(ValidationError) as error:
                self.flight.clean()
            self.assertIn("result_code", error.exception.message_dict)
