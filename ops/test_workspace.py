"""Spec 14 第三阶段：会话隔离、工作台、跨页定位与历史快照。"""

from datetime import date, timedelta
from urllib.parse import urlencode

from django.test import Client, TestCase
from django.urls import reverse

from core.models import Body
from core.workspace import CURRENT_SAVE
from fleet.models import RocketStage
from parts.models import Engine, FuelTank
from services.orbital import liftoff_performance, vehicle_delta_v

from .listing import PAGE_SIZE
from .models import FlightState, Save


class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.body = Body.objects.create(name="Kerbin", radius=600000, mu=3.5316e12, has_atmosphere=True)
        cls.a = Save.objects.create(name="甲")
        cls.b = Save.objects.create(name="乙")
        cls.rocket = cls.a.rockets.create(name="开拓")
        cls.site = cls.a.sites.create(name="基地", body=cls.body)
        cls.other = cls.b.flights.create(
            name="乙的任务", rocket=cls.b.rockets.create(name="另一型号"),
            site=cls.b.sites.create(name="另一基地", body=cls.body),
        )
        cls.url = reverse("ops:save_home", args=[cls.a.pk])

    def log(self, name, **kwargs):
        return self.a.flights.create(name=name, site=self.site, rocket=self.rocket, **kwargs)

    def test_session_switch_direct_links_and_deleted_save(self):
        self.assertIsNone(self.client.get("/").context["save"])
        self.client.get(reverse("ops:save_by_name", args=["甲"]))
        self.assertEqual(self.client.get("/").context["save"], self.a)
        self.assertIsNone(Client().get("/").context["save"])
        self.assertRedirects(self.client.post("/", {"save_id": self.b.pk}), "/")
        self.assertContains(self.client.get("/"), "乙的任务")
        self.client.get("/schedule/")
        self.assertEqual(self.client.session[CURRENT_SAVE], self.b.pk)
        self.client.get(reverse("fleet:rocket_detail", args=[self.rocket.pk]))
        self.assertEqual(self.client.session[CURRENT_SAVE], self.a.pk)
        self.a.delete()
        self.assertRedirects(self.client.get("/"), "/saves/")
        self.assertNotIn(CURRENT_SAVE, self.client.session)

    def test_switch_does_not_override_route_and_deletion_clears_session(self):
        self.client.get(self.url)
        self.assertRedirects(self.client.post("/", {"save_id": "bad"}), "/saves/")
        self.assertEqual(self.client.session[CURRENT_SAVE], self.a.pk)
        self.client.get(reverse("ops:save_sites", args=[self.b.pk]))
        self.assertEqual(self.client.session[CURRENT_SAVE], self.b.pk)
        self.client.post("/saves/", {"action": "delete", "confirmed": "yes", "pk": self.b.pk})
        self.assertNotIn(CURRENT_SAVE, self.client.session)

    def test_dashboard_uses_actual_dates_and_only_known_results(self):
        self.client.get(self.url)
        self.assertIsNone(self.client.get("/").context["rate"])
        self.log("待定")
        self.log("远期", planned_date="2035-01-01")
        self.log("近期", planned_date="2030-01-01")
        self.log("取消", state=FlightState.CANCELLED)
        self.log("失败", state=FlightState.FAILED, result_code=-1, actual_date="2023-07-01")
        self.log("成功", state=FlightState.LAUNCHED, result_code=0, actual_date="2023-06-30",
                 planned_date="2031-01-01")
        self.log("未知", state=FlightState.LAUNCHED, actual_date="2023-07-02")
        self.a.spacecraft.create(name="在役", body=self.body)
        self.a.spacecraft.create(name="退役", body=self.body, is_active=False)
        response = self.client.get("/")
        ctx = response.context
        self.assertEqual((ctx["planned_count"], ctx["active_count"], ctx["rocket_count"]), (3, 1, 1))
        self.assertEqual([f.name for f in ctx["upcoming"]], ["近期", "远期", "待定"])
        self.assertEqual([f.name for f in ctx["recent"]], ["未知", "失败", "成功"])
        self.assertEqual((ctx["rate"], ctx["known"]), (50, 2))
        self.assertNotContains(response, self.other.name)

    def test_search_both_columns_preserves_query_through_edit(self):
        for i in range(PAGE_SIZE + 2):
            self.log(f"任务 + {i}", planned_date="2026-02-01")
            self.a.spacecraft.create(name=f"卫星 {i}", body=self.body)
        self.log("任务 + 旧", planned_date="2025-01-01")
        self.a.spacecraft.create(name="卫星 退役", body=self.body, is_active=False)
        query = urlencode({
            "flight-q": "任务 +", "flight-state": "PLANNED", "flight-page": 2,
            "flight-start": "2026-02-01", "flight-end": "2026-02-01",
            "craft-q": "卫星", "craft-state": "active", "craft-page": 2,
        })
        url = self.url + "?" + query
        ctx = self.client.get(url).context
        self.assertEqual((len(ctx["flights"]), len(ctx["spacecraft"])), (2, 2))
        task = ctx["flights"][0]
        self.assertIn("craft-page=2", ctx["log_page"].links[0][1])
        action = f"?action=reschedule&pk={task.pk}&{query}"
        bad = self.client.post(self.url + action, {"action": "reschedule", "pk": task.pk, "planned_date": "bad"})
        self.assertEqual(bad.context["log_page"].number, 2)
        self.assertContains(bad, 'data-open="1"')
        self.assertRedirects(self.client.post(self.url + action, {
            "action": "reschedule", "pk": task.pk, "planned_date": "2027-01-01",
        }), url)
        self.assertEqual(len(self.client.get(url).context["flights"]), 1)

    def test_date_filter_and_cross_page_sources(self):
        for i in range(PAGE_SIZE):
            self.log(f"新计划 {i}")
        source = self.log("原任务", state="LAUNCHED", actual_date="2025-03-04", planned_date="2025-01-01")
        self.a.spacecraft.create(name="独立", body=self.body)
        self.a.spacecraft.create(name="有来源", body=self.body, source_flight=source)
        self.a.spacecraft.create(name="错误来源", body=self.body, source_flight=self.other)
        response = self.client.get(self.url, {
            "craft-start": "2025-03-04", "craft-end": "2025-03-04", "craft-state": "ORBITING",
        })
        self.assertEqual([c.name for c in response.context["spacecraft"]], ["有来源"])
        self.assertContains(response, f'?flight-page=2#flight-{source.pk}')
        self.assertNotContains(response, f'aria-describedby="mission-dates-{source.pk}"')
        self.assertContains(self.client.get("/"), f'?flight-page=2#flight-{source.pk}')
        self.assertContains(self.client.get(self.url + "?flight-page=2"), f'id="flight-{source.pk}"')
        self.assertEqual(self.client.get(self.url, {"flight-state": "LAUNCHED"}).context["flights"], [source])

    def test_associated_craft_outside_page_are_reachable_without_cross_save_leaks(self):
        source = self.log("组网", state="LAUNCHED", actual_date="2026-01-01")
        for i in range(PAGE_SIZE + 1):
            self.a.spacecraft.create(name=f"卫星 {i}", body=self.body, source_flight=source)
        self.a.spacecraft.create(name="独立", body=self.body)
        response = self.client.get(self.url)
        self.assertContains(response, f'?craft-source={source.pk}#spacecraft')
        filtered = self.client.get(self.url, {"craft-source": source.pk, "craft-page": 2})
        self.assertEqual(len(filtered.context["spacecraft"]), 1)
        self.assertNotContains(filtered, "独立")
        foreign = self.client.get(self.url, {"craft-source": self.other.pk})
        self.assertNotContains(foreign, self.other.name)
        self.assertFalse(foreign.context["spacecraft"])

    def test_schedule_cross_save_undated_filters_and_anchors(self):
        day = date(2026, 2, 1)
        for i in range(PAGE_SIZE + 1):
            task = self.log(f"发射{i}", planned_date=day + timedelta(days=i))
        response = self.client.get("/schedule/?schedule-page=2")
        self.assertEqual(response.context["flights"], [task, self.other])
        self.assertContains(response, f'{self.url}?flight-page=2#flight-{task.pk}', count=2)
        response = self.client.get("/schedule/", {"schedule-q": "乙", "schedule-state": "undated"})
        self.assertEqual(response.context["flights"], [self.other])
        response = self.client.get("/schedule/", {
            "schedule-start": task.planned_date, "schedule-save": self.a.pk, "schedule-state": "dated",
        })
        self.assertEqual(response.context["flights"], [task])
        response = self.client.get("/schedule/?schedule-start=2026-05-01&schedule-end=2026-01-01")
        self.assertContains(response, "起始日期不能晚于截止日期")
        self.assertFalse(response.context["flights"])

    def test_snapshot_survives_mutated_design_and_partial_edits(self):
        tank = FuelTank.objects.create(name="初始储罐", capacity=800, dry_mass=.5)
        engine = Engine.objects.create(name="初始引擎", thrust_asl=220, dry_mass=1, isp_asl=300, isp_vac=320)
        payload = self.a.payloads.create(name="初始载荷", mass=2.5)
        for n in (1, 2):
            RocketStage.objects.create(rocket=self.rocket, stage_order=n, engine=engine, engine_count=n,
                                       fuel_tank=tank, tank_count=1, structure_mass=.3)
        task = self.log("试验", payload=payload, cost=321)
        data = {"action": "launch", "pk": task.pk, "actual_date": "2026-01-01", "result_code": 2}
        self.assertRedirects(self.client.post(self.url, data), self.url)
        task.refresh_from_db()
        snap = task.snapshot
        rows = vehicle_delta_v(self.rocket, payload.mass)
        self.assertEqual(snap["total_dv"], rows[-1]["cumulative"])
        self.assertEqual(snap["twr"], liftoff_performance(
            self.rocket.stages.get(stage_order=1), rows[0]["m0"], self.body,
        )["twr"])
        self.assertEqual([s["engine_count"] for s in snap["stages"]], [1, 2])
        self.assertEqual((snap["cost"], snap["payload_mass"]), (321, 2.5))
        engine.name, engine.isp_asl = "后来引擎", 500
        engine.save()
        tank.capacity = 2000
        tank.save()
        payload.mass = 99
        payload.save()
        self.rocket.name = "后来型号"
        self.rocket.save()
        self.rocket.stages.all().delete()
        task.cost = 888
        task.save()
        self.client.post(self.url, data)
        task.refresh_from_db()
        self.assertEqual(task.snapshot, snap)
        response = self.client.get(self.url)
        self.assertContains(response, "初始引擎")
        self.assertContains(response, "发射快照 · 开拓")

    def test_legacy_no_backfill_and_transition_with_no_stages(self):
        legacy = self.log("旧记录", state="LAUNCHED", actual_date="2020-01-01")
        legacy.detail = "核实"
        legacy.save()
        self.assertIsNone(legacy.snapshot)
        self.assertContains(self.client.get(self.url), "历史配置未知")
        task = self.log("新记录")
        self.client.post(self.url, {"action": "launch", "pk": task.pk, "result_code": 0})
        task.refresh_from_db()
        self.assertIsNone(task.snapshot)
        task.actual_date = date(2026, 12, 1)
        task.state = FlightState.LAUNCHED
        task.save(update_fields=["state", "actual_date"])
        task.refresh_from_db()
        self.assertIsNone(task.snapshot["total_dv"])
        self.assertIsNone(task.snapshot["twr"])
        self.assertEqual(task.snapshot["payload_mass"], 0)
