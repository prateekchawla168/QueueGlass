"""Phase 7 — NiceGUI dashboard."""

import argparse
import hmac
import math
import secrets
import sys
from datetime import datetime

from nicegui import app, ui
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse, RedirectResponse

from queueglass import (
    aggregateData,
    createPanelInventory,
    filterData,
    formatData,
    getSlurmData,
    parseData,
)

CACHE_DIR = "cached"

_AUTH_TOKEN = None
_SESSION_TOKEN = None
_AUTH_MIDDLEWARE_ADDED = False
_AUTH_COOKIE = "queueglass_token"


def _ensure_token():
    global _AUTH_TOKEN
    if _AUTH_TOKEN is None:
        _AUTH_TOKEN = secrets.token_urlsafe(24)
    return _AUTH_TOKEN


def _ensure_session_token():
    global _SESSION_TOKEN
    if _SESSION_TOKEN is None:
        _SESSION_TOKEN = secrets.token_urlsafe(24)
    return _SESSION_TOKEN


def auth_token():
    return _ensure_token()


def dashboard_url(host, port):
    return f"http://{host}:{port}/?token={_ensure_token()}"


def print_dashboard_url(host, port, stream=None):
    stream = sys.stdout if stream is None else stream
    try:
        interactive = stream.isatty()
    except (AttributeError, OSError):
        interactive = False
    if interactive:
        print(
            f"dashboard: {dashboard_url(host, port)}",
            file=stream,
            flush=True,
        )
    else:
        print(
            f"dashboard: http://{host}:{port}/ (one-time login URL with "
            "token requires an interactive terminal)",
            file=stream,
            flush=True,
        )


def _secret_matches(value, expected):
    if not value or not expected:
        return False
    return hmac.compare_digest(
        value.encode("utf-8"), expected.encode("utf-8")
    )


def _token_matches(value):
    return _secret_matches(value, _ensure_token())


def _session_token_matches(value):
    return _secret_matches(value, _SESSION_TOKEN)


class _TokenAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, dispatch=None):
        super().__init__(app, dispatch=dispatch)
        self._query_token_redeemed = False

    async def dispatch(self, request, call_next):
        query_token = request.query_params.get("token")
        cookie_token = request.cookies.get(_AUTH_COOKIE)
        if _session_token_matches(cookie_token):
            return await call_next(request)
        if not self._query_token_redeemed and _token_matches(query_token):
            self._query_token_redeemed = True
            response = RedirectResponse("/", status_code=302)
            response.set_cookie(
                _AUTH_COOKIE,
                _ensure_session_token(),
                httponly=True,
                samesite="strict",
                secure=request.url.scheme == "https",
            )
            return response
        return PlainTextResponse(
            "QueueGlass: unauthorized; open the URL with ?token= printed "
            "in the terminal.",
            status_code=401,
        )

_PAYLOAD_CACHE = {"stamp": None, "payload": None}

TEXT_COLOR = "#6b7280"
AXIS_LINE = "#9ca3af"
TOOLTIP_BG = "#1f2937"
TOOLTIP_TEXT = "#f9fafb"
DEFAULT_VIEW_JOBS = 31

RUNNING_MEASURES = (
    ("Jobs", "jobs", "int", " jobs", "count"),
    ("Core-hours", "core_hours", "float", " core-h", "sum"),
    ("Runtime", "runtime_s", "duration", "", "sum"),
    ("Peak RSS", "max_rss_mb", "memory", "", "max"),
    ("CPUs", "alloc_cpus", "int", "", "sum"),
)


def configure(cache_dir):
    global CACHE_DIR
    CACHE_DIR = cache_dir


def run(host="127.0.0.1", port=8080):
    global _AUTH_MIDDLEWARE_ADDED
    _ensure_token()
    if not _AUTH_MIDDLEWARE_ADDED:
        app.add_middleware(_TokenAuthMiddleware)
        _AUTH_MIDDLEWARE_ADDED = True
    ui.run(
        host=host,
        port=port,
        title="QueueGlass",
        show=False,
        reload=False,
        dark=None,
    )


def _load(path):
    stamp = parseData.store_stamp(path)
    if stamp is None:
        return None, None
    if _PAYLOAD_CACHE["stamp"] != stamp:
        try:
            payload = parseData.read_payload(path)
        except (OSError, ValueError):
            return None, stamp
        _PAYLOAD_CACHE["stamp"] = stamp
        _PAYLOAD_CACHE["payload"] = payload
    return _PAYLOAD_CACHE["payload"], stamp


