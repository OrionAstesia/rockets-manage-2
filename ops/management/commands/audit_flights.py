"""只读检查旧存档中的级序、发射日志和航天器来源。"""

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand

from fleet.models import RocketStage
from ops.models import FlightLog, FlightState
from spaceflight.models import Spacecraft


class Command(BaseCommand):
    help = "列出需要人工核对的火箭级、发射日志和航天器来源，不修改数据。"

    def handle(self, *args, **options):
        count = 0
        stages = RocketStage.objects.filter(stage_order__lt=1).select_related("rocket")
        for stage in stages.order_by("pk").iterator():
            self.stdout.write(
                f"存档 #{stage.rocket.program_id} 火箭 #{stage.rocket_id}「{stage.rocket}」"
                f" 级记录 #{stage.pk}：级序为 {stage.stage_order}，请核对实际级序。"
            )
            count += 1

        flights = FlightLog.objects.select_related("rocket", "payload", "site").order_by("pk")
        for flight in flights.iterator():
            issues = []
            try:
                flight.full_clean()
            except ValidationError as exc:
                issues.extend(exc.messages)
            if flight.state in (FlightState.LAUNCHED, FlightState.FAILED) and flight.result_code is None:
                issues.append("已执行但未记录结果，请核对历史记录。")
            if issues:
                self.stdout.write(
                    f"存档 #{flight.program_id} 发射日志 #{flight.pk}「{flight}」"
                    f"（状态 {flight.state}，实际日期 {flight.actual_date}，结果 {flight.result_code}）："
                    + " ".join(issues)
                )
                count += 1

        spacecraft = Spacecraft.objects.select_related("source_flight").order_by("pk")
        for craft in spacecraft.iterator():
            if error := craft.source_error():
                self.stdout.write(
                    f"存档 #{craft.program_id} 航天器 #{craft.pk}「{craft}」"
                    f" 来源发射 #{craft.source_flight_id}：{error}"
                )
                count += 1

        self.stdout.write(f"核查完成，{count} 条记录待人工确认。未修改数据。")
