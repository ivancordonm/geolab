from io import BytesIO
from math import hypot, inf, sin

import pytest
from PIL import Image

from app.agent.models import GraphView
from app.agent.tools import graph_view_from_access_map
from app.geometry.curves import RenderBounds, curve_polylines
from app.geometry.function_expression import compile_function_expression
from app.geometry.models import FunctionValue
from app.geometry.rendering import render_graph_png, render_graph_svg, render_scene
from app.geometry.script import evaluate_script
from app.geometry.workspace import GeometryWorkspace

BOX = RenderBounds(-5, 5, -4, 4)


def graph_of(script: str) -> GraphView:
    document, _ = evaluate_script(script)
    return graph_view_from_access_map(GeometryWorkspace(document).graph_access_map())


def curves(script: str, name: str) -> list[list[tuple[float, float]]]:
    return render_scene(graph_of(script))["curves"][name]  # type: ignore[index]


def function(expression: str, box: RenderBounds = BOX) -> list[list[tuple[float, float]]]:
    return curve_polylines(FunctionValue(expression=expression), box)


@pytest.mark.parametrize(
    "script",
    [
        "c = Arc((0, 0), (1, 3), (4, 0))",
        "c = Ellipse(1, 2, 5, 3, 30)",
        "c = Hyperbola(0, 0, 2, 1, 0)",
        "c = Parabola(0, 0, 1, 90)",
        "c = Function(x^2)",
        "c = Function(x^2 + 100)",
    ],
)
def test_curves_are_drawn_in_svg_and_png(script: str) -> None:
    graph = graph_of(script)
    assert "<polyline" in render_graph_svg(graph)
    pixels = Image.open(BytesIO(render_graph_png(graph))).convert("RGB")
    colors = {color for _, color in pixels.getcolors(1 << 24) or []}
    assert (0x25, 0x63, 0xEB) in colors


def test_arc_goes_through_its_middle_point_and_not_the_other_way() -> None:
    [path] = curves("c = Arc((1, 0), (0, 1), (-1, 0))", "c")
    assert path[0] == pytest.approx((1, 0), abs=1e-9)
    assert path[-1] == pytest.approx((-1, 0), abs=1e-9)
    assert all(y >= -1e-9 for _, y in path)


def test_sampled_conics_satisfy_their_definition() -> None:
    [ellipse] = curves("c = Ellipse((-3, 0), (3, 0), (0, 4))", "c")
    assert all(hypot(x + 3, y) + hypot(x - 3, y) == pytest.approx(10) for x, y in ellipse)
    branches = curves("c = Hyperbola(0, 0, 3, 4, 0)", "c")
    assert len(branches) == 2
    inner = [point for branch in branches for point in branch[1:-1]]
    assert all(abs(hypot(x + 5, y) - hypot(x - 5, y)) == pytest.approx(6) for x, y in inner)
    [parabola] = curves("c = Parabola(1, 2, 1, 90)", "c")
    assert all((x - 1) ** 2 == pytest.approx(4 * (y - 2)) for x, y in parabola[1:-1])


@pytest.mark.parametrize(
    ("expression", "pieces"),
    [("sin(x)", 1), ("1/x", 2), ("1/x^2", 2), ("tan(x)", 4), ("floor(x)", 10), ("100*x", 1)],
)
def test_functions_break_only_at_discontinuities(expression: str, pieces: int) -> None:
    box = RenderBounds(-4.9, 4.7, -6, 6)
    assert len(function(expression, box)) == pieces


def test_function_reaches_its_domain_edges() -> None:
    [path] = function("sqrt(4 - x^2)")
    assert path[0][0] == pytest.approx(-2, abs=1e-3)
    assert path[-1][0] == pytest.approx(2, abs=1e-3)


def test_curves_stay_inside_the_view() -> None:
    for path in function("x^3") + function("exp(x)"):
        assert all(-5 <= x <= 5 and -4 - 1e-9 <= y <= 4 + 1e-9 for x, y in path)


def test_hidden_and_undefined_functions_do_not_fail() -> None:
    assert function("log(-1 - x^2)") == []
    assert "<svg" in render_graph_svg(graph_of("c = Function(log(-1 - x^2))"))


@pytest.mark.parametrize(
    ("expression", "x", "expected"),
    [
        ("2x + 1", 3, 7),
        ("sin(x)^2", 1, sin(1) ** 2),
        ("exp(x) + e", 0, 3.718281828459045),
        ("abs(x) + sign(x) + ceil(x)", -1.5, -0.5),
        ("cot(x) + sec(x) + csc(x)", 1, 3.6813034),
        ("sqrt(x)", -1, None),
        ("x^(1/3)", -8, None),
        ("1/x", 0, None),
        ("exp(x)", 1e6, None),
        ("x", inf, None),
    ],
)
def test_compiled_functions(expression: str, x: float, expected: float | None) -> None:
    value = compile_function_expression(expression)(x)
    assert value == (None if expected is None else pytest.approx(expected))


def test_measures_and_sliders_are_listed() -> None:
    svg = render_graph_svg(
        graph_of("A = Point(4, 0)\nd = Distance((0, 0), A)\na = Angle(A, (0, 0), (0, 3))\nk = Slider(0, 5, 2, 1)")
    )
    assert ">d = 4<" in svg
    assert ">a = 90°<" in svg
    assert ">k = 2<" in svg
