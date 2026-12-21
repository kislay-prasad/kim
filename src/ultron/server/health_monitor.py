"""One approved, short-lived set of local measurements. No process or file names."""

from __future__ import annotations

import re
import shutil
import threading
import time
from dataclasses import dataclass, field

import psutil

from ultron.server import app_tracker, voice_modes

START = re.compile(
    r"(?:start monitoring|monitor|track) "
    r"(?:my |the )?(?:pc|computer|laptop) health"
    r"(?: for (?:a minute|one minute|60 seconds))?",
    re.I,
)
STOP = re.compile(
    r"(?:stop|cancel|clear) (?:my |the )?(?:health monitor(?:ing)?|health report)", re.I
)
READ = re.compile(
    r"(?:(?:read|show|check) (?:my |the )?health report|health monitor status)", re.I
)
PREVIEW = (
    "Sample CPU, memory, disk, battery, GPU and available temperatures "
    "for one minute? Readings expire two minutes after starting. "
    "Say confirm to start or cancel."
)
_COUNT = 12
_PERIOD = 5.0
_RETENTION = 60.0


def _graphics() -> dict[str, float]:
    try:
        import pynvml as nv
    except (ImportError, OSError):
        return {}
    values = {}
    try:
        nv.nvmlInit()
        try:
            gpu = nv.nvmlDeviceGetHandleByIndex(0)
            busy = nv.nvmlDeviceGetUtilizationRates(gpu).gpu
            memory = nv.nvmlDeviceGetMemoryInfo(gpu)
            if 0 <= busy <= 100:
                values["GPU"] = busy
            if memory.total > 0 and 0 <= memory.used <= memory.total:
                values["video memory"] = 100 * memory.used / memory.total
            temp = nv.nvmlDeviceGetTemperature(gpu, nv.NVML_TEMPERATURE_GPU)
            if 0 < temp < 150:
                values["GPU temperature"] = temp
                limit = nv.nvmlDeviceGetTemperatureThreshold(
                    gpu, nv.NVML_TEMPERATURE_THRESHOLD_SLOWDOWN
                )
                if 0 < limit <= temp:
                    values["slowdown threshold"] = limit
        finally:
            nv.nvmlShutdown()
    except (nv.NVMLError, OSError, AttributeError, NotImplementedError):
        pass
    return values


def _sample() -> dict[str, float]:
    values = {
        "CPU": psutil.cpu_percent(interval=1),
        "memory": psutil.virtual_memory().percent,
    }
    if not all(0 <= v <= 100 for v in values.values()):
        raise ValueError("Invalid utilization")
    values.update(_graphics())
    unavailable = (AttributeError, OSError, NotImplementedError, psutil.Error)
    try:
        values["free"] = shutil.disk_usage("C:\\").free / 2**30
    except unavailable:
        pass
    try:
        counters = psutil.disk_io_counters(nowrap=False)
        if counters is not None:
            values["bytes"] = counters.read_bytes + counters.write_bytes
            values["time"] = time.monotonic()
    except unavailable:
        pass
    try:
        battery = psutil.sensors_battery()
        if battery and 0 <= battery.percent <= 100:
            values["battery"] = battery.percent
            if battery.power_plugged is not None:
                values["AC"] = int(battery.power_plugged)
    except unavailable:
        pass
    try:
        temps = [
            item.current
            for chip, entries in psutil.sensors_temperatures().items()
            if chip in {"coretemp", "k10temp", "zenpower"}
            for item in entries
            if item.current is not None and 0 < item.current < 150
        ]
        if temps:
            values["CPU temperature"] = max(temps)
    except unavailable:
        pass
    return values


