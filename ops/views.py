"""存档各集合的列表页（列表 + 弹窗增删改）与发射日程（文档 11 / 12）。

每个集合**独立成页**：一页只显示一张表，二级导航在 `templates/ops/save_base.html` 里。
增删改没有独立路由，全部 POST 回列表页自己的 URL，靠 `action` 字段分流（文档 12 第 4 节）。
"""

from datetime import date

from django.contrib import messages
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, TemplateView

from core.views import SaveScopedCrudView
from fleet.forms import PayloadForm, RocketForm
from fleet.models import Payload, Rocket
from services.orbital import orbital_period
from spaceflight.forms import SiteForm, SpacecraftForm
from spaceflight.models import Site, Spacecraft

from .forms import FlightLogForm, LaunchForm, PlanForm, RescheduleForm
from .models import FlightLog, FlightState, Save


def result_text(flight):
    """结果编码 → 人话（语义见模型 `result_code` 的 help_text）。"""
    if flight.result_code is None:
        return "—"
    if flight.result_code == 0:
        return "成功"
    if flight.result_code == -1:
        return "失败"
    return f"第 {flight.result_code} 级失效"


def period_text(spacecraft):
    """轨道周期**实时算**、不落库（文档 10 第 4.2 节）；算不出来时显示「—」。"""
    seconds, days = orbital_period(
        spacecraft.sma,
        spacecraft.eccentricity,
        spacecraft.body.mu if spacecraft.body_id else None,
    )
    if seconds is None:
        return "—"
    return f"{seconds:,.1f} s · {days:.4f} Kerbin 天"


class SaveRocketsView(SaveScopedCrudView):
    model = Rocket
    form_class = RocketForm
    template_name = "ops/save_rockets.html"
    context_object_name = "rockets"
    select_related = ()

    def get_queryset(self):
        # 「级数」列：一次 annotate，避免每行再来一次 count 查询
        return super().get_queryset().annotate(stage_total=Count("stages"))


class SavePayloadsView(SaveScopedCrudView):
    model = Payload
    form_class = PayloadForm
    template_name = "ops/save_payloads.html"
    context_object_name = "payloads"


class SaveSitesView(SaveScopedCrudView):
    model = Site
    form_class = SiteForm
    template_name = "ops/save_sites.html"
    context_object_name = "sites"
    select_related = ("body",)


class SaveSpacecraftView(SaveScopedCrudView):
    model = Spacecraft
    form_class = SpacecraftForm
    template_name = "ops/save_spacecraft.html"
    context_object_name = "spacecraft"
    select_related = ("body",)

    def get_rows(self):
        rows = super().get_rows()
        for row in rows:
            row["period"] = period_text(row["obj"])     # 周期实时算，挂到行上给模板用
        return rows


class SaveFlightsView(SaveScopedCrudView):
    model = FlightLog
    form_class = FlightLogForm
    template_name = "ops/save_flights.html"
    context_object_name = "flights"
    select_related = ("rocket", "site")

    def get_rows(self):
        rows = super().get_rows()
        for row in rows:
            row["result"] = result_text(row["obj"])
        return rows


class ScheduleView(ListView):
    """发射日程：全存档的待发任务，按计划日期升序（`planned_date` 为空的排最后）。"""

    model = FlightLog
    template_name = "ops/schedule.html"
    context_object_name = "flights"

    def get_queryset(self):
        return (
            FlightLog.objects.filter(state=FlightState.PLANNED)
            .select_related("rocket", "payload", "site", "program")
            .order_by(F("planned_date").asc(nulls_last=True))
        )

class SaveHomeView(TemplateView):
    template_name = "ops/save_home.html"
    actions = {
        "reschedule": (FlightState.PLANNED, "调整日期"),
        "launch": (FlightState.PLANNED, "执行发射"),
        "cancel": (FlightState.PLANNED, "取消计划"),
        "restore": (FlightState.CANCELLED, "恢复计划"),
        "retry": (FlightState.FAILED, "重新计划"),
        "register": (FlightState.LAUNCHED, "登记航天器"),
    }

    def dispatch(self, request, *args, **kwargs):
        if "pk" in kwargs:
            pk = kwargs["pk"]
            self.save = Save.objects.filter(pk=pk).first() if pk <= 2**63 - 1 else None
            if self.save is None:
                self.save = get_object_or_404(Save, name=str(pk))
        else:
            self.save = get_object_or_404(Save, name=kwargs["name"])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        flights = self.save.flights.select_related("rocket", "payload", "site").annotate(
            pending=Q(state=FlightState.PLANNED)
        ).order_by("-pending", F("planned_date").asc(nulls_last=True), "-pk")
        planned, history = [], []
        for flight in flights:
            flight.result = result_text(flight)
            (planned if flight.pending else history).append(flight)
        history.sort(key=lambda f: f.actual_date or f.planned_date or date.min, reverse=True)
        ctx.update(
            save=self.save, flights=planned + history,
            spacecraft=self.save.spacecraft.select_related("body", "source_flight").order_by("-is_active", "name"),
            ready=self.save.rockets.exists() and self.save.sites.exists(),
        )
        return ctx

    def get(self, request, *args, **kwargs):
        if "action" in request.GET:
            return self.handle(request.GET, None)
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.handle(request.POST, request.POST)

    def handle(self, params, data):
        action = params.get("action")
        flight = None
        if action == "plan":
            title = "新增发射计划"
            form = PlanForm(data, program=self.save)
        else:
            pk = params.get("pk", "")
            if action not in self.actions or not pk.isdecimal() or len(pk) > 18:
                raise Http404
            state, label = self.actions[action]
            flight = get_object_or_404(self.save.flights, pk=pk)
            if flight.state != state:
                messages.error(self.request, "任务状态已变化，请重新选择操作。")
                return redirect("ops:save_home", self.save.pk)
            title = f"{label} · {flight.name}"
            form = self.action_form(action, flight, data)

        if data is not None and (form is None or form.is_valid()):
            if action in ("launch", "cancel", "restore", "reschedule"):
                if action == "launch":
                    changes = form.cleaned_data.copy()
                    changes["state"] = FlightState.FAILED if changes["result_code"] else FlightState.LAUNCHED
                elif action == "reschedule":
                    changes = form.cleaned_data
                else:
                    changes = {"state": FlightState.CANCELLED if action == "cancel" else FlightState.PLANNED}
                if not self.save.flights.filter(pk=flight.pk, state=state).update(**changes):
                    messages.error(self.request, "任务状态已变化，请刷新后重试。")
                    return redirect("ops:save_home", self.save.pk)
            else:
                form.save()
            messages.success(self.request, f"{title}已保存。")
            return redirect("ops:save_home", self.save.pk)
        return self.render_to_response(self.get_context_data(
            dialog_action=action, dialog_title=title, target=flight, form=form,
        ))

    def action_form(self, action, flight, data):
        if action == "reschedule":
            return RescheduleForm(data, initial={"planned_date": flight.planned_date})
        if action == "launch":
            return LaunchForm(data, flight=flight)
        if action == "retry":
            initial = {key: getattr(flight, key) for key in ("name", "rocket", "payload", "site", "crew_count", "cost")}
            return PlanForm(data, program=self.save, initial=initial)
        if action == "register":
            form = SpacecraftForm(data, program=self.save, initial={
                "source_flight": flight.pk, "crew_count": flight.crew_count,
                "name": flight.payload.name if flight.payload_id else flight.name,
                "body": flight.site.body_id,
            })
            form.fields["source_flight"].disabled = True
            return form
        return None
