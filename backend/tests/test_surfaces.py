import json
from io import BytesIO
from math import hypot
from pathlib import Path

import pytest
from PIL import Image

from app.geometry.contours import sample_contours
from app.geometry.rendering3d import render_contours_png, render_solid_png, render_surface_png
from app.geometry.surface import sample_surface

FIXTURE = json.loads(
    (Path(__file__).parents[2] / "shared/fixtures/functions/sampling.json").read_text()
)


def definition(expression: str) -> dict:
    return {
        "version": 1,
        "expression": expression,
        "domain": {"x": [-2, 2], "y": [-2, 2]},
        "parameters": {},
    }


def colors(png: bytes) -> int:
    image = Image.open(BytesIO(png)).convert("RGB")
    assert image.size == (720, 520)
    return len(image.getcolors(1 << 24) or [])


@pytest.mark.parametrize("case", FIXTURE["contours"], ids=lambda case: case["definition"]["expression"])
def test_contours_match_typescript(case: dict) -> None:
    levels = [curve["level"] for curve in case["curves"]]
    actual = sample_contours(case["definition"], case["resolution"], levels)
    for curve, expected in zip(actual.curves, case["curves"], strict=True):
        assert len(curve.segments) == expected["segments"]
        length = sum(hypot(u - x, v - y) for x, y, u, v in curve.segments)
        assert length == pytest.approx(expected["length"], abs=1e-6)


@pytest.mark.parametrize("case", FIXTURE["surfaces"], ids=lambda case: case["definition"]["expression"])
def test_surfaces_match_typescript(case: dict) -> None:
    actual = sample_surface(case["definition"], case["resolution"])
    assert len(actual.quads) == case["cells"]
    assert len(actual.quads) + actual.skipped_cells == (case["resolution"] - 1) ** 2
    assert actual.min_z == pytest.approx(case["minZ"], abs=1e-9)
    assert actual.max_z == pytest.approx(case["maxZ"], abs=1e-9)


@pytest.mark.parametrize("levels", [[], [1, 1], [float("nan")], list(range(11))])
def test_invalid_levels(levels: list[float]) -> None:
    with pytest.raises(ValueError, match="invalid_levels"):
        sample_contours(definition("x"), 10, levels)


@pytest.mark.parametrize("resolution", [2, 129, 10.0, True])
def test_invalid_resolution(resolution: int) -> None:
    with pytest.raises(ValueError, match="invalid_resolution"):
        sample_contours(definition("x"), resolution, [0])
    with pytest.raises(ValueError, match="invalid_resolution"):
        sample_surface(definition("x"), resolution)


def test_surface_undefined_everywhere() -> None:
    with pytest.raises(ValueError, match="empty_surface"):
        sample_surface(definition("ln(-1)"), 10)


@pytest.mark.parametrize("expression", ["x^2-y^2", "1", "exp(300*x)", "1/x"])
def test_surface_and_contour_images(expression: str) -> None:
    case = definition(expression)
    assert colors(render_surface_png(sample_surface(case, 20), case, 200, 60)) > 50
    assert colors(render_contours_png(sample_contours(case, 20, [0, 1]), case)) > 5


@pytest.mark.parametrize(
    "solid",
    [
        {"kind": "sphere", "radius": 2},
        {"kind": "cylinder", "radius": 1, "height": 1000},
        {"kind": "cone", "radius": 1000, "height": 1},
        {"kind": "prism", "width": 1, "depth": 2, "height": 3},
    ],
)
def test_solid_images(solid: dict) -> None:
    assert colors(render_solid_png(solid)) > 5
