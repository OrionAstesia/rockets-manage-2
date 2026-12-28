"""Spec 17 KSP-1。测试只使用合成的 ConfigNode 片段。"""

from unittest.mock import patch
from uuid import UUID

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.models import Body
from services.ksp import MAX_BYTES, SaveFileError, read_snapshot
from spaceflight.models import CraftType, Spacecraft

from .ksp import build_preview
from .models import Save


def node(name, *lines):
    return "\n".join([name, "{", *lines, "}"])


def game(*vessels):
    return node("GAME", "Title = 星海 (CAREER)", "Mode = CAREER", "version = 1.12.5",
                node("FLIGHTSTATE", "UT = 123.45", *vessels))


def vessel(i, *, name="星舟", kind="Probe", state="ORBITING", ident="Squad/Kerbin",
           ref="1", sma="700000", ecc="0", inc="90", extra=""):
    return node("VESSEL", f"pid = {i:032x}", f"name = {name}", f"type = {kind}",
                f"sit = {state}", extra, node("ORBIT", f"IDENT = {ident}", f"REF = {ref}",
                                             f"SMA = {sma}", f"ECC = {ecc}", f"INC = {inc}"))


def upload(text, filename="快速存档.sfs"):
    return SimpleUploadedFile(filename, text.encode())


class SnapshotTests(SimpleTestCase):
    def test_only_direct_fields_and_repeated_crew(self):
        part = node("PART", "crew = A", "crew =", "crew = B", "name = 错误",
                    "persistentId = 4321", node("MODULE", "crew = C", node("ORBIT", "SMA = 1")))
        lines = game(node("MISSION", vessel(1)), vessel(2, name=" 星 = 月 ",
                     extra=part + "\n" + node("PART", "crew = D")), vessel(3))
        for newline in ("\r\n", "\r", "\n"):
            with self.subTest(newline=newline):
                data = "\ufeff\n" + lines.replace("\n", newline)
                snapshot = read_snapshot(upload(data, "persistent.SFS"))
                self.assertEqual(snapshot.header["UT"], "123.45")
                first, second = snapshot.vessels
                self.assertEqual(first.fields["name"], "星 = 月")
                self.assertEqual(first.orbit["SMA"], "700000")
                self.assertEqual(first.crew_count, 3)
                self.assertEqual(second.crew_count, 0)
                self.assertEqual(second.pid, UUID(int=3).hex)

    def test_structural_errors_abort_even_after_valid_records(self):
        for text in ("", game() + "\n}", game(vessel(1))[:-2], node("GAME"),
                     game() + "\n" + game(), node("GAME", node("FLIGHTSTATE"), node("FLIGHTSTATE")),
                     node("GAME", node("SCENARIO", node("FLIGHTSTATE"))), game() + "\nORBIT"):
            with self.subTest(text=text), self.assertRaises(SaveFileError):
                read_snapshot(upload(text))
        with self.assertRaisesMessage(SaveFileError, "UTF-8"):
            read_snapshot(SimpleUploadedFile("bad.sfs", b"\xff"))
        with self.assertRaisesMessage(SaveFileError, ".sfs"):
            read_snapshot(upload(game(), "backup.craft"))

    def test_size_limit_checks_reported_and_actual_size(self):
        self.assertEqual(MAX_BYTES, 64 * 1024 * 1024)
        file = upload(game())
        with patch("services.ksp.MAX_BYTES", file.size):
            self.assertEqual(read_snapshot(file).vessels, [])
            file.size += 1
            with self.assertRaisesMessage(SaveFileError, "64 MiB"):
                read_snapshot(file)
            larger = upload(game() + "\n")
            larger.size = 1
            with self.assertRaisesMessage(SaveFileError, "64 MiB"):
                read_snapshot(larger)


