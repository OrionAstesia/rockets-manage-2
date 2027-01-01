"""存档主页管理发射日志与航天器，另设火箭、载荷、发射场列表及跨存档日程。"""

import hashlib
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.db.models import Count, F
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.views.generic import ListView, TemplateView

from core.views import SaveScopedCrudView
from core.workspace import remember_save
from fleet.forms import PayloadForm, RocketForm
from fleet.models import Payload, Rocket
from services.ksp import SaveFileError, read_snapshot
from services.orbital import period_text
from spaceflight.forms import SiteForm, SpacecraftForm
from spaceflight.models import Site

from .forms import FlightLogForm, LaunchForm, PlanForm, RescheduleForm
from .ksp_sync import SyncError, confirm_sync, plan_sync, preview_token
from .listing import Filters, link_flights, list_params, ordered_flights, page_for
from .models import FlightLog, FlightState, Save
from .snapshots import launch_snapshot


def result_text(flight):
    """结果编码 → 人话（语义见模型 `result_code` 的 help_text）。"""
    if flight.result_code is None:
        return "—"
    if flight.result_code == 0:
        return "成功"
    if flight.result_code == -1:
        return "失败"
    return f"第 {flight.result_code} 级失效"


def _ksp_upload(request):
    files = request.FILES.getlist("snapshot")
    if len(request.FILES) != 1 or len(files) != 1:
        raise SaveFileError("请选择一个 .sfs 存档文件。")
    snapshot = read_snapshot(files[0])
    digest = hashlib.sha256()
    for chunk in files[0].chunks():
        digest.update(chunk)
    return snapshot, digest.hexdigest(), request.POST.get("stock_refs") == "on"


@never_cache
@require_POST
def ksp_preview(request, pk):
    save = get_object_or_404(Save, pk=pk)
    try:
        snapshot, digest, stock_refs = _ksp_upload(request)
    except SaveFileError as exc:
        return HttpResponseBadRequest(str(exc), content_type="text/plain")
    preview = plan_sync(snapshot, save, stock_refs)
    preview["token"] = preview_token(preview, digest)
    return render(request, "ops/_ksp_preview.html", preview)


@never_cache
@require_POST
def ksp_confirm(request, pk):
    try:
        snapshot, digest, stock_refs = _ksp_upload(request)
        counts = confirm_sync(
            snapshot, pk, stock_refs, digest, request.POST.get("token", ""),
            request.POST.getlist("selected"), request.POST.get("acknowledged") == "on",
        )
    except (SaveFileError, SyncError) as exc:
        return HttpResponseBadRequest(str(exc), content_type="text/plain")
    except ValidationError as exc:
        return HttpResponseBadRequest(
            "校验失败，整批未写入。" + " ".join(exc.messages), content_type="text/plain",
        )
    except DatabaseError:
        return HttpResponseBadRequest("数据库忙或发生冲突，整批未写入，请重新预览。", content_type="text/plain")
    messages.success(
        request, f"同步完成，新增 {counts['add']}，更新 {counts['update']}，"
        f"绑定 {counts['bind']}，跳过 {counts['skipped']}（含忽略项）。",
    )
    return JsonResponse({"url": reverse("ops:save_home", args=[pk]) + "#spacecraft"})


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


