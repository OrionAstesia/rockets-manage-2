"""火箭详情页的性能模拟、发射计划与级结构编辑。"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import redirect
from django.views.generic import DetailView

from core.views import DialogCrudMixin
from core.workspace import remember_save
from ops.forms import PlanForm
from services.orbital import liftoff_performance, vehicle_delta_v

from .design import arrange_stages, copy_rocket
from .forms import CopyRocketForm, PerformanceForm, StageForm
from .models import Rocket


class RocketDetailView(DialogCrudMixin, DetailView):
    model = Rocket
    template_name = "fleet/rocket_detail.html"
    queryset = Rocket.objects.select_related("program")

    def get_scoped_object(self, pk):
        if not (pk and pk.isdecimal() and len(pk) <= 18):
            return None
        return self.object.stages.filter(pk=pk).first()

    def build_form(self, data, instance, prefix=None):
        return StageForm(data, instance=instance, rocket=self.object, prefix=prefix)

    def get_rows(self):
        return []  # 编辑表单挂在逐级计算结果上

    def _plan_form(self, simulation, data=None):
        if not simulation.is_valid() or simulation.cleaned_data["payload_mass"] is not None:
            return None
        rocket = self.object
        payload = simulation.cleaned_data["payload"]
        body = simulation.cleaned_data["body"]
        initial = {"rocket": rocket.pk, "payload": payload.pk if payload else None}
        if body:
            site = rocket.program.sites.filter(body=body, is_operational=True).first()
            if site:
                initial["site"] = site.pk
        form = PlanForm(data, program=rocket.program, initial=initial, prefix="plan")
        for key in ("rocket", "payload"):
            form.fields[key].disabled = True
        return form

    def _invalid(self, dialog, form):
        return self.render_to_response(self.get_context_data(**{
            f"{dialog}_form": form, f"open_{dialog}": True,
        }))

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        data = request.POST
        action = data.get("action")
        back = request.get_full_path()
        if action == "plan":
            simulation = PerformanceForm(request.GET, rocket=self.object)
            form = self._plan_form(simulation, data)
            if form is None:
                messages.error(request, "请先选择本存档的载荷或明确选择空载。")
                return redirect(back)
            if not form.is_valid():
                return self._invalid("plan", form)
            flight = form.save()
            messages.success(request, f"已创建发射计划「{flight.name}」。")
            return redirect("ops:save_home", self.object.program_id)

        try:
            if action == "copy_rocket":
                form = CopyRocketForm(data, prefix="copy")
                if not form.is_valid():
                    return self._invalid("copy", form)
                duplicate = copy_rocket(self.object, form.cleaned_data["name"])
                messages.success(request, f"已复制为「{duplicate.name}」。")
                return redirect("fleet:rocket_detail", duplicate.pk)
            if action == "insert":
                form = StageForm(data, rocket=self.object, prefix="insert", insert=True)
                if not form.is_valid():
                    return self._invalid("insert", form)
                arrange_stages(self.object, action, new_stage=form.save(commit=False))
            elif action in ("up", "down", "copy_stage", "delete", "renumber"):
                if action in ("delete", "renumber") and data.get("confirmed") != "yes":
                    raise ValidationError("操作未确认。")
                arrange_stages(self.object, action, pk=data.get("pk"))
            else:
                response = super().post(request, *args, **kwargs)
                if response.status_code == 302:
                    return redirect(back)
                return response
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        except IntegrityError:
            messages.error(request, "名称或级序冲突，请刷新后重试。")
        else:
            messages.success(request, "级结构已更新。")
        return redirect(back)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        rocket = self.object
        ctx["save"] = rocket.program
        remember_save(self.request, rocket.program)
        stages = list(rocket.stages.select_related("engine", "fuel_tank").order_by("stage_order"))
        simulation = PerformanceForm(self.request.GET, rocket=rocket)
        ctx["simulation"] = simulation
        if "copy_form" not in ctx:
            ctx["copy_form"] = CopyRocketForm(prefix="copy", initial={"name": rocket.name[:55] + " 副本"})
        if "insert_form" not in ctx:
            ctx["insert_form"] = StageForm(rocket=rocket, prefix="insert", insert=True)
        if "plan_form" not in ctx:
            ctx["plan_form"] = self._plan_form(simulation)
        ctx["has_site"] = rocket.program.sites.exists()
        if simulation.is_valid():
            params = simulation.cleaned_data
            payload = params["payload"]
            manual = params["payload_mass"]
            mass = payload.mass if payload else (manual or 0.0)
            rows = vehicle_delta_v(rocket, mass, stages=stages)
            first = stages[0] if stages else None
            launch_mass = rows[0]["m0"] if rows else None
            performance = liftoff_performance(first, launch_mass, params["body"])
            if first and first.stage_order != 1:
                for row in rows:
                    row["cumulative"] = None
            incomplete = [str(row["stage_order"]) for row in rows if row["delta_v"] is None]
            if incomplete:
                performance["issues"].append(
                    f"第 {'、'.join(incomplete)} 级 Δv 不完整，请检查引擎数量、比冲、燃料和干重。"
                )
            ctx.update(
                performance=performance, launch_mass=launch_mass, body=params["body"],
                payload=payload, payload_mass=mass, manual=manual is not None,
                total_dv=rows[-1]["cumulative"] if rows else None,
            )
        else:
            rows = [{"stage_order": stage.stage_order} for stage in stages]
        ctx["stage_rows"] = rows
        # 只标记原始编号的断点，不在查看或模拟时重排。
        expected = 1
        for row, stage in zip(rows, stages):
            if stage.stage_order != expected and "order_warning" not in ctx:
                if stage.stage_order < 1:
                    ctx["order_warning"] = "存在旧第 0 级，请核对后编辑或重新编号。"
                elif expected == 1:
                    ctx["order_warning"] = "缺少第 1 级，请核对起飞级或重新编号。"
                else:
                    ctx["order_warning"] = "级序不连续，请核对缺失的级或重新编号。"
            prefix = f"e{stage.pk}"
            editing = self.open_dialog == "edit" and self.open_pk == stage.pk
            row.update(
                stage=stage, prefix=prefix, open_edit=editing,
                order_break=stage.stage_order != expected,
                edit_id=f"dlg-edit-{stage.pk}", del_id=f"dlg-del-{stage.pk}",
                form=self.bound_form if editing else self.build_form(None, stage, prefix=prefix),
            )
            expected = stage.stage_order + 1
        return ctx