def _duration_scale(max_seconds):
    if max_seconds >= 3600:
        return 1.0 / 3600.0, "h"
    if max_seconds >= 60:
        return 1.0 / 60.0, "min"
    return 1.0, "s"


def _chart_options(panel, fmt_opts):
    points = panel.get("points") or []
    value_kind = panel.get("value_kind") or "float"
    measure_label = panel.get("measure_label") or panel.get("measure") or ""
    unit = panel.get("unit") or ""
    digits = int(fmt_opts.get("digits", 1))
    memory_unit = fmt_opts.get("memory_unit", "GiB")
    is_histogram = panel.get("kind") == "histogram"

    if is_histogram and panel.get("measure_kind") == "memory":
        histogram = createPanelInventory.HISTOGRAM_SPECS.get(panel.get("measure"))
        if histogram is not None and len(histogram[0]) >= len(points) + 1:
            edges = histogram[0]
            points = [
                (
                    formatData.fmt_memory_range(
                        edges[index], edges[index + 1], memory_unit
                    ),
                    value,
                )
                for index, (_label, value) in enumerate(points)
            ]

    raw_values = [
        float(value) if value is not None else 0.0 for _label, value in points
    ]
    scale = 1.0
    axis_suffix = unit
    name_suffix = ""
    if value_kind == "memory":
        scale = 1.0 / 1024.0 if memory_unit == "GiB" else 1.0
        axis_suffix = f" {memory_unit}"
        name_suffix = f" ({memory_unit})"
    elif value_kind == "duration":
        scale, duration_unit = _duration_scale(max(raw_values) if raw_values else 0.0)
        axis_suffix = f" {duration_unit}"
        name_suffix = f" ({duration_unit})"
    if is_histogram:
        series_name = "Jobs"
        axis_name = "Jobs"
        axis_suffix = ""
    else:
        series_name = measure_label + name_suffix
        axis_name = None if axis_suffix.strip() else measure_label
    labels = [str(label) for label, _value in points]
    values = [round(raw * scale, digits) for raw in raw_values]

    category_axis = {
        "type": "category",
        "data": labels,
        "axisLine": {"lineStyle": {"color": AXIS_LINE}},
        "axisLabel": {
            "interval": "auto",
            "width": 140,
            "overflow": "truncate",
            "color": TEXT_COLOR,
        },
    }
    value_axis = {
        "type": "value",
        "axisLabel": {"formatter": "{value}" + axis_suffix, "color": TEXT_COLOR},
        "axisLine": {"lineStyle": {"color": AXIS_LINE}},
        "splitLine": {"lineStyle": {"color": AXIS_LINE, "opacity": 0.25}},
    }
    if axis_name:
        value_axis["name"] = axis_name
        value_axis["nameLocation"] = "middle"
        value_axis["nameGap"] = 40
        value_axis["nameTextStyle"] = {"color": TEXT_COLOR}
    vertical = panel.get("kind") in ("bar", "histogram")
    if vertical:
        category_axis["axisLabel"]["rotate"] = 30
        x_axis = category_axis
        y_axis = value_axis
    else:
        category_axis["inverse"] = True
        x_axis = value_axis
        y_axis = category_axis
    return {
        "tooltip": {
            "trigger": "axis",
            "axisPointer": {"type": "shadow"},
            "backgroundColor": TOOLTIP_BG,
            "borderColor": TOOLTIP_BG,
            "textStyle": {"color": TOOLTIP_TEXT},
        },
        "grid": {
            "left": 12,
            "right": 28,
            "top": 44,
            "bottom": 12,
            "containLabel": True,
        },
        "xAxis": x_axis,
        "yAxis": y_axis,
        "series": [
            {
                "type": "bar",
                "name": series_name,
                "data": values,
                "barMaxWidth": 32,
                "itemStyle": {"color": "#2563eb"},
            }
        ],
    }


