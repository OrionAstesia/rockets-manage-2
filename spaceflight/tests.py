"""发射场经纬度与航天器轨道参数的 clean() 校验 + 前台 CRUD（改造文档 10 第 8.2 节）。"""

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from core.models import Body
from fleet.models import Rocket
from ops.models import Save

from .forms import SiteForm, SpacecraftForm
from .models import CraftType, Site, Situation, Spacecraft


class SiteCleanTests(TestCase):
    def setUp(self):
        self.save = Save.objects.create(name="测试存档")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)

    def test_valid_coordinates_pass(self):
        Site(
            name="KSC", program=self.save, body=self.body, latitude=-0.1, longitude=74.6
        ).clean()

    def test_boundary_coordinates_pass(self):
        Site(name="北极", program=self.save, body=self.body, latitude=90, longitude=180).clean()
        Site(name="南极", program=self.save, body=self.body, latitude=-90, longitude=-180).clean()

    def test_null_coordinates_pass(self):
        Site(name="未知坐标", program=self.save, body=self.body).clean()

    def test_latitude_out_of_range(self):
        with self.assertRaises(ValidationError) as ctx:
            Site(name="坏纬度", program=self.save, body=self.body, latitude=95).clean()
        self.assertIn("latitude", ctx.exception.message_dict)

    def test_longitude_out_of_range(self):
        with self.assertRaises(ValidationError) as ctx:
            Site(name="坏经度", program=self.save, body=self.body, longitude=181).clean()
        self.assertIn("longitude", ctx.exception.message_dict)


class SpacecraftCleanTests(TestCase):
    def setUp(self):
        self.save = Save.objects.create(name="测试存档")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)

    def test_100km_circular_orbit_passes(self):
        # sma 是半长轴（天体中心到轨道），700000 = 600000 半径 + 100000 高度
        Spacecraft(
            name="100 km 圆轨", program=self.save, body=self.body,
            sma=700000, eccentricity=0.0, inclination=0.0,
        ).clean()

    def test_sma_must_exceed_body_radius(self):
        with self.assertRaises(ValidationError) as ctx:
            Spacecraft(name="太低", program=self.save, body=self.body, sma=500000).clean()
        self.assertIn("sma", ctx.exception.message_dict)
        self.assertIn("半长轴", ctx.exception.message_dict["sma"][0])

    def test_sma_without_body_radius_skips_check(self):
        body = Body.objects.create(name="无半径天体")
        Spacecraft(name="未知", program=self.save, body=body, sma=1).clean()

    def test_orbiting_with_hyperbolic_eccentricity_rejected(self):
        with self.assertRaises(ValidationError) as ctx:
            Spacecraft(
                name="坏轨道", program=self.save, body=self.body,
                situation=Situation.ORBITING, eccentricity=1.5,
            ).clean()
        self.assertIn("eccentricity", ctx.exception.message_dict)

    def test_escaping_may_have_hyperbolic_eccentricity(self):
        Spacecraft(
            name="逃逸中", program=self.save, body=self.body,
            situation=Situation.ESCAPING, sma=700000, eccentricity=1.5,
        ).clean()

    def test_inclination_range(self):
        with self.assertRaises(ValidationError) as ctx:
            Spacecraft(
                name="坏倾角", program=self.save, body=self.body, inclination=200
            ).clean()
        self.assertIn("inclination", ctx.exception.message_dict)
        Spacecraft(
            name="极轨", program=self.save, body=self.body, inclination=180
        ).clean()

    def test_craft_type_and_situation_are_independent(self):
        """探测器可以先环绕、后着陆 —— 两者不该混用（规格 §4.9）。"""
        probe = Spacecraft(
            name="探测器", program=self.save, body=self.body,
            craft_type=CraftType.PROBE, situation=Situation.ORBITING,
        )
        probe.clean()
        probe.situation = Situation.LANDED
        probe.clean()
        self.assertEqual(probe.craft_type, CraftType.PROBE)

    def test_craft_type_has_seven_choices(self):
        self.assertEqual(len(CraftType.choices), 7)
        self.assertEqual(CraftType.STATION.label, "空间站")