class PreviewTests(TestCase):
    fixtures = [settings.BASE_DIR / "fixtures/bodies.json"]

    @classmethod
    def setUpTestData(cls):
        cls.save = Save.objects.create(name="星海")
        cls.url = reverse("ops:ksp_preview", args=[cls.save.pk])

    def preview(self, *records, stock_refs=False):
        snapshot = read_snapshot(upload(game(*records)))
        with self.assertNumQueries(1):  # 一次查询所有天体，校验不逐条查库。
            return build_preview(snapshot, self.save, stock_refs=stock_refs)

    def test_classification_period_and_ground_cleanup(self):
        p = self.preview(
            vessel(1, kind="Station"), vessel(2, kind="Relay", inc="180"),
            vessel(3, kind="Rover", state="LANDED", sma="NaN"),
            vessel(4, kind="Ship", state="SPLASHED", inc="999"),
            vessel(5, kind="Lander", state="FLYING"), vessel(6, state="ESCAPING"),
            vessel(7, kind="Flag"), vessel(8, kind="SpaceObject"), vessel(9, kind="Debris"),
            vessel(10, kind="Plane"), vessel(11, state="PRELAUNCH"), vessel(12, state="SUB_ORBITAL"),
        )
        self.assertEqual(p["total"], 12)
        self.assertEqual(p["ignored_count"], 3)
        self.assertEqual(set(p["ignored"]), {"旗帜", "太空物体", "残骸"})
        self.assertEqual(len(p["pending"]), 3)
        rows = p["candidates"]
        self.assertEqual([r.craft.craft_type for r in rows], [
            CraftType.STATION, CraftType.RELAY_SAT, CraftType.ROVER,
            CraftType.OTHER, CraftType.LANDER, CraftType.PROBE,
        ])
        self.assertIn("Kerbin 天", rows[0].period)
        for row in rows[2:]:
            craft = row.craft
            self.assertEqual((craft.sma, craft.eccentricity, craft.inclination), (None, None, None))
            self.assertIn("清空", row.reasons[0])
            self.assertEqual(row.period, "—")

    def test_pid_identity_and_name_validation(self):
        repeated = vessel(15).replace(UUID(int=15).hex, str(UUID(int=15)).upper())
        missing = vessel(3).replace("pid =", "launchID =")
        p = self.preview(vessel(15), repeated, missing, vessel(4).replace(UUID(int=4).hex, "bad"),
                         vessel(5, name=" "), vessel(6, name="名" * 61), vessel(7, name="名" * 60))
        self.assertEqual(len(p["pending"]), 6)
        self.assertTrue(all("重复" in r.reasons[0] for r in p["pending"][:2]))
        self.assertEqual(p["pending"][-1].raw.fields["name"], "名" * 61)
        self.assertEqual(p["candidates"][0].raw.pid, UUID(int=7).hex)

    def test_orbit_errors_are_local_to_one_record(self):
        bad = [vessel(1, sma="600000"), vessel(2, sma="-1"), vessel(3, ecc="-0.1"),
               vessel(4, ecc="1"), vessel(5, inc="181"), vessel(6, sma="NaN"),
               vessel(7, ecc="inf"), vessel(8, inc=""), vessel(9, sma="1e200"),
               vessel(10, sma="bad", extra="alt = 700000"), vessel(11).replace("ORBIT\n", "MOD\n")]
        p = self.preview(*bad, vessel(12))
        self.assertEqual(len(p["pending"]), len(bad))
        self.assertTrue(all(r.reasons for r in p["pending"]))
        self.assertEqual(len(p["candidates"]), 1)

    def test_ident_priority_and_explicit_ref_fallback(self):
        Body.objects.filter(name="Kerbin").update(mu=None)
        old = vessel(1, ident="", ref="6")
        self.assertIn("勾选", self.preview(old)["pending"][0].reasons[0])
        p = self.preview(old, vessel(2, ident="Mod/Kerbin"), vessel(3, ref="2"),
                         vessel(4, ident="", ref="42"), vessel(5, ident="Squad/Moho"),
                         vessel(6, ident="Squad/Sun", ref="0", sma="300000000"),
                         vessel(7), stock_refs=True)
        self.assertEqual([r.body for r in p["candidates"]], ["Duna", "Kerbol", "Kerbin"])
        self.assertEqual(p["candidates"][-1].period, "—")
        self.assertEqual(len(p["pending"]), 4)

    @override_settings(FILE_UPLOAD_MAX_MEMORY_SIZE=0)
    def test_preview_scoped_read_only_and_escaped(self):
        other = Save.objects.create(name="另一个项目")
        Spacecraft.objects.create(program=other, name="星舟", body=Body.objects.first(), note="私有备注")
        data = game(vessel(1), vessel(2, name="<script>危险</script>",
                                      extra=node("PART", "crew = 不应输出", "secret = 模组数据")))
        data = data.replace("星海", "别名").replace("CAREER", "SANDBOX")
        with CaptureQueriesContext(connection) as queries:
            response = self.client.post(self.url, {"snapshot": upload(data), "program": other.pk})
        self.assertTrue(all(q["sql"].startswith("SELECT") for q in queries))
        self.assertContains(response, "&lt;script&gt;危险&lt;/script&gt;")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.context["crew"], 1)
        self.assertEqual(len(response.context["warnings"]), 2)
        self.assertEqual([r.craft.program for r in response.context["candidates"]], [self.save] * 2)
        for text in ("<script>", "不应输出", "模组数据", "私有备注", "另一个项目", "<form"):
            self.assertNotContains(response, text)

    def test_empty_and_name_route(self):
        home = self.client.get(reverse("ops:save_by_name", args=[self.save.name]), follow=True)
        self.assertContains(home, 'data-open-dialog="dlg-ksp"')
        self.assertContains(home, self.url)
        response = self.client.post(self.url, {"snapshot": upload(game())})
        self.assertContains(response, "没有直属航天器")
        self.assertEqual(response.context["warnings"], [])
        self.assertEqual(response.context["total"], 0)

    def test_invalid_requests_do_not_write(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.url).status_code, 403)
        self.assertEqual(self.client.post(reverse("ops:ksp_preview", args=[999])).status_code, 404)
        for data in ({"snapshot": "persistent.sfs"}, {"snapshot": [upload(game()), upload(game())]},
                     {"snapshot": upload(game()), "extra": upload(game())},
                     {"snapshot": upload(game(vessel(1))[:-1])}):
            with self.subTest(keys=data.keys()), CaptureQueriesContext(connection) as queries:
                response = self.client.post(self.url, data)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(all(q["sql"].startswith("SELECT") for q in queries))
        self.assertFalse(Spacecraft.objects.exists())
