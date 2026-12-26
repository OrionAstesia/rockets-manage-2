"""发射日志表单（改造文档 10 第 4.5 节）。

`rocket` / `payload` / `site` 三个外键的下拉**限制在本存档内**，避免把别的存档的
火箭或发射场挂到这条任务上。
"""

from django import forms

from core.forms import BaseModelForm, ProgramScopedFormMixin

from .models import FlightLog


class FlightLogForm(ProgramScopedFormMixin, BaseModelForm):
    class Meta:
        model = FlightLog
        fields = [
            "name", "state", "planned_date", "actual_date",
            "rocket", "payload", "site",
            "crew_count", "result_code", "rest_dv", "cost", "detail",
        ]
        help_texts = {
            "result_code": "未执行或历史结果不详时留空。0 表示成功，-1 表示载荷或设计失败，"
                           "正整数必须是所选火箭实际存在的失效级序。"
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        program = self.program
        if program is not None:
            self.fields["rocket"].queryset = program.rockets.all()
            self.fields["payload"].queryset = program.payloads.all()
            self.fields["site"].queryset = program.sites.all()


class PlanForm(FlightLogForm):
    class Meta(FlightLogForm.Meta):
        fields = ["name", "planned_date", "rocket", "payload", "site", "crew_count", "cost", "detail"]


class RescheduleForm(forms.Form):
    planned_date = forms.DateField(
        label="计划发射日期", required=False, help_text="留空表示日期未定。",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}),
    )


class LaunchForm(forms.Form):
    actual_date = forms.DateField(
        label="实际发射日期", widget=forms.DateInput(attrs={"type": "date", "class": "form-control"})
    )
    result_code = forms.TypedChoiceField(
        label="发射结果", coerce=int, widget=forms.Select(attrs={"class": "form-select"})
    )
    rest_dv = forms.IntegerField(
        label="剩余 Δv (m/s)", required=False, widget=forms.NumberInput(attrs={"class": "form-control"})
    )
    detail = forms.CharField(
        label="任务详情", required=False, widget=forms.Textarea(attrs={"rows": 3, "class": "form-control"})
    )

    def __init__(self, *args, flight, **kwargs):
        super().__init__(*args, initial={"detail": flight.detail}, **kwargs)
        self.fields["result_code"].choices = [
            ("", "请选择结果"), (0, "成功"), (-1, "任务失败（载荷或设计问题）"),
            *((n, f"第 {n} 级失效") for n in flight.failure_stage_orders()),
        ]
