import json
from pathlib import Path

import pytest

from app.geometry.solid import measure_solid

CASES = json.loads((Path(__file__).parents[2] / "shared/fixtures/solids/measurements.json").read_text())


@pytest.mark.parametrize("case", CASES["valid"])
def test_solid_measurements(case):
    actual = measure_solid(case["solid"])
    for key in ("area", "volume"):
        assert actual[key] == pytest.approx(case[key], abs=1e-9, rel=1e-9)


@pytest.mark.parametrize(
    "solid",
    CASES["invalid"]
    + [
        {"kind": "sphere", "radius": float("nan")},
        {"kind": "sphere", "radius": float("inf")},
        {"kind": "sphere", "radius": 10**400},
    ],
)
def test_invalid_solid(solid):
    with pytest.raises(ValueError, match="invalid_solid"):
        measure_solid(solid)
