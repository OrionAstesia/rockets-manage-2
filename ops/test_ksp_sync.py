"""Spec 17 同步回归，所有提交都走与浏览器相同的两次上传。"""

from unittest.mock import patch
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from core.models import Body
from fleet.models import Rocket
from spaceflight.forms import SpacecraftForm
from spaceflight.models import Site, Spacecraft

from .models import FlightLog, FlightState, Save
from .test_ksp import game, node, upload, vessel


class KspSyncTests(TestCase):
    fixtures = [settings.BASE_DIR / "fixtures/bodies.json"]

    @classmethod
    def setUpTestData(cls):
        cls.save = Save.objects.create(name="星海")
        cls.body = Body.objects.get(name="Kerbin")
        cls.preview_url = reverse("ops:ksp_preview", args=[cls.save.pk])
        cls.confirm_url = reverse("ops:ksp_confirm", args=[cls.save.pk])

    def preview(self, *records, text=None, **params):
        self.text = text or game(*records)
        self.params = params
        response = self.client.post(self.preview_url, {"snapshot": upload(self.text), **params})
        self.assertEqual(response.status_code, 200)
        self.response = response
        self.plan = response.context
        return self.plan

    def confirm(self, *, status=200, text=None, url=None, **params):
        data = {
            "snapshot": upload(text or self.text),
            "token": self.plan["token"],
            "selected": list(self.plan["options"]),
            **self.params,
            **params,
        }
        response = self.client.post(url or self.confirm_url, data)
        self.assertEqual(response.status_code, status, response.content[:200])
        return response

    def test_create_selected_repeat_and_replay(self):
        records = [vessel(1), vessel(2, name="二号", state="LANDED"), vessel(3, kind="Flag")]
        plan = self.preview(*records)
        self.assertEqual(len(plan["add"]), 2)
        result = self.confirm(selected=[plan["add"][0].selection])
        self.assertEqual(result.json()["url"], reverse("ops:save_home", args=[self.save.pk]) + "#spacecraft")
        self.assertContains(self.client.get(result.json()["url"]), "新增 1，更新 0，绑定 0，跳过 2")
        craft = self.save.spacecraft.get()
        self.assertEqual(craft.ksp_pid, UUID(int=1).hex)
        self.assertTrue(craft.is_active)
        self.assertIsNone(craft.source_flight)
        self.confirm(status=400)
        self.assertEqual(len(self.preview(*records)["unchanged"]), 1)
        self.confirm()
        self.save.refresh_from_db()
        self.assertEqual(self.save.ksp_last_ut, 123.45)
        self.assertIsNotNone(self.save.ksp_synced_at)
        self.assertIsNone(self.save.spacecraft.get(name="二号").sma)
        self.assertEqual(len(self.preview(*records)["unchanged"]), 2)
        self.assertFalse(self.plan["options"])
        self.confirm(status=400)
        self.assertEqual(self.save.spacecraft.get(name="星舟").pk, craft.pk)
        self.assertEqual(Save.objects.get().ksp_synced_at, self.save.ksp_synced_at)

    def test_bind_then_update_preserves_identity_and_manual_fields(self):
        flight = FlightLog.objects.create(
            name="首发", state=FlightState.LAUNCHED, program=self.save,
            rocket=Rocket.objects.create(name="火箭", program=self.save),
            site=Site.objects.create(name="基地", body=self.body, program=self.save),
        )
        craft = self.save.spacecraft.create(
            name="星舟", body=self.body, note="留存", cached_period_sec=123, is_active=False,
            source_flight=flight,
        )
        plan = self.preview(vessel(1))
        self.assertEqual(plan["bind"][0].target, craft)
        self.confirm(status=400, selected=["update:" + UUID(int=1).hex])
        self.assertIsNone(Spacecraft.objects.get().ksp_pid)
        self.confirm()
        changed = vessel(1, name="新名称", state="LANDED", ident="Squad/Mun", ref="2",
                         kind="Lander", extra=node("PART", "crew = A"))
        row = self.preview(changed)["update"][0]
        self.assertEqual(len(row.changes), 8)
        self.assertIn(("半长轴 (m)", "700000.0", "空"), row.changes)
        self.confirm()
        craft.refresh_from_db()
        self.assertEqual((craft.name, craft.body.name, craft.crew_count), ("新名称", "Mun", 1))
        self.assertEqual((craft.sma, craft.eccentricity, craft.inclination), (None, None, None))
        self.assertEqual((craft.note, craft.is_active, craft.source_flight, craft.cached_period_sec),
                         ("留存", False, flight, 123))
        FlightLog.objects.filter(pk=flight.pk).update(state=FlightState.FAILED)
        plan = self.preview(vessel(1))
        self.assertFalse(plan["options"])
        self.assertIn("来源发射", plan["pending"][0].reasons[0])
        self.assertEqual(Spacecraft.objects.get().source_flight_id, flight.pk)

    def test_conflicts_never_merge_or_disclose_other_save(self):
        other = Save.objects.create(name="保密存档")
        other.spacecraft.create(name="跨档", body=self.body, ksp_pid=UUID(int=1).hex)
        self.save.spacecraft.create(name="已占用", body=self.body, ksp_pid=UUID(int=2).hex)
        self.save.spacecraft.create(name="同名手工", body=self.body)
        plan = self.preview(vessel(1), vessel(2, name="同名手工"), vessel(3, name="跨档"),
                            vessel(4, name="已占用"), vessel(5, name="重名"), vessel(6, name="重名"))
        self.assertEqual(len(plan["conflict"]), 5)
        self.assertEqual(len(plan["add"]), 1)
        self.assertFalse(plan["bind"])
        self.confirm(status=400, selected=["bind:" + UUID(int=3).hex])
        self.confirm()
        self.assertEqual(Spacecraft.objects.filter(ksp_pid=UUID(int=1).hex).count(), 2)
        self.assertIsNone(Spacecraft.objects.get(name="同名手工").ksp_pid)

    def test_omitted_updates_bindings_and_duplicate_ids_are_never_written(self):
        manual = self.save.spacecraft.create(name="手工", body=self.body)
        old = self.save.spacecraft.create(name="旧名", body=self.body, ksp_pid=UUID(int=1).hex)
        plan = self.preview(
            vessel(1, name="改名"), vessel(2, name="手工"), vessel(3, name="新增"),
            vessel(4, name="重复"), vessel(4, kind="Debris"),
        )
        self.assertEqual(len(plan["pending"]), 1)
        self.assertEqual(len(plan["options"]), 3)
        self.confirm(selected=[plan["add"][0].selection])
        manual.refresh_from_db()
        old.refresh_from_db()
        self.assertIsNone(manual.ksp_pid)
        self.assertEqual(old.name, "旧名")
        self.assertEqual(self.save.spacecraft.count(), 3)

    def test_missing_is_advisory_and_requires_reliable_snapshot(self):
        self.preview(*(vessel(i, name=str(i)) for i in range(1, 5)))
        self.confirm()
        records = [vessel(1, name="1"), vessel(2, kind="Debris"), vessel(3, sma="NaN")]
        self.assertEqual([obj.name for obj in self.preview(*records)["missing"]], ["4"])
        self.assertFalse(self.preview(*records, node("VESSEL", "name = 未知"))["missing"])
        self.assertFalse(self.preview()["missing"])
        self.assertFalse(self.preview(vessel(1, kind="Debris"))["missing"])
        self.preview(vessel(1, name="更名"))
        self.confirm()
        self.assertEqual(self.save.spacecraft.filter(is_active=True).count(), 4)
        self.assertEqual(len(self.preview(vessel(4, name="4"))["unchanged"]), 1)

    def test_preview_separates_rollback_acknowledgement_and_write_choices(self):
        self.save.ksp_last_ut = 200
        self.save.save()
        self.save.spacecraft.create(name="已关联", body=self.body, ksp_pid=UUID(int=1).hex, sma=720000)
        self.save.spacecraft.create(name="手工记录", body=self.body)
        self.preview(vessel(1, name="已关联"), vessel(2, name="手工记录"), vessel(3, name="新记录"))
        self.assertContains(self.response, 'class="ksp-risk"', count=1)
        self.assertContains(self.response, 'name="acknowledged"', count=1)
        self.assertContains(self.response, 'name="selected"', count=3)
        self.assertContains(self.response, ' checked', count=2)
        self.assertContains(self.response, '<th scope="col">当前值</th>', count=2)
        self.assertContains(self.response, '<th scope="col">同步后</th>', count=2)
        self.assertContains(self.response, '当前值</span>720000.0')
        self.assertContains(self.response, '同步后</span>700000.0')

    def test_time_or_identity_warnings_require_acknowledgement(self):
        self.preview(vessel(1))
        self.confirm()
        text = game(vessel(2, name="新星"))
        for old in (text.replace("123.45", "30"), text.replace("123.45", "NaN"),
                    text.replace("星海", "别名"), text.replace("CAREER", "SANDBOX")):
            with self.subTest(header=old[:90]):
                plan = self.preview(text=old)
                self.assertTrue(plan["warnings"])
                self.assertFalse(plan["missing"])
                self.confirm(status=400)
                self.assertEqual(Save.objects.get().ksp_last_ut, 123.45)
        self.preview(text=text.replace("123.45", "30"))
        self.confirm(acknowledged="on")
        self.assertEqual(Save.objects.get().ksp_last_ut, 30)
        self.assertEqual(self.save.spacecraft.count(), 2)

    def test_reject_stale_tampered_and_cross_save_requests(self):
        other = Save.objects.create(name="另一个存档")
        plan = self.preview(vessel(1, ident=""), stock_refs="on")
        key = plan["add"][0].selection
        self.confirm(status=400, text=self.text + "\n")
        self.confirm(status=400, stock_refs="")
        self.confirm(status=400, token="fake")
        self.confirm(status=400, selected=[])
        self.confirm(status=400, selected=[key, key])
        self.confirm(status=400, url=reverse("ops:ksp_confirm", args=[other.pk]), acknowledged="on")
        with patch("ops.ksp_sync.MAX_AGE", -1):
            self.confirm(status=400)
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.confirm_url).status_code, 403)
        self.assertEqual(self.client.get(self.confirm_url).status_code, 405)
        self.assertFalse(Spacecraft.objects.exists())
        self.assertFalse(Save.objects.filter(ksp_synced_at__isnull=False).exists())

    def test_concurrent_edits_invalidate_preview(self):
        craft = self.save.spacecraft.create(name="星舟", body=self.body)
        self.preview(vessel(1))
        Spacecraft.objects.filter(pk=craft.pk).update(note="并发编辑")
        self.confirm(status=400)
        self.assertIsNone(Spacecraft.objects.get().ksp_pid)
        self.preview(vessel(2, name="二号"))
        self.save.spacecraft.create(name="二号", body=self.body)
        self.confirm(status=400)
        self.assertIsNone(Save.objects.get().ksp_synced_at)

    def test_write_failure_rolls_back_entire_selection(self):
        self.preview(vessel(1), vessel(2, name="二号"))
        original = Spacecraft.save

        def fail_second(obj, **kwargs):
            if obj.name == "二号":
                self.assertTrue(self.save.spacecraft.exists())
                raise IntegrityError("模拟中途写入冲突")
            original(obj, **kwargs)

        with patch.object(Spacecraft, "save", fail_second):
            self.confirm(status=400)
        self.assertFalse(self.save.spacecraft.exists())
        self.assertIsNone(Save.objects.get().ksp_synced_at)


