"""Exact formulas for the total surface area and volume of closed solids."""

import math


def _positive(value: object) -> float:
    if type(value) in (float, int):
        try:
            if math.isfinite(value) and value > 0:
                return float(value)
        except OverflowError:
            pass
    raise ValueError("invalid_solid")


def measure_solid(value: object) -> dict[str, float]:
    if not isinstance(value, dict):
        raise ValueError("invalid_solid")
    match value:
        case {"kind": "sphere", "radius": radius} if len(value) == 2:
            r = _positive(radius)
            area = 4 * math.pi * r * r
            volume = area * r / 3
        case {"kind": "cylinder" | "cone", "radius": radius, "height": height} if len(value) == 3:
            r, h = _positive(radius), _positive(height)
            base = math.pi * r * r
            if value["kind"] == "cone":
                area = base + math.pi * r * math.hypot(r, h)
                volume = base * h / 3
            else:
                area = 2 * math.pi * r * (r + h)
                volume = base * h
        case {"kind": "prism", "width": width, "depth": depth, "height": height} if len(value) == 4:
            w, d, h = _positive(width), _positive(depth), _positive(height)
            area = 2 * (w * d + w * h + d * h)
            volume = w * d * h
        case _:
            raise ValueError("invalid_solid")
    return {"area": _positive(area), "volume": _positive(volume)}
