from __future__ import annotations
import re
import zoneinfo
from datetime import datetime, date, time

LONDON = zoneinfo.ZoneInfo("Europe/London")


def now_london() -> datetime:
    return datetime.now(LONDON)


def today_london() -> date:
    return now_london().date()


def parse_weight(text: str) -> float | None:
    """Parse a weight value from user input like '72.4', '72.4 kg', '72,4'."""
    text = text.strip().lower().replace("kg", "").replace(",", ".").strip()
    try:
        val = float(text)
        return val if 20.0 <= val <= 300.0 else None
    except ValueError:
        return None


def parse_float(text: str) -> float | None:
    text = text.strip().replace(",", ".").strip()
    try:
        return float(text)
    except ValueError:
        return None


def parse_int(text: str, default: int | None = None) -> int | None:
    text = text.strip()
    if default is not None and text in ("", "default", "d"):
        return default
    try:
        return int(text)
    except ValueError:
        return None


def parse_ratio(text: str) -> tuple[float, float] | None:
    """Parse '55/45' into (0.55, 0.45). Returns None if unparseable."""
    text = text.strip().lower()
    if text in ("fill", "fill the rest", "default"):
        return (0.55, 0.45)
    m = re.match(r"^(\d+)[/:](\d+)$", text)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    if a + b == 0:
        return None
    total = a + b
    return (a / total, b / total)


def parse_exercises(text: str) -> list[str]:
    """Parse a comma-separated exercise list into title-cased names."""
    parts = [p.strip() for p in text.split(",")]
    return [p.title() for p in parts if p]


def format_macros(calories: int, protein: float, carbs: float, fat: float) -> str:
    return f"{calories} kcal · {protein:.0f}g protein · {carbs:.0f}g carbs · {fat:.0f}g fat"


def format_trend_delta(current: float, previous: float | None) -> str:
    if previous is None:
        return ""
    delta = current - previous
    arrow = "↓" if delta < 0 else "↑" if delta > 0 else "→"
    return f"{arrow}{abs(delta):.1f} kg"


def parse_time_setting(text: str) -> time | None:
    """Parse 'HH:MM' or '7:30' or '7am' into a time object."""
    text = text.strip().lower()
    for fmt in ("%H:%M", "%I:%M%p", "%I%p", "%H%M"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def calorie_macro_check(
    calories: int,
    protein_g: float,
    weight_kg: float,
    rate_kg_per_week: float,
    tdee: float | None,
) -> list[str]:
    """Return a list of warning strings (empty = all good)."""
    warnings = []
    if calories < 1400:
        warnings.append(
            f"Below 1,400 kcal is very restrictive and risks muscle loss."
        )
    if tdee is not None:
        deficit = tdee - calories
        if deficit > 500:
            warnings.append(
                f"That's a {deficit:.0f} kcal deficit — above the 500 kcal/day "
                f"recommended for recomposition. Muscle retention may suffer."
            )
    if protein_g < 1.6 * weight_kg:
        suggested = round(1.8 * weight_kg)
        warnings.append(
            f"Protein ({protein_g:.0f}g) is below 1.6g/kg. "
            f"For recomposition, {suggested}g+ is recommended."
        )
    return warnings


def calculate_tdee(
    weight_kg: float,
    height_cm: float,
    age: int,
    sex: str,
    rate_kg_per_week: float,
) -> int:
    """Mifflin-St Jeor + lightly active + rate adjustment."""
    if sex == "female":
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age - 161
    else:
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    tdee = bmr * 1.375
    daily_adjustment = rate_kg_per_week * 7700 / 7
    return round(tdee + daily_adjustment)
