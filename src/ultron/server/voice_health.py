"""On-demand local pressure checks. Never close apps or change power settings."""

from __future__ import annotations

from typing import Any

import psutil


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
    if cpu >= 90:
        pressure.append("High CPU load. Check Task Manager sorted by CPU.")
    if ram >= 90:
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
        else:
            readings.append(
                "No clear cause in these readings. Check again during a slowdown."
            )
    return " ".join(readings)