def _report(rows: list[dict[str, float]]) -> str:
    def readings(key: str) -> list[float]:
        return [row[key] for row in rows if key in row]

    lines = [f"{len(rows)} samples at five-second intervals."]
    for label in ("CPU", "memory", "GPU", "video memory"):
        series = readings(label)
        if not series:
            lines.append(f"{label} unavailable.")
            continue
        high = sum(n >= 90 for n in series)
        lines.append(
            f"{label} peaked at {max(series):.1f} percent, "
            f"at least 90 in {high} of {len(series)} readings."
        )
        if high == len(rows) and high >= 6:
            lines.append(f"Repeated high {label} use. Review {label} in Task Manager.")
    if free := readings("free"):
        lines.append(f"Minimum free on C was {min(free):.2f} GiB.")
        if min(free) < 5:
            lines.append("Review storage before saving large files.")
    else:
        lines.append("C drive space unavailable.")
    rates = [
        (b["bytes"] - a["bytes"]) / (b["time"] - a["time"]) / 2**20
        for a, b in zip(rows, rows[1:], strict=False)
        if "bytes" in a
        and "bytes" in b
        and b["bytes"] >= a["bytes"]
        and b["time"] > a["time"]
    ]
    lines.append(
        f"Peak combined disk transfer was {max(rates):.1f} MiB per second."
        if rates
        else "Disk transfer rate unavailable."
    )
    if battery := readings("battery"):
        source = {0: "on battery", 1: "plugged in"}.get(
            rows[-1].get("AC"), "power source unknown"
        )
        lines.append(
            f"Battery readings ranged from {min(battery):g} to "
            f"{max(battery):g} percent, {source}."
        )
        if rows[-1].get("AC") == 0 and rows[-1].get("battery", 100) <= 15:
            lines.append("Save your work and connect power.")
    else:
        lines.append("Battery unavailable.")
    for sensor in ("CPU temperature", "GPU temperature"):
        temps = readings(sensor)
        lines.append(
            f"{sensor} peaked at {max(temps):g} Celsius."
            if temps
            else f"{sensor} unavailable."
        )
    if limits := readings("slowdown threshold"):
        lines.append(
            f"GPU reached its reported slowdown threshold of "
            f"{limits[0]:g} Celsius. Check ventilation."
        )
    return " ".join(lines + ["These samples alone cannot prove a cause."])


@dataclass
class _Run:
    session: str
    start: float = field(default_factory=time.monotonic)
    wall: float = field(default_factory=time.time)
    stop: threading.Event = field(default_factory=threading.Event)
    rows: list[dict[str, float]] = field(default_factory=list)
    failed: bool = False

    def valid(self) -> bool:
        age = time.monotonic() - self.start
        return (
            not self.stop.is_set()
            and 0 <= age < _PERIOD * _COUNT + _RETENTION
            and abs(time.time() - self.wall - age) < 2
            and voice_modes.allows(self.session, "system_status")
            and app_tracker.desktop_active()
        )


_lock = threading.Lock()
_current: _Run | None = None


def _clear(run: _Run) -> None:
    global _current
    if _current is run:
        run.stop.set()
        run.rows.clear()
        _current = None


def clear(session: str) -> None:
    with _lock:
        if _current and _current.session == session:
            _clear(_current)


def _worker(run: _Run) -> None:
    try:
        for index in range(_COUNT):
            due = run.start + index * _PERIOD
            if run.stop.wait(max(0, due - time.monotonic())) or not run.valid():
                return
            if time.monotonic() >= due + _PERIOD:
                return
            try:
                row = _sample()
            except Exception:
                with _lock:
                    run.rows.clear()
                    run.failed = True
                break
            with _lock:
                if not run.valid() or time.monotonic() >= due + _PERIOD:
                    return
                run.rows.append(row)
        while run.valid() and not run.stop.wait(1):
            pass
    finally:
        with _lock:
            _clear(run)


def start(session: str, cancelled: threading.Event) -> str:
    global _current
    with _lock:
        run = _Run(session)
        if not run.valid() or cancelled.is_set():
            return "Health monitor unavailable. Check desktop access."
        if _current:
            if _current.valid() and (
                _current.session != session
                or (len(_current.rows) < _COUNT and not _current.failed)
            ):
                return "Health monitor busy. No new collection started."
            _clear(_current)
        _current = run
        try:
            threading.Thread(target=_worker, args=(run,), daemon=True).start()
        except RuntimeError:
            _clear(run)
            return "Health monitor could not start."
    return (
        "Health monitor started. Say read my health report or stop health monitoring."
    )


def read(session: str) -> str:
    with _lock:
        run = _current
        if run and run.session == session:
            if not run.valid():
                _clear(run)
            elif run.failed:
                return (
                    "Health sampling failed. Readings discarded. Try monitoring again."
                )
            elif len(run.rows) == _COUNT:
                return _report(run.rows)
            else:
                return f"Monitoring. {len(run.rows)} of {_COUNT} samples."
    return "No current health report. Say monitor my laptop health for one minute."
