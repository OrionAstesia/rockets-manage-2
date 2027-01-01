"""日志、航天器和跨存档日程的 GET 查询与定位。"""

from collections import Counter
from urllib.parse import urlencode

from django import forms
from django.core.paginator import Paginator
from django.db.models import Case, F, Q, When
from django.db.models.functions import Coalesce

from spaceflight.models import Situation

from .models import FlightLog, FlightState, Save

PAGE_SIZE = 10


def ordered_flights(queryset):
    """计划在前，历史按实际日期（缺失时用计划日期）倒序。"""
    return queryset.annotate(
        pending=Q(state=FlightState.PLANNED),
        event_date=Coalesce("actual_date", "planned_date"),
    ).order_by(
        "-pending", Case(When(pending=True, then="planned_date")).asc(nulls_last=True),
        F("event_date").desc(nulls_last=True), "-pk",
    )


def link_flights(flights):
    """浏览器不会发送 #flight 锚点。按默认排序批量找出目标页，只扫描标识。"""
    if not flights:
        return
    wanted = {f.pk for f in flights}
    logs = ordered_flights(FlightLog.objects.filter(program_id__in={f.program_id for f in flights}))
    offsets = Counter()
    pages = {}
    for save_id, pk in logs.values_list("program_id", "pk").iterator():
        if pk in wanted:
            pages[pk] = offsets[save_id] // PAGE_SIZE + 1
            if len(pages) == len(wanted):
                break
        offsets[save_id] += 1
    for flight in flights:
        page = pages.get(flight.pk, 1)
        flight.page_query = f"?flight-page={page}" if page > 1 else ""


class Filters(forms.Form):
    q = forms.CharField(label="名称", required=False, max_length=60, widget=forms.TextInput(
        attrs={"class": "form-control", "placeholder": "输入名称"},
    ))
    state = forms.ChoiceField(label="状态", required=False)
    start = forms.DateField(label="起始日期", required=False)
    end = forms.DateField(label="截止日期", required=False)

    def __init__(self, params, prefix, *, save=None):
        super().__init__(params, prefix=prefix)
        if prefix == "craft":
            choices = [("active", "在役"), ("retired", "已退役"), *Situation.choices]
            if params.get("craft-source"):
                self.fields["source"] = forms.ModelChoiceField(
                    queryset=save.flights.all(), widget=forms.HiddenInput,
                    error_messages={"invalid_choice": "来源任务不存在，请重置筛选。"},
                )
        elif prefix == "schedule":
            choices = [("dated", "已定日期"), ("undated", "日期待定")]
            self.fields["save"] = forms.ModelChoiceField(
                queryset=Save.objects.all(), label="所属存档", empty_label="全部存档", required=False,
            )
        else:
            choices = FlightState.choices
        self.fields["state"].choices = [("", "全部状态"), *choices]
        for field in self.fields.values():
            if isinstance(field, forms.DateField):
                field.widget = forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"})
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
        self.filtered = any(params.get(self.add_prefix(key)) for key in self.fields)

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            raise forms.ValidationError("起始日期不能晚于截止日期。")
        return data

    def apply(self, rows):
        if not self.is_valid():
            return rows.none()
        data = self.cleaned_data
        if data["q"]:
            rows = rows.filter(name__icontains=data["q"])
        state = data["state"]
        date_field = "event_date"
        if self.prefix == "craft":
            if data.get("source"):
                rows = rows.filter(source_flight=data["source"])
            if state in ("active", "retired"):
                rows = rows.filter(is_active=state == "active")
            elif state:
                rows = rows.filter(situation=state)
            if data["start"] or data["end"]:
                rows = rows.filter(source_flight__program_id=F("program_id")).alias(
                    event_date=Coalesce("source_flight__actual_date", "source_flight__planned_date"),
                )
        elif self.prefix == "schedule":
            date_field = "planned_date"
            if data["save"]:
                rows = rows.filter(program=data["save"])
            if state:
                rows = rows.filter(planned_date__isnull=state == "undated")
        elif state:
            rows = rows.filter(state=state)
        for key, op in (("start", "gte"), ("end", "lte")):
            if data[key]:
                rows = rows.filter(**{f"{date_field}__{op}": data[key]})
        return rows


def list_params(request, *prefixes):
    allowed = {f"{prefix}-{key}" for prefix in prefixes for key in (*Filters.base_fields, "page")}
    if "craft" in prefixes:
        allowed.add("craft-source")
    if "schedule" in prefixes:
        allowed.add("schedule-save")
    return {key: value for key, value in request.GET.items() if key in allowed and value}


def page_for(rows, filters, params, anchor):
    prefix = filters.prefix
    key = prefix + "-page"
    page = Paginator(filters.apply(rows), PAGE_SIZE).get_page(params.get(key))
    others = {k: v for k, v in params.items() if not k.startswith(prefix + "-")}
    page.filters = filters
    page.others = others
    page.anchor = anchor
    page.reset = "?" + urlencode(others) + "#" + anchor
    page.links = []
    for n in page.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1):
        url = "?" + urlencode({**params, key: n}) + "#" + anchor if isinstance(n, int) else None
        page.links.append((n, url))
    return page
