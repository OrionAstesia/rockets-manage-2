"""从仓库运行 python docs/assets/ui-14/preview.py，退出时丢弃演示数据。"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import django
from django.conf import settings
from django.core.management import call_command


def sample():
    from core.models import Body
    from fleet.models import Payload, Rocket
    from ops.models import Save
    from spaceflight.models import Site

    save = Save.objects.create(
        name="星海", start_date="2026-02-21", ksp_last_ut=426180,
        ksp_synced_at=datetime(2026, 12, 22, 3, 30, tzinfo=timezone.utc),
    )
    kerbin = Body.objects.create(name="Kerbin", mu=3.5316e12, radius=600000, has_atmosphere=True)
    mun = Body.objects.create(name="Mun", mu=6.513839e10, radius=200000)
    site = Site.objects.create(name="坎巴拉航天中心", program=save, body=kerbin)
    rocket = Rocket.objects.create(name="曙光 III", program=save, series="曙光", diameter=2.5)
    rocket.stages.create(stage_order=1, engine_count=0)
    payload = Payload.objects.create(name="远征号 · 月球轨道探测器", program=save, payload_type="PROBE", mass=2.3)

    def flight(name, **kwargs):
        return save.flights.create(name=name, rocket=rocket, site=site, **kwargs)

    flight("逐月一号 · 极轨测绘", planned_date="2027-01-03", payload=payload)
    new = flight("晨星实验舱对接", state="LAUNCHED", actual_date="2026-12-21", result_code=0)
    flight("试验箭静态点火", state="FAILED", actual_date="2026-03-07", result_code=1)
    old = flight("晨星实验舱对接", state="LAUNCHED", planned_date="2026-02-23", actual_date="2026-02-24", result_code=0)
    flight("测试发射", state="CANCELLED")

    save.spacecraft.create(
        name="天穹空间站", craft_type="STATION", body=kerbin, source_flight=new,
        sma=720000, eccentricity=0.015, inclination=28.5, ksp_pid=f"{1:032x}",
    )
    save.spacecraft.create(name="晨星实验舱", craft_type="CREWED", body=kerbin, source_flight=new, sma=720000)
    save.spacecraft.create(name="远空中继", craft_type="RELAY_SAT", body=kerbin, sma=1200000)
    save.spacecraft.create(name="银河中继", craft_type="RELAY_SAT", body=kerbin, source_flight=old, sma=1300000)
    save.spacecraft.create(name="曙光试验机", craft_type="LANDER", body=kerbin, is_active=False, situation="LANDED")
    save.spacecraft.create(name="远征一号", craft_type="PROBE", body=mun, is_active=False, situation="DESTROYED")
    other = Save.objects.create(name="星际科学实验室")
    other.spacecraft.create(name="外部任务", craft_type="ROVER", body=kerbin)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    settings.DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": "file:ui14?mode=memory&cache=shared",
    }}
    django.setup()
    call_command("migrate", verbosity=0)
    sample()
    call_command("runserver", "127.0.0.1:18764", use_reloader=False)
