"""火箭、载荷与级的表单（改造文档 10 第 4.5 / 5.5 节）。

火箭与载荷有必填的 `program`（所属存档），由视图从 URL/实例注入，表单里不出现；
级挂在火箭上，`rocket` 同样从 URL 注入。
"""

import math

from django import forms

from core.forms import BaseModelForm, ProgramScopedFormMixin
from core.models import Body

from .models import Payload, Rocket, RocketStage


class RocketForm(ProgramScopedFormMixin, BaseModelForm):
    class Meta:
        model = Rocket
        fields = [
            "name", "series", "manufacturer", "diameter",
            "first_flight_date", "crew_capacity", "cost", "is_reusable", "note",
        ]


class PayloadForm(ProgramScopedFormMixin, BaseModelForm):
    class Meta:
        model = Payload
        fields = [
            "name", "payload_type", "mass", "diameter",
            "crew_capacity", "has_docking_port", "cost", "note",
        ]

    def clean_mass(self):
        mass = self.cleaned_data["mass"]
        if mass < 0:
            raise forms.ValidationError("载荷质量不能为负。")
        return mass


class PerformanceForm(forms.Form):
    payload = forms.ModelChoiceField(
        label="有效载荷", queryset=Payload.objects.none(), required=False, empty_label="无载荷",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    payload_mass = forms.FloatField(
        label="手动测试质量 (t)", required=False, min_value=0,
        help_text="与已有载荷二选一。",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    body = forms.ModelChoiceField(
        label="起飞天体", queryset=Body.objects.all(), required=False, empty_label="请选择天体",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, params, *, rocket):
        data = params.copy()
        if "body" not in data:
            data["body"] = Body.objects.filter(name="Kerbin").values_list("pk", flat=True).first() or ""
        super().__init__(data)
        self.fields["payload"].queryset = rocket.program.payloads.all()

    def clean(self):
        data = super().clean()
        payload = data.get("payload")
        if payload and data.get("payload_mass") is not None:
            self.add_error("payload_mass", "已有载荷和手动质量只能选一种。")
        if payload and (payload.mass < 0 or not math.isfinite(payload.mass)):
            self.add_error("payload", "请先修正该载荷的质量。")
        return data


class CopyRocketForm(BaseModelForm):
    class Meta:
        model = Rocket
        fields = ["name"]
        labels = {"name": "新火箭名称"}
        help_texts = {"name": "复制型号参数和各级配置，共用部件库。首飞日期留空，不复制发射日志。"}


class StageForm(BaseModelForm):
    """级表单：`rocket` 从 URL `?rocket=<pk>` 注入，序号自动建议下一个。"""

    class Meta:
        model = RocketStage
        fields = [
            "stage_order", "engine", "engine_count", "fuel_tank", "tank_count",
            "structure_mass", "separation_type", "note",
        ]
        help_texts = {
            "stage_order": "1 = 最先点火、最下面那一级（起飞级），向上递增。"
                           "页面自上而下显示时最上级在顶部。",
        }

    def __init__(self, *args, rocket=None, insert=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.insert = insert
        self.fields["stage_order"].widget.attrs["min"] = 1
        self.fields.pop("rocket", None)               # 不显示、也不接受用户提交
        if rocket is not None:
            self.instance.rocket = rocket
        # getattr 是安全的：实例上没设 rocket 时访问它抛 RelatedObjectDoesNotExist（继承 AttributeError）
        self.rocket = rocket or getattr(self.instance, "rocket", None)
        if insert:
            self.last_position = rocket.stages.count() + 1
            field = self.fields["stage_order"]
            field.label = "插入后的位置（从底部数）"
            field.widget.attrs["max"] = self.last_position
            field.help_text = f"填写 1 至 {self.last_position}。从起飞级向上连续编号，原位置及以上各级上移。"
            self.initial["stage_order"] = self.last_position
        elif rocket is not None and not self.is_bound and not self.instance.pk:
            last = rocket.stages.order_by("-stage_order").first()
            self.initial["stage_order"] = (last.stage_order + 1) if last else 1

    def clean(self):
        cleaned = super().clean()
        order = cleaned.get("stage_order")
        if self.insert:
            if order is not None and order > self.last_position:
                self.add_error("stage_order", f"插入位置不能超过 {self.last_position}。")
        elif order is not None and self.rocket is not None:
            # DB 有 UniqueConstraint(["rocket", "stage_order"])，但 rocket 不在表单字段里，
            # ModelForm 的 validate_constraints 会跳过这条约束 —— 不自己查就是 IntegrityError(500)
            same = RocketStage.objects.filter(rocket=self.rocket, stage_order=order)
            if self.instance.pk:
                same = same.exclude(pk=self.instance.pk)
            if same.exists():
                self.add_error("stage_order", f"这枚火箭已经有第 {order} 级了，请换一个级序号。")
        return cleaned