class KspMigrationTests(TransactionTestCase):
    def test_migration_leaves_old_records_unbound_and_enforces_scoped_uniqueness(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        previous = [("ops", "0002_initial"), ("spaceflight", "0001_initial")]
        try:
            executor.migrate(previous)
            apps = executor.loader.project_state(previous).apps
            save = apps.get_model("ops", "Save").objects.create(name="旧存档")
            body = apps.get_model("core", "Body").objects.create(name="Kerbin")
            old = apps.get_model("spaceflight", "Spacecraft").objects.create(
                name="未绑定", program=save, body=body, note="原备注",
            )
        finally:
            MigrationExecutor(connection).migrate(latest)
        craft = Spacecraft.objects.get(pk=old.pk)
        self.assertEqual(craft.note, "原备注")
        self.assertIsNone(craft.ksp_pid)
        self.assertIsNone(craft.program.ksp_last_ut)
        self.assertIsNone(craft.program.ksp_synced_at)
        self.assertNotIn("ksp_pid", SpacecraftForm.base_fields)
        other = craft.program.spacecraft.create(name="手工", body=craft.body)
        craft.ksp_pid = UUID(int=1).hex
        craft.save()
        other.ksp_pid = craft.ksp_pid
        with self.assertRaises(IntegrityError), transaction.atomic():
            other.save()
