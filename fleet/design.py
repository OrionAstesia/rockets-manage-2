"""火箭设计的批量写操作。所有级按自下而上的顺序处理。"""

from copy import copy
from itertools import count

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import RocketStage


def _copy_stage(stage, rocket):
    duplicate = copy(stage)
    duplicate.pk = None
    duplicate.rocket = rocket
    return duplicate


def _check_orders(stages):
    if any(stage.stage_order < 1 for stage in stages):
        raise ValidationError("存在旧的第 0 级。请先核对级序，编辑该级或确认重新编号。")


@transaction.atomic
def copy_rocket(rocket, name):
    stages = list(rocket.stages.select_for_update())
    _check_orders(stages)
    duplicate = copy(rocket)
    duplicate.pk = None
    duplicate.name = name
    duplicate.first_flight_date = None
    duplicate.save(force_insert=True)
    RocketStage.objects.bulk_create([_copy_stage(stage, duplicate) for stage in stages])
    return duplicate


def _renumber(stages):
    # SQLite 每行都会检查唯一性。先给受影响的旧级分配未使用的正数，再写入最终级序。
    used = {stage.stage_order for stage in stages}
    temporary = (n for n in count(len(stages) + 1) if n not in used)
    changed = []
    for position, stage in enumerate(stages, 1):
        if stage.pk and stage.stage_order != position:
            stage.stage_order = next(temporary)
            changed.append(stage)
    RocketStage.objects.bulk_update(changed, ["stage_order"])
    for position, stage in enumerate(stages, 1):
        stage.stage_order = position
    RocketStage.objects.bulk_update(changed, ["stage_order"])
    RocketStage.objects.bulk_create([stage for stage in stages if not stage.pk])


@transaction.atomic
def arrange_stages(rocket, action, *, pk=None, new_stage=None):
    stages = list(rocket.stages.select_for_update().order_by("stage_order"))
    if action == "insert":
        if not 1 <= new_stage.stage_order <= len(stages) + 1:
            raise ValidationError("插入位置已变化，请刷新后重试。")
        new_stage.rocket = rocket
        stages.insert(new_stage.stage_order - 1, new_stage)
    elif action != "renumber":
        index = next((i for i, s in enumerate(stages) if str(s.pk) == pk), None)
        if index is None:
            raise ValidationError("这枚火箭中没有该级，请刷新后重试。")
        stage = stages[index]
        if action == "delete":
            stages.pop(index).delete()
        elif action == "copy_stage":
            stages.insert(index + 1, _copy_stage(stage, rocket))
        elif action in ("up", "down"):
            other = index + (1 if action == "up" else -1)
            if not 0 <= other < len(stages):
                raise ValidationError("该级已在边界，无法继续移动。")
            stages[index], stages[other] = stages[other], stage
        else:
            raise ValidationError("未知的级操作。")
    if action != "renumber":
        _check_orders(stages)
    _renumber(stages)
