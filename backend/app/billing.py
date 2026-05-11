from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class DeviceProfile:
    label: str
    load_min: float
    load_default: float
    load_max: float


DEVICE_PROFILES: Dict[str, DeviceProfile] = {
    "AIR_CONDITIONER_INVERTER": DeviceProfile("Inverter AC", 0.35, 0.55, 0.75),
    "REFRIGERATOR": DeviceProfile("Refrigerator", 0.20, 0.30, 0.45),
    "ELECTRIC_WATER_HEATER": DeviceProfile("Electric Water Heater", 0.85, 0.95, 1.00),
    "WASHING_MACHINE": DeviceProfile("Washing Machine", 0.15, 0.25, 0.35),
    "COOKING_HEATING": DeviceProfile("Cooking/Heating", 0.70, 0.85, 1.00),
    "HAIR_DRYER": DeviceProfile("Hair Dryer", 0.90, 0.95, 1.00),
    "CUSTOM": DeviceProfile("Custom", 0.40, 0.70, 1.00),
}


def round2(value: float) -> float:
    return round(value + 1e-10, 2)


def _energy_kwh(power_w: float, hours_per_day: float, days: int, load_factor: float) -> float:
    base = (power_w / 1000.0) * hours_per_day * float(days)
    return base * load_factor


def estimate_simple_bill(
    power_w: float,
    hours_per_day: float,
    days: int,
    landlord_rate_yuan_per_kwh: float,
    device_type: str,
    custom_device_name: str | None = None,
    exact_energy_kwh: float | None = None,
) -> Dict[str, object]:
    profile = DEVICE_PROFILES.get(device_type, DEVICE_PROFILES["CUSTOM"])
    device_label = profile.label
    if device_type == "CUSTOM" and custom_device_name:
        device_label = custom_device_name.strip() or profile.label
    if exact_energy_kwh is not None:
        min_kwh = default_kwh = max_kwh = max(exact_energy_kwh, 0.0)
        load_assumption = "exact_energy_kwh_mode"
    else:
        min_kwh = _energy_kwh(power_w, hours_per_day, days, profile.load_min)
        default_kwh = _energy_kwh(power_w, hours_per_day, days, profile.load_default)
        max_kwh = _energy_kwh(power_w, hours_per_day, days, profile.load_max)
        load_assumption = f"load_factor={profile.load_min:.2f}~{profile.load_max:.2f}"

    return {
        "energy": {
            "min_kwh": round2(min_kwh),
            "default_kwh": round2(default_kwh),
            "max_kwh": round2(max_kwh),
        },
        "bill": {
            "min_yuan": round2(min_kwh * landlord_rate_yuan_per_kwh),
            "default_yuan": round2(default_kwh * landlord_rate_yuan_per_kwh),
            "max_yuan": round2(max_kwh * landlord_rate_yuan_per_kwh),
        },
        "assumptions": [
            f"landlord_rate={landlord_rate_yuan_per_kwh:.2f} yuan/kWh",
            f"device={device_label}",
            load_assumption,
        ],
    }


def validate_manual_power_range(power_w: float) -> Tuple[bool, str]:
    if power_w < 100 or power_w > 5000:
        return False, "manual power must be in range 100-5000W"
    return True, ""
