import json
from pathlib import Path

import pytest

from app.geometry.bivariate import compile_bivariate, sample_count

CASES = json.loads((Path(__file__).parents[2] / "shared/fixtures/functions/bivariate.json").read_text())


@pytest.mark.parametrize("expression,x,y,expected", CASES["values"])
def test_values(expression, x, y, expected):
    actual = compile_bivariate(dict(CASES["base"], expression=expression))(x, y)
    if expected is None:
        assert actual is None
    else:
        assert actual == pytest.approx(expected, abs=1e-9, rel=1e-9)


@pytest.mark.parametrize("expression", CASES["invalidExpressions"])
def test_syntax(expression):
    with pytest.raises(ValueError, match="invalid_expression"):
        compile_bivariate(dict(CASES["base"], expression=expression))


@pytest.mark.parametrize("patch", CASES["invalidDefinitions"])
def test_contract(patch):
    with pytest.raises(ValueError, match="invalid_definition"):
        compile_bivariate(CASES["base"] | patch)


@pytest.mark.parametrize("expression", [" " * 512 + "x", "-" * 128 + "x"])
def test_complexity(expression):
    with pytest.raises(ValueError, match="complexity_limit"):
        compile_bivariate(dict(CASES["base"], expression=expression))


def test_snapshot_and_finite_inputs():
    definition = json.loads(json.dumps(CASES["base"]))
    evaluate = compile_bivariate(definition)
    definition["parameters"]["a"] = 10
    definition["domain"]["x"][1] = 0
    assert evaluate(1, 0) == 2
    assert evaluate(float("nan"), 0) is None
    with pytest.raises(ValueError, match="invalid_definition"):
        compile_bivariate(dict(definition, parameters={"a": float("inf")}))


def test_grid_limits():
    assert sample_count(256, 256) == 65536
    for nx, ny in [(1, 2), (257, 256), (2, 1025), (2.5, 3), (float("nan"), 4)]:
        with pytest.raises(ValueError, match="invalid_resolution"):
            sample_count(nx, ny)