@ui.page("/")
def dashboard_page():
    cache_dir = CACHE_DIR
    data_path = parseData.data_path(cache_dir)
    state = {"stamp": None, "ready": False, "running_measure": "jobs"}
    dark_mode = ui.dark_mode(None)

    def set_running_measure(value):
        state["running_measure"] = value
        refresh()

    def apply_theme(value):
        if value == "Dark":
            dark_mode.enable()
        elif value == "Light":
            dark_mode.disable()
        else:
            dark_mode.auto()

    def on_interval_change(event):
        try:
            seconds = int(float(event.value))
        except (TypeError, ValueError):
            return
        getSlurmData.write_interval(cache_dir, seconds)

    with ui.left_drawer(value=True).classes("dark:bg-neutral-900").style(
        "width: 320px"
    ):
        with ui.column().classes("w-full gap-2 p-3"):
            ui.label("QueueGlass Dashboard").classes("text-lg font-semibold")
            status_label = ui.label("").classes("text-xs whitespace-pre-line")
            interval_input = ui.number(
                "Query interval (s)",
                value=getSlurmData.DEFAULT_INTERVAL,
                min=getSlurmData.MIN_INTERVAL,
                max=getSlurmData.MAX_INTERVAL,
                step=5,
                precision=0,
                on_change=on_interval_change,
            ).classes("w-full")

            ui.separator().classes("dark:bg-neutral-700")
            ui.label("Filters").classes("text-lg font-semibold")
            partitions = ui.select(
                options=[], multiple=True, label="Partitions",
                on_change=lambda: refresh(),
            ).classes("w-full")
            states = ui.select(
                options=[], multiple=True, label="States",
                on_change=lambda: refresh(),
            ).classes("w-full")
            accounts = ui.select(
                options=[], multiple=True, label="Accounts",
                on_change=lambda: refresh(),
            ).classes("w-full")
            name_query = ui.input(
                "Job name contains", on_change=lambda: refresh()
            ).classes("w-full")
            failed_only = ui.checkbox(
                "Failed jobs only", on_change=lambda: refresh()
            )

            ui.separator().classes("dark:bg-neutral-700")
            ui.label("Formatting").classes("text-lg font-semibold")
            with ui.expansion("Theme").classes("w-full"):
                with ui.row().classes("w-full gap-1 no-wrap"):
                    for theme in ("Light", "System", "Dark"):
                        ui.button(
                            theme,
                            on_click=lambda value=theme: apply_theme(value),
                        ).classes("flex-1")
            with ui.expansion("Advanced controls").classes("w-full"):
                memory_unit = ui.select(
                    ["GiB", "MiB"], value="GiB", label="Memory",
                    on_change=lambda: refresh(),
                ).classes("w-full")
                ui.label("Decimals").classes("text-xs")
                digits = ui.slider(
                    min=0, max=3, step=1, value=1, on_change=lambda: refresh()
                ).props("label snap")
                duration_style = ui.select(
                    ["compact", "clock", "seconds"], value="compact",
                    label="Duration", on_change=lambda: refresh(),
                ).classes("w-full")

            ui.separator()
            panel_select = ui.select(
                options={}, multiple=True, label="Panels",
                on_change=lambda: refresh(),
            ).classes("w-full")

    with ui.column().classes("w-full gap-4 p-4"):
        title_label = ui.label("QueueGlass").classes("text-2xl font-bold")
        subtitle_label = ui.label("").classes("text-xs opacity-70")
        with ui.row().classes("w-full items-center gap-4 no-wrap"):
            days_label = ui.label("Show last N days").classes("text-sm")
            days_slider = ui.slider(min=1, max=1, step=1, value=1).classes("grow")
            days_slider.on("change", lambda: refresh())
        jobs_caption = ui.label("").classes("text-xs opacity-70")
        with ui.row().classes("w-full gap-4 items-stretch no-wrap"):
            with ui.column().classes(
                "flex-1 gap-2 border-r border-gray-300 dark:border-neutral-700 pr-4"
            ):
                ui.label("Jobs").classes("text-sm font-semibold")
                with ui.row().classes("w-full gap-3 flex-wrap"):
                    metrics = {}
                    for name in (
                        "Jobs",
                        "Completed",
                        "Failed",
                        "Core-hours",
                        "Avg wait",
                        "Avg runtime",
                    ):
                        with ui.card().classes(
                            "min-w-[120px] dark:bg-neutral-800"
                        ):
                            ui.label(name).classes(
                                "text-[11px] uppercase tracking-wide opacity-70"
                            )
                            metrics[name] = ui.label("—").classes(
                                "text-xl font-bold"
                            )
            with ui.column().classes("flex-1 gap-2"):
                ui.label("Running / Pending").classes("text-sm font-semibold")
                with ui.row().classes("w-full gap-3 flex-wrap"):
                    active_metrics = {}
                    for name in (
                        "Running",
                        "Pending",
                        "Running core-hours",
                        "Avg runtime (running)",
                        "Avg wait (pending)",
                    ):
                        with ui.card().classes(
                            "min-w-[120px] dark:bg-neutral-800"
                        ):
                            ui.label(name).classes(
                                "text-[11px] uppercase tracking-wide opacity-70"
                            )
                            active_metrics[name] = ui.label("—").classes(
                                "text-xl font-bold"
                            )
        with ui.row().classes("w-full gap-4 items-start no-wrap"):
            with ui.column().classes("flex-1 gap-2"):
                ui.label("Jobs past").classes("text-sm font-semibold")
                panels_container = ui.column().classes("w-full gap-4")
            with ui.column().classes("flex-1 gap-2"):
                ui.label("Jobs running").classes("text-sm font-semibold")
                with ui.row().classes("w-full gap-1 flex-wrap"):
                    for label, key, *_rest in RUNNING_MEASURES:
                        ui.button(
                            label,
                            on_click=lambda value=key: set_running_measure(
                                value
                            ),
                        )
                running_chart_container = ui.column().classes("w-full")

    def refresh():
        payload, stamp = _load(data_path)
        if payload is None:
            title_label.text = "QueueGlass"
            subtitle_label.text = f"Waiting for the collector to write {data_path}"
            panels_container.clear()
            running_chart_container.clear()
            return
        state["stamp"] = stamp
        meta = payload.get("meta") or {}
        jobs_all = payload.get("jobs") or []
        window_days = max(1, int(meta.get("days") or getSlurmData.DEFAULT_DAYS))

        title_label.text = "QueueGlass — " + str(payload.get("target") or "cluster")

        last_dt = parseData.parse_dt(meta.get("last_collect_at"))
        age = (datetime.now() - last_dt).total_seconds() if last_dt else None
        interval = max(
            getSlurmData.MIN_INTERVAL,
            int(meta.get("interval") or getSlurmData.DEFAULT_INTERVAL),
        )
        lines = [
            "Last collected: "
            + formatData.fmt_time(meta.get("last_collect_at"), "full")
        ]
        if age is not None and age > 2 * interval:
            lines.append(f"Stale: {int(age)} s old (interval {interval} s)")
        if not meta.get("last_collect_ok", True):
            lines.append("Error: " + str(meta.get("last_error") or "collector error"))
        status_label.text = "\n".join(lines)
        if not state["ready"]:
            interval_input.value = interval

        was_max = days_slider.value >= days_slider.max
        now = datetime.now()
        stamps = []
        for job in jobs_all:
            submit = parseData.parse_dt(job.get("submit_at"))
            if submit is not None:
                stamps.append(submit)
        stamps.sort(reverse=True)
        if stamps:
            span_days = math.ceil(
                (now - stamps[-1]).total_seconds() / 86400.0
            )
        else:
            span_days = 1
        max_days = max(1, min(window_days, span_days))
        if len(stamps) >= DEFAULT_VIEW_JOBS:
            default_days = math.ceil(
                (now - stamps[DEFAULT_VIEW_JOBS - 1]).total_seconds()
                / 86400.0
            )
            default_days = max(1, default_days)
        else:
            default_days = max_days
        default_days = min(default_days, max_days)
        if days_slider.max != max_days:
            days_slider.max = max_days
            if not state["ready"]:
                days_slider.value = default_days
            elif was_max:
                days_slider.value = max_days
        if days_slider.value > max_days:
            days_slider.value = max_days
        days_label.text = f"Show last {int(days_slider.value)} days"

        options = filterData.filter_options(jobs_all)
        partitions.set_options(options["partitions"])
        states.set_options(options["states"])
        accounts.set_options(options["accounts"])

        filters = {
            "days": None
            if days_slider.value >= days_slider.max
            else int(days_slider.value),
            "partitions": partitions.value or [],
            "states": states.value or [],
            "accounts": accounts.value or [],
            "name": name_query.value or "",
            "failed_only": bool(failed_only.value),
        }
        filtered_jobs = filterData.filter_jobs(jobs_all, filters)
        filtered = filterData.is_filtered(filters)
        jobs_caption.text = f"{len(filtered_jobs):,} of {len(jobs_all):,} jobs shown"

        digits_value = int(digits.value or 1)
        duration_value = duration_style.value or "compact"
        fmt_opts = {
            "duration": duration_value,
            "memory_unit": memory_unit.value or "GiB",
            "digits": digits_value,
        }

        summary = aggregateData.summary(filtered_jobs)
        running_jobs = [
            job for job in filtered_jobs if job.get("state_base") == "RUNNING"
        ]
        pending_jobs = [
            job for job in filtered_jobs if job.get("state_base") == "PENDING"
        ]
        running_summary = aggregateData.summary(running_jobs)
        pending_summary = aggregateData.summary(pending_jobs)
        metrics["Jobs"].text = formatData.fmt_int(summary["total"])
        metrics["Completed"].text = formatData.fmt_int(summary["completed"])
        metrics["Failed"].text = formatData.fmt_int(summary["failed"])
        metrics["Core-hours"].text = formatData.fmt_float(
            summary["core_hours"], digits_value
        )
        metrics["Avg wait"].text = formatData.fmt_duration(
            summary["avg_wait_s"], duration_value
        )
        metrics["Avg runtime"].text = formatData.fmt_duration(
            summary["avg_runtime_s"], duration_value
        )
        active_metrics["Running"].text = formatData.fmt_int(
            summary["running"]
        )
        active_metrics["Pending"].text = formatData.fmt_int(
            summary["pending"]
        )
        active_metrics["Running core-hours"].text = formatData.fmt_float(
            running_summary["core_hours"], digits_value
        )
        active_metrics["Avg runtime (running)"].text = formatData.fmt_duration(
            running_summary["avg_runtime_s"], duration_value
        )
        active_metrics["Avg wait (pending)"].text = formatData.fmt_duration(
            pending_summary["avg_wait_s"], duration_value
        )

        running_measure = state.get("running_measure", "jobs")
        measure_specs = {
            key: (label, kind, unit, agg)
            for label, key, kind, unit, agg in RUNNING_MEASURES
        }
        label, kind, unit, agg = measure_specs.get(
            running_measure, measure_specs["jobs"]
        )
        running_spec = {
            "id": f"running__{running_measure}",
            "label": f"{label} by Job name",
            "dimension": "JobName",
            "measure": running_measure,
            "agg": agg,
            "kind": "barh",
            "measure_label": label,
            "unit": unit,
            "value_kind": kind,
        }
        running_points = aggregateData.group_by(
            running_jobs,
            "JobName",
            running_measure,
            agg=agg,
            kind=kind,
            limit=createPanelInventory.PANEL_LIMIT,
            sort="value",
        )
        running_panel = createPanelInventory.panel_payload(
            running_spec, running_points
        )
        running_chart_container.clear()
        if not running_jobs:
            with running_chart_container:
                ui.label("No running jobs").classes("text-xs opacity-70")
        else:
            with running_chart_container:
                ui.echart(_chart_options(running_panel, fmt_opts)).classes(
                    "w-full"
                ).style("height: 320px")

        inventory = createPanelInventory.load_or_build(
            cache_dir, filtered_jobs, filtered
        )
        specs = {panel["id"]: panel for panel in inventory.get("panels") or []}
        panel_options = {
            panel["id"]: panel["label"] for panel in inventory.get("panels") or []
        }
        if not state["ready"]:
            defaults = [
                panel_id
                for panel_id in inventory.get("default") or []
                if panel_id in specs
            ]
            panel_select.set_options(panel_options, value=defaults)
            state["ready"] = True
        else:
            panel_select.set_options(panel_options)

        panels_container.clear()
        chosen = panel_select.value or []
        if not chosen:
            with panels_container:
                ui.label("Pick one or more panels from the sidebar.").classes(
                    "text-sm opacity-70"
                )
            return
        cached_values = inventory.get("values") or {}
        for panel_id in chosen:
            spec = specs.get(panel_id)
            if spec is None:
                continue
            if panel_id in cached_values:
                points = cached_values[panel_id]
            else:
                points = createPanelInventory.build_panel(filtered_jobs, spec)["points"]
            panel = createPanelInventory.panel_payload(spec, points)
            with panels_container:
                with ui.card().classes("w-full dark:bg-neutral-800"):
                    ui.label(spec["label"]).classes("text-sm font-semibold")
                    if not panel["points"]:
                        ui.label("No data").classes("text-xs opacity-70")
                    else:
                        ui.echart(_chart_options(panel, fmt_opts)).classes(
                            "w-full"
                        ).style("height: 320px")

    def tick():
        stamp = parseData.store_stamp(data_path)
        if stamp != state["stamp"]:
            refresh()

    refresh()
    ui.timer(1.0, tick)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", default=CACHE_DIR)
    parser.add_argument("--address", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)
    configure(args.cache_dir)
    print_dashboard_url(args.address, args.port)
    run(host=args.address, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