class SpaceflightDialogTests(TestCase):
    """发射场在列表页维护，航天器在存档主页维护。"""

    def setUp(self):
        self.save = Save.objects.create(name="生涯存档")
        self.body = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000)
        self.sites_url = reverse("ops:save_sites", args=[self.save.pk])
        self.craft_url = reverse("ops:save_home", args=[self.save.pk])

    def prefixed(self, prefix, **data):
        return {f"{prefix}-{key}": value for key, value in data.items()}

    def site_data(self, **overrides):
        data = {"name": "KSC", "body": self.body.pk, "latitude": "-0.1", "longitude": "74.6",
                "max_mass": "", "is_operational": "on", "note": ""}
        data.update(overrides)
        return data

    def craft_data(self, **overrides):
        data = {"name": "100 km 圆轨", "craft_type": "PROBE", "body": self.body.pk,
                "situation": "ORBITING", "is_active": "on", "crew_count": "0",
                "sma": "700000", "eccentricity": "0", "inclination": "0",
                "cached_period_sec": "", "source_flight": "", "note": ""}
        data.update(overrides)
        return data

    def test_forms_do_not_expose_program(self):
        self.assertNotIn("program", SiteForm().fields)
        self.assertNotIn("program", SpacecraftForm().fields)

    def test_legacy_source_must_be_corrected_or_explicitly_cleared(self):
        rocket = Rocket.objects.create(name="火箭", program=self.save)
        site = self.save.sites.create(name="基地", body=self.body)
        flight = self.save.flights.create(name="待发", rocket=rocket, site=site)
        craft = self.save.spacecraft.create(name="旧探测器", body=self.body, source_flight=flight)
        with self.assertRaises(ValidationError) as error:
            craft.clean()
        self.assertIn("source_flight", error.exception.message_dict)
        data = {"entity": "spacecraft", "action": "update", "pk": craft.pk, **self.craft_data()}
        response = self.client.post(self.craft_url, data)
        self.assertContains(response, "请选择有效来源或确认清除旧来源")
        craft.refresh_from_db()
        self.assertEqual(craft.source_flight, flight)
        self.assertRedirects(self.client.post(self.craft_url, {**data, "clear_source": "on"}), self.craft_url)
        craft.refresh_from_db()
        self.assertIsNone(craft.source_flight_id)

    def test_source_flight_must_be_launched_in_this_save(self):
        for program, state in ((self.save, "FAILED"), (self.save, "CANCELLED"),
                               (Save.objects.create(name="其他"), "LAUNCHED")):
            with self.subTest(state=state):
                rocket = program.rockets.create(name=state)
                site = program.sites.create(name=state, body=self.body)
                flight = program.flights.create(name=state, rocket=rocket, site=site, state=state)
                craft = Spacecraft(program=self.save, body=self.body, source_flight=flight)
                with self.assertRaises(ValidationError):
                    craft.clean()
                form = SpacecraftForm(self.craft_data(source_flight=flight.pk), program=self.save)
                self.assertIn("source_flight", form.errors)

    def test_create_site_from_dialog(self):
        response = self.client.post(
            self.sites_url,
            {"action": "create", "prefix": "new", **self.prefixed("new", **self.site_data())},
        )
        self.assertRedirects(response, self.sites_url)
        site = Site.objects.get(name="KSC")
        self.assertEqual(site.program_id, self.save.pk)
        self.assertTrue(site.is_operational)

    def test_site_coordinate_error_reopens_dialog(self):
        """模型 clean() 的经纬度校验要显示在弹窗里，而不是 500。"""
        response = self.client.post(
            self.sites_url,
            {"action": "create", "prefix": "new",
             **self.prefixed("new", **self.site_data(name="坏发射场", latitude="95"))},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "纬度必须在 -90 到 90 之间")
        self.assertContains(response, 'data-open="1"')
        self.assertFalse(Site.objects.exists())

    def test_create_spacecraft_from_dialog(self):
        response = self.client.post(
            self.craft_url,
            {"action": "create", "entity": "spacecraft", **self.craft_data()},
        )
        self.assertRedirects(response, self.craft_url)
        craft = Spacecraft.objects.get(name="100 km 圆轨")
        self.assertEqual(craft.program_id, self.save.pk)
        self.assertEqual(craft.sma, 700000)

    def test_spacecraft_sma_below_radius_reopens_dialog(self):
        """sma 不是高度：低于天体半径必须给中文提示。"""
        response = self.client.post(
            self.craft_url,
            {"action": "create", "entity": "spacecraft",
             **self.craft_data(name="太低", sma="500000")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "半长轴")
        self.assertContains(response, 'data-open="1"')
        self.assertFalse(Spacecraft.objects.exists())

    def test_spacecraft_dialog_mentions_sma_help_text(self):
        self.assertContains(
            self.client.get(self.craft_url, {"action": "create", "entity": "spacecraft"}),
            "半长轴（天体中心到轨道），不是高度",
        )

    def test_update_and_delete_spacecraft(self):
        craft = Spacecraft.objects.create(name="旧航天器", program=self.save, body=self.body)
        response = self.client.post(
            self.craft_url,
            {"action": "update", "pk": craft.pk, "entity": "spacecraft",
             **self.craft_data(name="改过的航天器", craft_type="STATION",
                               situation="LANDED", crew_count="3",
                               sma="", eccentricity="", inclination="")},
        )
        self.assertRedirects(response, self.craft_url)
        craft.refresh_from_db()
        self.assertEqual(craft.name, "改过的航天器")
        self.assertEqual(craft.craft_type, CraftType.STATION)
        self.assertEqual(craft.crew_count, 3)

        response = self.client.post(
            self.craft_url, {"action": "delete", "entity": "spacecraft", "pk": craft.pk, "confirmed": "yes"},
        )
        self.assertRedirects(response, self.craft_url)
        self.assertFalse(Spacecraft.objects.filter(pk=craft.pk).exists())

    def test_update_and_delete_site(self):
        site = Site.objects.create(name="旧发射场", program=self.save, body=self.body)
        response = self.client.post(
            self.sites_url,
            {"action": "update", "pk": site.pk, "prefix": f"e{site.pk}",
             **self.prefixed(
                 f"e{site.pk}",
                 **self.site_data(name="改过的发射场", latitude="10", longitude="20",
                                  max_mass="100", is_operational=""),
             )},
        )
        self.assertRedirects(response, self.sites_url)
        site.refresh_from_db()
        self.assertEqual(site.name, "改过的发射场")
        self.assertFalse(site.is_operational)

        self.client.post(
            self.sites_url, {"action": "delete", "pk": site.pk, "confirmed": "yes"},
        )
        self.assertFalse(Site.objects.filter(pk=site.pk).exists())


