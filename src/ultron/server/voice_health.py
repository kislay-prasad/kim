"""On-demand local pressure checks. Never close apps or change power settings."""

from __future__ import annotations

import re
from typing import Any

import psutil

SLOWDOWN = re.compile(
    r"why is (?:my |the )?(?:computer|laptop|pc) (?:running )?(?:so )?slow", re.I
)
_SAMPLES = 3


def sample_pressure(free_gb: float) -> dict[str, Any]:
    """A short foreground check. Keep only aggregate readings for this turn."""
    cpu, ram = [], []
    for _ in range(_SAMPLES):
        load = psutil.cpu_percent(interval=0.25)
        used = psutil.virtual_memory().percent
        if not (0 <= load <= 100 and 0 <= used <= 100):
            raise ValueError("Invalid utilization reading")
        cpu.append(load)
        ram.append(used)
    return {
        "cpu_pct": cpu[-1],
        "ram_used_pct": ram[-1],
        "disk_c_free_gb": free_gb,
        "cpu_samples": cpu,
        "ram_samples": ram,
    }


def _trend(label: str, samples: list[float], metric: str) -> str:
    high = sum(value >= 90 for value in samples)
    low, peak = min(samples), max(samples)
    span = f"{low:g} percent" if low == peak else f"{low:g} to {peak:g} percent"
    if not high:
        return f"{label} was below 90 percent in all {_SAMPLES} samples ({span})."
    if high == _SAMPLES:
        return (
            f"High {label} in all {_SAMPLES} samples ({span}). "
            f"Check Task Manager sorted by {metric}."
        )
    return (
        f"{label} reached 90 percent or more in {high} of {_SAMPLES} samples ({span})."
    )


def gpu_sample() -> tuple[int, int] | None:
    try:
        import pynvml as nv
    except (ImportError, OSError):
        return None
    try:
        nv.nvmlInit()
        try:
            device = nv.nvmlDeviceGetHandleByIndex(0)
            busy = nv.nvmlDeviceGetUtilizationRates(device).gpu
            memory = nv.nvmlDeviceGetMemoryInfo(device)
            if memory.total <= 0 or not 0 <= memory.used <= memory.total:
                return None
            if 0 <= busy <= 100:
                return busy, round(100 * memory.used / memory.total)
        finally:
            nv.nvmlShutdown()
    except (nv.NVMLError, OSError):
        return None
    return None


def battery_status() -> str:
    try:
        battery = psutil.sensors_battery()
    except (AttributeError, OSError, psutil.Error, NotImplementedError):
        battery = None
    if battery is None:
        return "Battery reading unavailable."
    power = {True: "plugged in", False: "on battery"}.get(
        battery.power_plugged, "power source unknown"
    )
    return f"Battery {battery.percent:.0f} percent, {power}."


def report(data: dict[str, Any], diagnose: bool) -> str:
    cpu = data["cpu_pct"]
    ram = data["ram_used_pct"]
    free = data["disk_c_free_gb"]
    readings = [
        f"CPU usage is {cpu} percent. Memory usage is {ram} percent.",
        f"Drive C has {free} gigabytes free.",
        battery_status(),
    ]
    pressure = []
    series = diagnose and "cpu_samples" in data and "ram_samples" in data
    if series:
        readings[0] = (
            "Three samples over about a second. "
            + _trend("CPU load", data["cpu_samples"], "CPU")
            + " "
            + _trend("memory use", data["ram_samples"], "memory")
        )
    if not series and cpu >= 90:
        pressure.append("High CPU load. Check Task Manager sorted by CPU.")
    if not series and ram >= 90:
        pressure.append("High memory use. Check Task Manager sorted by memory.")
    if free < 5:
        pressure.append("Low free space. Review storage before saving large files.")
    gpu = gpu_sample()
    if gpu is None:
        readings.append("NVIDIA readings unavailable.")
    else:
        busy, used = gpu
        readings.append(
            f"NVIDIA GPU {busy} percent busy, video memory {used} percent used."
        )
        if busy >= 90:
            pressure.append("High GPU load. Check GPU activity in Task Manager.")
        if used >= 90:
            pressure.append(
                "Video memory nearly full. Review graphics and model workloads."
            )
    if diagnose:
        if pressure:
            readings.append("Possible contributors in this snapshot:")
            readings.extend(pressure)
        elif series:
            readings.append(
                "This short check cannot establish the cause of a slowdown."
            )
        else:
            readings.append(
                "No clear cause in these readings. Check again during a slowdown."
            )
    return " ".join(readings)
