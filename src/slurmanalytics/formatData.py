"""Phase 6 — formatting helpers (pure functions, option-driven)."""


def fmt_int(value):
    if value is None:
        return "—"
    return f"{int(value):,}"


def fmt_float(value, digits=1):
    if value is None:
        return "—"
    return f"{float(value):,.{int(digits)}f}"


def fmt_duration(value, style="compact"):
    if value is None:
        return "—"
    seconds = max(0, int(float(value)))
    if style == "seconds":
        return f"{seconds:,} s"
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if style == "clock":
        if days:
            return f"{days}-{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    if days:
        return f"{days}d {hours:02d}:{minutes:02d}"
    if hours:
        return f"{hours}h {minutes:02d}m"
    if minutes:
        return f"{minutes}m {seconds:02d}s"
    return f"{seconds}s"


def fmt_memory(value_mb, unit="GiB"):
    if value_mb is None:
        return "—"
    mb = float(value_mb)
    if unit == "MiB":
        return f"{_trim(mb)} MiB"
    return f"{_trim(mb / 1024.0)} GiB"


def fmt_memory_range(low_mb, high_mb, unit="GiB"):
    if low_mb is None and high_mb is None:
        return "all"
    if low_mb is None or low_mb == 0:
        return "<" + fmt_memory(high_mb, unit)
    if high_mb is None:
        return ">" + fmt_memory(low_mb, unit)
    scale = 1024.0 if unit != "MiB" else 1.0
    return f"{_trim(float(low_mb) / scale)}-{fmt_memory(high_mb, unit)}"


def _trim(value, digits=2):
    text = f"{value:,.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def fmt_time(value, style="short"):
    if not value:
        return "—"
    text = str(value).replace("T", " ")
    if style == "full":
        return text[:19]
    return text[:16]


def fmt_value(value, kind="text", opts=None):
    opts = opts or {}
    if value is None:
        return "—"
    if kind == "int":
        return fmt_int(value)
    if kind == "float":
        return fmt_float(value, int(opts.get("digits", 1)))
    if kind == "duration":
        return fmt_duration(value, opts.get("duration", "compact"))
    if kind == "memory":
        return fmt_memory(value, opts.get("memory_unit", "GiB"))
    if kind == "time":
        return fmt_time(value, opts.get("time", "short"))
    if kind == "percent":
        return f"{100.0 * float(value):.1f}%"
    return str(value)
