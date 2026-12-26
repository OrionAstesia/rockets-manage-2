"""发射场与在轨航天器表单（改造文档 10 第 4.5 节）。

两者的 `body`（所在天体）是跨存档的参考数据，不限制；`Spacecraft.source_flight`
限制在本存档的发射日志内。
"""

from django import forms

from core.forms import BaseModelForm, ProgramScopedFormMixin
from ops.models import FlightState

from .models import Site, Spacecraft


class SiteForm(ProgramScopedFormMixin, BaseModelForm):
    class Meta:
        model = Site
        fields = [
            "name", "body", "latitude", "longitude",
            "max_mass", "is_operational", "note",
        ]


class SpacecraftForm(ProgramScopedFormMixin, BaseModelForm):
    class Meta:
        model = Spacecraft
        fields = [
            "name", "craft_type", "body", "situation", "is_active", "crew_count",
            "sma", "eccentricity", "inclination", "cached_period_sec",
            "source_flight", "note",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        program = self.program
        if program is not None:
            self.fields["source_flight"].queryset = program.flights.filter(state=FlightState.LAUNCHED)
        # 不合规的历史来源不在下拉列表中，不能因编辑其他字段而默默清空。
        if self.instance.pk and (error := self.instance.source_error()):
            self.fields["clear_source"] = forms.BooleanField(
                required=False, label="确认清除旧来源",
                help_text=f"{error}请选择新来源，或勾选此项解除旧关联。",
                widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
            )

    def clean(self):
        data = super().clean()
        if "clear_source" in self.fields and not data.get("source_flight") and not data.get("clear_source"):
            self.add_error("source_flight", "请选择有效来源或确认清除旧来源。")
        return data
