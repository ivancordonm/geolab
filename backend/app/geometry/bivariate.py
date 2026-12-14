"""Bounded real-valued expressions for version 1 bivariate definitions."""

import math
import operator
import re
from collections.abc import Callable

_FUNCTIONS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "exp": math.exp,
    "ln": math.log,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
}
_CONSTANTS = {"pi": math.pi, "e": math.e}
_RESERVED = {"x", "y", *_FUNCTIONS, *_CONSTANTS}
_OPERATORS = {
    "+": (1, operator.add),
    "-": (1, operator.sub),
    "*": (2, operator.mul),
    "/": (2, operator.truediv),
    "^": (4, math.pow),
}
_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+|[a-z][a-z0-9_]*|[()+*/^-]|[ \t\r\n]+")
_Node = Callable[[float, float], float]


def _number(value: object) -> float:
    if type(value) in (float, int):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError("invalid_definition")


def _bounds(pair: object) -> tuple[float, float]:
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError("invalid_definition")
    lo, hi = map(_number, pair)
    if lo >= hi or not math.isfinite(hi - lo):
        raise ValueError("invalid_definition")
    return lo, hi


def _tokens(source: str) -> list[str]:
    if len(source) > 512:
        raise ValueError("complexity_limit")
    tokens = []
    pos = 0
    while pos < len(source):
        match = _TOKEN.match(source, pos)
        if not match:
            raise ValueError("invalid_expression")
        pos = match.end()
        if not match[0].isspace():
            tokens.append(match[0])
            if len(tokens) > 128:
                raise ValueError("complexity_limit")
    return tokens


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ArithmeticError
    return value


def _binary(left: _Node, operation: Callable, right: _Node) -> _Node:
    return lambda x, y: _finite(operation(left(x, y), right(x, y)))


def _parse(source: str, constants: dict[str, float]) -> _Node:
    tokens = iter(_tokens(source))
    current = next(tokens, "")

    def advance() -> str:
        nonlocal current
        token = current
        current = next(tokens, "")
        return token

    def expression(minimum: int = 0) -> _Node:
        node = primary()
        while current in _OPERATORS:
            precedence, operation = _OPERATORS[current]
            if precedence < minimum:
                break
            # Only powers associate to the right, and bind tighter than unary signs.
            op = advance()
            right = expression(precedence if op == "^" else precedence + 1)
            node = _binary(node, operation, right)
        return node

    def primary() -> _Node:
        token = advance()
        if token in ("+", "-"):
            operand = expression(3)
            return operand if token == "+" else lambda x, y: -operand(x, y)
        if token == "(" or token in _FUNCTIONS:
            if token != "(" and advance() != "(":
                raise ValueError("invalid_expression")
            arg = expression()
            if advance() != ")":
                raise ValueError("invalid_expression")
            if token == "(":
                return arg
            function = _FUNCTIONS[token]
            return lambda x, y: _finite(function(arg(x, y)))
        if token == "x":
            return lambda x, y: x
        if token == "y":
            return lambda x, y: y
        if token in constants:
            value = constants[token]
        elif token and (token[0].isdigit() or token.startswith(".")):
            value = float(token)
            if not math.isfinite(value):
                raise ValueError("invalid_expression")
        else:
            raise ValueError("invalid_expression")
        return lambda x, y: value

    result = expression()
    if current:
        raise ValueError("invalid_expression")
    return result


def compile_bivariate(definition: object) -> Callable[[float, float], float | None]:
    """Validate and snapshot a JSON definition; undefined samples return None."""
    if not isinstance(definition, dict) or set(definition) != {
        "version",
        "domain",
        "expression",
        "parameters",
    }:
        raise ValueError("invalid_definition")
    domain = definition["domain"]
    parameters = definition["parameters"]
    source = definition["expression"]
    if (
        _number(definition["version"]) != 1
        or not isinstance(domain, dict)
        or set(domain) != {"x", "y"}
        or not isinstance(parameters, dict)
        or len(parameters) > 16
        or not isinstance(source, str)
    ):
        raise ValueError("invalid_definition")
    xmin, xmax = _bounds(domain["x"])
    ymin, ymax = _bounds(domain["y"])
    constants = _CONSTANTS.copy()
    for name, value in parameters.items():
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name)
            or name in _RESERVED
        ):
            raise ValueError("invalid_definition")
        constants[name] = _number(value)
    evaluate = _parse(source, constants)

    def sample(x: float, y: float) -> float | None:
        try:
            x, y = _number(x), _number(y)
            if xmin <= x <= xmax and ymin <= y <= ymax:
                return evaluate(x, y)
        except (ArithmeticError, ValueError):
            return None
        return None

    return sample


def sample_count(nx: int, ny: int) -> int:
    """Return the number of grid samples, rejecting invalid or excessive grids."""
    for size in (nx, ny):
        if type(size) not in (int, float) or not 2 <= size <= 1024 or int(size) != size:
            raise ValueError("invalid_resolution")
    count = int(nx * ny)
    if count > 65536:
        raise ValueError("invalid_resolution")
    return count
