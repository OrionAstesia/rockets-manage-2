"""火箭设计与级序分析。使用三级火箭夹具核对性能、展示与操作流程。"""

import re
from datetime import date
from unittest.mock import patch

from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from core.models import Body
from ops.models import FlightLog, Save
from services.orbital import vehicle_delta_v

from .models import Rocket
from .tests import ThreeStageRocketMixin


class PerformanceTests(ThreeStageRocketMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("fleet:rocket_detail", args=[self.rocket.pk])
        self.engine.thrust_asl = 250
        self.engine.thrust_vac = 300
        self.engine.save()
        self.kerbin = Body.objects.create(name="Kerbin", radius=600000, mu=3.5316e12, has_atmosphere=True)
        self.mun = Body.objects.create(name="Mun", radius=200000, mu=6.513839e10)
        self.site = self.save.sites.create(name="基地", body=self.kerbin)
        self.payload = self.save.payloads.create(name="探测器", mass=2.0)

    def test_payload_reduces_every_delta_v_and_twr(self):
        empty = self.client.get(self.url).context
        loaded = self.client.get(self.url, {"payload": self.payload.pk}).context
        self.assertAlmostEqual(empty["launch_mass"], 20.1)
        self.assertAlmostEqual(loaded["launch_mass"], 22.1)
        self.assertAlmostEqual(empty["total_dv"], sum(row["delta_v"] for row in vehicle_delta_v(self.rocket)))
        self.assertGreater(empty["total_dv"], loaded["total_dv"])
        for a, b in zip(empty["stage_rows"], loaded["stage_rows"]):
            self.assertGreater(a["delta_v"], b["delta_v"])
        self.assertAlmostEqual(loaded["performance"]["gravity"], 9.81)
        self.assertAlmostEqual(loaded["performance"]["twr"], 250 / (22.1 * 9.81))
        self.assertGreater(empty["performance"]["twr"], loaded["performance"]["twr"])

    def test_airless_thrust_and_gravity_do_not_change_delta_v(self):
        self.rocket.stages.filter(stage_order=1).update(engine_count=2)
        kerbin = self.client.get(self.url).context
        mun = self.client.get(self.url, {"body": self.mun.pk}).context
        self.assertEqual(kerbin["performance"]["thrust"], 500)
        self.assertEqual(mun["performance"]["thrust"], 600)
        self.assertAlmostEqual(mun["performance"]["twr"], 600 / (21.1 * self.mun.mu / self.mun.radius ** 2))
        self.assertEqual(kerbin["total_dv"], mun["total_dv"])

    def test_metrics_and_stage_shares_describe_calculated_payload(self):
        response = self.client.get(self.url, {"payload": self.payload.pk})
        self.assertContains(response, "<dd>22.10</dd>")
        self.assertContains(response, "<dd>250.0</dd>")
        self.assertContains(response, "<dd>1.15</dd>")
        self.assertContains(response, "探测器 · 2.0 t")
        self.assertContains(response, "第 1 级全推力 · 海平面")
        self.assertContains(response, 'class="dv-share"', count=3)
        total = response.context["total_dv"]
        for row in response.context["stage_rows"]:
            share = round(row["delta_v"] / total * 100)
            self.assertContains(response, f'width: {share}%')

    def test_diagram_and_table_share_stage_keys_and_display_order(self):
        response = self.client.get(self.url, {"payload": self.payload.pk})
        html = response.content.decode()
        ids = [str(row["stage"].pk) for row in reversed(response.context["stage_rows"])]
        self.assertEqual(re.findall(r'data-stage="(\d+)"', html), ids + ids)
        self.assertContains(response, 'type="button" class="stage-node"', count=3)
        self.assertContains(response, 'type="button" class="stage-select"', count=3)
        self.assertContains(response, 'aria-label="选择第 1 级，起飞级"', count=1)
        self.assertContains(response, 'data-value="m0">22.10</bdi>')
        self.assertNotContains(response, "核对级序")

    def test_single_stage_and_empty_rocket(self):
        self.rocket.stages.exclude(stage_order=1).delete()
        response = self.client.get(self.url)
        self.assertContains(response, "级序示意 · 非等比例")
        self.assertContains(response, 'class="stage-node"', count=1)
        self.assertContains(response, 'class="stage-first"', count=1)
        self.rocket.stages.all().delete()
        response = self.client.get(self.url)
        self.assertNotContains(response, "级序示意")
        self.assertNotContains(response, "stage-readout")
        self.assertContains(response, "还没有配置级")

    def test_broken_order_is_marked_without_repairing_it_on_get(self):
        stages = self.rocket.stages
        stages.filter(stage_order=2).delete()
        response = self.client.get(self.url)
        self.assertContains(response, "级序不连续")
        self.assertContains(response, 'class="stage-node order-break"', count=1)
        self.assertEqual(list(stages.order_by("stage_order").values_list("stage_order", flat=True)), [1, 3])
        stages.filter(stage_order=1).delete()
        response = self.client.get(self.url)
        self.assertContains(response, "缺少第 1 级")
        self.assertContains(response, "选择第 3 级，级序待核查")
        self.assertNotContains(response, 'class="stage-first"')

    def test_low_twr_and_stale_notice_are_independent_of_planning(self):
        response = self.client.get(self.url, {"payload_mass": 50})
        self.assertContains(response, "当前推力不足以垂直起飞")
        self.assertContains(response, 'id="performance-stale"')
        self.assertNotContains(response, 'data-open-dialog="dlg-plan"')
        self.site.delete()
        response = self.client.get(self.url)
        self.assertContains(response, "先添加发射场")
        self.assertContains(response, 'id="performance-stale"')
        self.assertNotContains(response, "当前推力不足以垂直起飞")
        self.assertNotContains(response, 'id="dlg-plan"')

    def test_invalid_and_foreign_payloads_are_not_treated_as_empty(self):
        other = Save.objects.create(name="其他存档")
        foreign = other.payloads.create(name="外存档月球车", mass=22.0)
        for query in ({"payload": foreign.pk}, {"payload_mass": "-1"}, {"payload_mass": "nan"},
                      {"payload": self.payload.pk, "payload_mass": 1}, {"body": 999999}):
            with self.subTest(query=query):
                response = self.client.get(self.url, query)
                self.assertTrue(response.context["simulation"].errors)
                self.assertNotContains(response, "外存档月球车")
                self.assertNotContains(response, 'id="dlg-plan"')
                self.assertNotContains(response, 'class="performance-metrics"')
                self.assertContains(response, "请修正模拟参数后重新计算")
                self.assertNotIn("performance", response.context)

    def test_missing_data_does_not_turn_partial_sum_into_total(self):
        unknown = Body.objects.create(name="未知")
        self.rocket.stages.filter(stage_order=2).update(engine_count=0)
        response = self.client.get(self.url, {"body": unknown.pk})
        self.assertContains(response, "第 2 级 Δv 不完整")
        self.assertContains(response, "重力参数或半径")
        self.assertNotContains(response, 'class="dv-share"')
        self.assertContains(response, 'class="total-dv">—')
        self.assertContains(response, "测试引擎 ×0")
        self.assertIsNone(response.context["performance"]["twr"])
        self.assertIsNone(response.context["total_dv"])
        self.assertIsNotNone(response.context["stage_rows"][2]["delta_v"])
        self.assertIsNone(response.context["stage_rows"][2]["cumulative"])
        self.rocket.stages.filter(stage_order=1).delete()
        response = self.client.get(self.url)
        self.assertContains(response, "请先配置第 1 级")
        self.assertIsNone(response.context["performance"]["twr"])

    def plan_data(self):
        return {
            "action": "plan", "plan-name": "首次发射", "plan-site": self.site.pk,
            "plan-crew_count": "0", "plan-cost": 100, "plan-planned_date": "2027-01-01",
        }

    def test_plan_uses_calculated_rocket_and_payload_even_if_posted_fields_change(self):
        path = f"{self.url}?payload={self.payload.pk}&body={self.kerbin.pk}"
        response = self.client.get(path)
        form = response.context["plan_form"]
        self.assertEqual(form["rocket"].value(), self.rocket.pk)
        self.assertEqual(form["payload"].value(), self.payload.pk)
        self.assertEqual(form["site"].value(), self.site.pk)
        response = self.client.post(path, {**self.plan_data(), "plan-rocket": 9999, "plan-payload": ""})
        self.assertRedirects(response, reverse("ops:save_home", args=[self.save.pk]))
        flight = FlightLog.objects.get()
        self.assertEqual((flight.program, flight.rocket, flight.payload), (self.save, self.rocket, self.payload))
        self.assertEqual(flight.state, "PLANNED")
        self.assertEqual(flight.planned_date, date(2027, 1, 1))
        self.assertContains(self.client.get(reverse("ops:schedule")), "首次发射")

    def test_manual_mass_cannot_be_saved_as_a_plan(self):
        for mass in (0, 2):
            path = f"{self.url}?payload_mass={mass}"
            response = self.client.get(path)
            self.assertAlmostEqual(response.context["launch_mass"], 20.1 + mass)
            self.assertContains(response, "改为空载并重新计算")
            self.assertNotContains(response, 'id="dlg-plan"')
            self.client.post(path, self.plan_data())
            self.assertFalse(FlightLog.objects.exists())
        self.client.post(self.url, self.plan_data())
        self.assertIsNone(FlightLog.objects.get().payload)

    def test_foreign_site_reopens_plan_with_original_payload_and_inputs(self):
        other = Save.objects.create(name="其他存档")
        site = other.sites.create(name="外部基地", body=self.kerbin)
        response = self.client.post(f"{self.url}?payload={self.payload.pk}",
                                    {**self.plan_data(), "plan-site": site.pk})
        self.assertContains(response, 'id="dlg-plan" data-open="1"')
        self.assertContains(response, "首次发射")
        self.assertIn("site", response.context["plan_form"].errors)
        self.assertFalse(FlightLog.objects.exists())


class StageDesignTests(ThreeStageRocketMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("fleet:rocket_detail", args=[self.rocket.pk])
        self.a, self.b, self.c = self.rocket.stages.all()

    def assert_order(self, *expected):
        actual = list(self.rocket.stages.values_list("pk", "stage_order"))
        self.assertEqual(actual, [(stage.pk, i) for i, stage in enumerate(expected, 1)])

    def test_up_is_towards_the_top_and_down_towards_stage_one(self):
        path = self.url + "?payload_mass=3"
        response = self.client.post(path, {"action": "up", "pk": self.a.pk})
        self.assertRedirects(response, path)
        self.assert_order(self.b, self.a, self.c)
        self.client.post(self.url, {"action": "down", "pk": self.a.pk})
        self.assert_order(self.a, self.b, self.c)
        self.client.post(self.url, {"action": "up", "pk": self.c.pk})
        self.client.post(self.url, {"action": "down", "pk": self.a.pk})
        self.assert_order(self.a, self.b, self.c)

    def test_insert_at_occupied_position_and_reject_out_of_range(self):
        data = {"action": "insert", "insert-stage_order": 5, "insert-engine_count": 1,
                "insert-tank_count": 0, "insert-structure_mass": 1.5, "insert-separation_type": "STACK",
                "insert-note": "插入级"}
        response = self.client.post(self.url, data)
        self.assertContains(response, 'id="dlg-insert" data-open="1"')
        self.assert_order(self.a, self.b, self.c)
        response = self.client.post(self.url, {**data, "insert-stage_order": 2})
        self.assertRedirects(response, self.url)
        self.assert_order(self.a, self.rocket.stages.get(note="插入级"), self.b, self.c)

    def test_copy_above_and_delete_renumbers(self):
        self.client.post(self.url, {"action": "copy_stage", "pk": self.b.pk})
        clone = self.rocket.stages.get(stage_order=3)
        self.assert_order(self.a, self.b, clone, self.c)
        self.assertEqual(clone.engine, self.engine)
        self.assertEqual(clone.fuel_tank, self.tank)
        self.assertEqual(clone.structure_mass, self.b.structure_mass)
        self.client.post(self.url, {"action": "delete", "pk": self.b.pk, "confirmed": "yes"})
        self.assert_order(self.a, clone, self.c)

    def test_renumber_requires_confirmation_and_handles_gaps(self):
        self.rocket.stages.filter(pk=self.b.pk).update(stage_order=9)
        self.client.post(self.url, {"action": "renumber"})
        self.b.refresh_from_db()
        self.assertEqual(self.b.stage_order, 9)
        self.client.post(self.url, {"action": "renumber", "confirmed": "yes"})
        self.assert_order(self.a, self.c, self.b)

    def test_failed_bulk_write_rolls_back_deletion(self):
        with patch("fleet.design.RocketStage.objects.bulk_update", side_effect=IntegrityError):
            self.client.post(self.url, {"action": "delete", "pk": self.a.pk, "confirmed": "yes"})
        self.assert_order(self.a, self.b, self.c)

    def test_foreign_stage_is_not_moved_or_copied(self):
        other = self.save.rockets.create(name="其他火箭")
        stage = other.stages.create(stage_order=1)
        for action in ("up", "down", "copy_stage", "delete"):
            self.client.post(self.url, {"action": action, "pk": stage.pk, "confirmed": "yes"})
        self.assert_order(self.a, self.b, self.c)
        self.assertTrue(other.stages.filter(pk=stage.pk).exists())

    def test_copy_rocket_is_independent_and_does_not_copy_history(self):
        self.rocket.series = "A"
        self.rocket.first_flight_date = date(2026, 1, 1)
        self.rocket.save()
        site = self.save.sites.create(name="基地", body=Body.objects.create(name="Kerbin"))
        self.save.flights.create(name="原任务", rocket=self.rocket, site=site)
        response = self.client.post(self.url, {"action": "copy_rocket", "copy-name": self.rocket.name})
        self.assertContains(response, 'id="dlg-copy" data-open="1"')
        response = self.client.post(self.url, {"action": "copy_rocket", "copy-name": "改进型"})
        clone = Rocket.objects.get(name="改进型")
        self.assertRedirects(response, reverse("fleet:rocket_detail", args=[clone.pk]))
        self.assertEqual(clone.series, "A")
        self.assertEqual(clone.program, self.save)
        self.assertIsNone(clone.first_flight_date)
        self.assertFalse(clone.flights.exists())
        self.assertEqual(clone.stages.count(), 3)
        stage = clone.stages.get(stage_order=1)
        self.assertEqual(stage.engine, self.engine)
        self.assertEqual(stage.fuel_tank, self.tank)
        stage.structure_mass = 100
        stage.save()
        self.a.refresh_from_db()
        self.assertEqual(self.a.structure_mass, 0.2)
        self.assert_order(self.a, self.b, self.c)
