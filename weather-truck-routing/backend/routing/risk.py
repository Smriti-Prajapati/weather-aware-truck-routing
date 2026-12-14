"""Weather risk classification. Thresholds come straight from the assessment brief."""

LEVELS = ["low", "moderate", "high", "severe", "no_travel"]
LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)


def _wind_level(mph):
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        return SEVERE
    if mph >= 35:
        return HIGH
    if mph >= 25:
        return MODERATE
    return LOW


def _rain_level(inch_hr):
    if inch_hr > 1.00:
        return NO_TRAVEL
    if inch_hr >= 0.50:
        return SEVERE
    if inch_hr >= 0.25:
        return HIGH
    if inch_hr >= 0.10:
        return MODERATE
    return LOW


def _snow_level(inch_hr):
    if inch_hr > 3.0:
        return NO_TRAVEL
    if inch_hr >= 2.0:
        return SEVERE
    if inch_hr >= 1.0:
        return HIGH
    if inch_hr >= 0.5:
        return MODERATE
    return LOW


def classify(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Return (level_index, reasons). The worst condition wins, then load rules escalate it."""
    parts = {
        "wind": _wind_level(wind_mph),
        "rain": _rain_level(rain_in_hr),
        "snow": _snow_level(snow_in_hr),
    }
    level = max(parts.values())
    reasons = [f"{k} {LEVELS[v].replace('_', ' ')}" for k, v in parts.items() if v > LOW]

    # load rules (only ever escalate)
    if 45 <= wind_mph < 55 and load_lb > 30000 and level < NO_TRAVEL:
        level = NO_TRAVEL
        reasons.append("wind 45-54 mph with load over 30,000 lb")
    elif 35 <= wind_mph < 45 and load_lb > 40000 and level < SEVERE:
        level = SEVERE
        reasons.append("wind 35-44 mph with load over 40,000 lb")
    return level, reasons
