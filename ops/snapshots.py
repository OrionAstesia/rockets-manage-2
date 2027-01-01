"""执行发射时固化计算输入与结果。读取历史记录时不再访问部件库。"""

from services.orbital import liftoff_performance, vehicle_delta_v


def _fields(obj, names):
    if obj is None:
        return None
    return {name: getattr(obj, name) for name in names.split()}


def launch_snapshot(flight):
    rocket, payload, site = flight.rocket, flight.payload, flight.site
    stages = list(rocket.stages.select_related("engine", "fuel_tank").order_by("stage_order"))
    mass = payload.mass if payload else 0
    rows = vehicle_delta_v(rocket, mass, stages=stages)
    launch_mass = rows[0]["m0"] if rows else None
    first = stages[0] if stages else None
    performance = liftoff_performance(first, launch_mass, site.body)
    configuration = []
    for stage, row in zip(stages, rows):
        config = _fields(stage, "stage_order engine_count tank_count structure_mass separation_type note")
        config.update(
            separation=stage.get_separation_type_display(),
            engine=_fields(stage.engine, "name dry_mass thrust_asl thrust_vac isp_asl isp_vac cost"),
            tank=_fields(stage.fuel_tank, "name dry_mass capacity fuel_type cost"),
            delta_v=row["delta_v"], initial_mass=row["m0"], final_mass=row["mf"],
        )
        configuration.append(config)
    return {
        "version": 1,
        "rocket": _fields(rocket, "name series manufacturer diameter cost"),
        "site": site.name,
        "body": _fields(site.body, "name mu radius has_atmosphere"),
        "payload": _fields(payload, "name mass payload_type cost"),
        "payload_mass": mass,
        "launch_mass": launch_mass,
        "stages": configuration,
        "total_dv": rows[-1]["cumulative"] if first and first.stage_order == 1 else None,
        "twr": performance["twr"],
        "cost": flight.cost,
    }