class ScheduleView(ListView):
    """发射日程：全存档的待发任务，按计划日期升序（`planned_date` 为空的排最后）。"""

    model = FlightLog
    template_name = "ops/schedule.html"
    context_object_name = "flights"

    def get_context_data(self, **kwargs):
        params = list_params(self.request, "schedule")
        page = page_for(self.object_list, Filters(params, "schedule"), params, "agenda")
        flights = list(page.object_list)
        link_flights(flights)
        return super().get_context_data(**kwargs, object_list=flights, agenda=page)

    def get_queryset(self):
        return (
            FlightLog.objects.filter(state=FlightState.PLANNED)
            .select_related("rocket", "payload", "site", "program")
            .order_by(F("planned_date").asc(nulls_last=True), "pk")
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
        remember_save(request, self.save)
        self.params = list_params(request, "flight", "craft")
        self.query = urlencode(self.params)
        return super().dispatch(request, *args, **kwargs)

    def back(self):
        url = reverse("ops:save_home", args=[self.save.pk])
        return redirect(url + ("?" + self.query if self.query else ""))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        logs = ordered_flights(self.save.flights.select_related("rocket", "payload", "site"))
        next_launch = logs.filter(pending=True, planned_date__isnull=False).first()
        log_page = page_for(logs, Filters(self.params, "flight"), self.params, "flights")
        flights = list(log_page.object_list)
        counts = dict(self.save.spacecraft.filter(source_flight__in=flights)
                      .values_list("source_flight_id").annotate(total=Count("pk")))
        by_id = {f.pk: f for f in flights}
        craft_rows = self.save.spacecraft.select_related("body", "source_flight").order_by("-is_active", "name")
        craft_filters = Filters(self.params, "craft", save=self.save)
        craft_page = page_for(craft_rows, craft_filters, self.params, "spacecraft")
        spacecraft = list(craft_page.object_list)
        for flight in flights:
            flight.result = result_text(flight)
            flight.craft_count = counts.get(flight.pk, 0)
            visible = sum(c.source_flight_id == flight.pk for c in spacecraft)
            if visible < flight.craft_count and craft_filters.cleaned_data.get("source") != flight:
                flight.related_query = urlencode({**craft_page.others, "craft-source": flight.pk})
        off_page = []
        for craft in spacecraft:
            craft.period = period_text(craft)
            source = craft.source_flight
            if source and source.program_id == self.save.pk:
                craft.origin = source
                craft.on_page = source.pk in by_id
                if not craft.on_page:
                    off_page.append(source)
        link_flights(off_page)
        ctx.update(
            save=self.save, flights=flights, spacecraft=spacecraft, next_launch=next_launch,
            log_page=log_page, craft_page=craft_page,
            query_suffix="&" + self.query if self.query else "",
            current_query="?" + self.query if self.query else "",
            ready=self.save.rockets.exists() and self.save.sites.exists(),
        )
        return ctx

    def get(self, request, *args, **kwargs):
        if "action" in request.GET:
            return self.handle(request.GET, None)
        return super().get(request, *args, **kwargs)

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        return self.handle(request.POST, request.POST)

    @staticmethod
    def get_target(collection, params):
        pk = params.get("pk", "")
        if not pk.isdecimal() or len(pk) > 18:
            raise Http404
        return get_object_or_404(collection, pk=pk)

    def handle_record(self, action, params, data):
        """主页每次只加载一个弹窗，按记录类型从当前存档取对象。"""
        entity = params.get("entity")
        if entity == "flight":
            collection, form_class, label = self.save.flights, FlightLogForm, "发射日志"
        elif entity == "spacecraft":
            collection, form_class, label = self.save.spacecraft, SpacecraftForm, "航天器"
        else:
            raise Http404

        target = None if action == "create" else self.get_target(collection, params)
        verb = {"create": "新增", "update": "编辑", "delete": "删除"}[action]
        title = verb + label
        if target:
            title += f" · {target.name}"

        form = None
        confirm_text = ""
        if action == "delete":
            if data is not None:
                if data.get("confirmed") == "yes":
                    target.delete()
                    messages.success(self.request, f"已删除{label}「{target.name}」。")
                else:
                    messages.error(self.request, "删除未确认。")
                return self.back()
            confirm_text = f"确定删除{label}「{target.name}」？此操作不可恢复。"
            if entity == "flight":
                confirm_text += "已关联的航天器将保留，来源发射会被清空。"
        else:
            form = form_class(data, instance=target, program=self.save)
            if data is not None and form.is_valid():
                saved = form.save()
                messages.success(self.request, f"已保存{label}「{saved.name}」。")
                return self.back()

        return self.render_to_response(self.get_context_data(
            dialog_action=action, dialog_title=title, entity=entity, target=target,
            form=form, confirm_text=confirm_text, danger=action == "delete",
        ))

    def handle(self, params, data):
        action = params.get("action")
        if action in ("create", "update", "delete"):
            return self.handle_record(action, params, data)
        flight = None
        if action == "plan":
            title = "新增发射计划"
            form = PlanForm(data, program=self.save)
        else:
            if action not in self.actions:
                raise Http404
            state, label = self.actions[action]
            flight = self.get_target(self.save.flights, params)
            if flight.state != state:
                messages.error(self.request, "任务状态已变化，请重新选择操作。")
                return self.back()
            # 快捷操作只更新部分字段，不应覆盖旧存档中尚未核实的执行信息。
            try:
                flight.clean()
            except ValidationError as exc:
                messages.error(self.request, f"请先编辑日志「{flight.name}」核对数据。{' '.join(exc.messages)}")
                return self.back()
            title = f"{label} · {flight.name}"
            form = self.action_form(action, flight, data)

        if data is not None and (form is None or form.is_valid()):
            if action in ("launch", "cancel", "restore", "reschedule"):
                if action == "launch":
                    changes = form.cleaned_data.copy()
                    changes["state"] = FlightState.FAILED if changes["result_code"] else FlightState.LAUNCHED
                    changes["snapshot"] = flight.snapshot or launch_snapshot(flight)
                elif action == "reschedule":
                    changes = form.cleaned_data
                else:
                    changes = {"state": FlightState.CANCELLED if action == "cancel" else FlightState.PLANNED}
                if not self.save.flights.filter(pk=flight.pk, state=state).update(**changes):
                    messages.error(self.request, "任务状态已变化，请刷新后重试。")
                    return self.back()
            else:
                form.save()
            messages.success(self.request, f"{title}已保存。")
            return self.back()
        return self.render_to_response(self.get_context_data(
            dialog_action=action, dialog_title=title, target=flight, form=form,
            confirm_text=(
                "确认变更为已取消？计划会移出发射日程，仍可在存档主页恢复。"
                if action == "cancel" else "确认变更为计划中？任务将重新列入发射日程。"
            ),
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
