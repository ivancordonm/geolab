"""Validation helpers for real-valued y = f(x) expressions."""

from __future__ import annotations

import math
import re
from collections.abc import Callable

from sympy import E, Float, Integer, Symbol, pi
from sympy.core.expr import Expr
from sympy.functions import (
    Abs,
    acos,
    acosh,
    asin,
    asinh,
    atan,
    atanh,
    ceiling,
    cos,
    cosh,
    cot,
    csc,
    exp,
    floor,
    log,
    sec,
    sign,
    sin,
    sinh,
    sqrt,
    tan,
    tanh,
)
from sympy.printing import sstr
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

_ALLOWED_SOURCE = re.compile(r"^[0-9a-zA-Z_+\-*/^().,\s=]+$")
_TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)
_X = Symbol("x", real=True)
_ALLOWED_NAMES = {
    "x": _X,
    "e": E,
    "E": E,
    "pi": pi,
    "sin": sin,
    "cos": cos,
    "tan": tan,
    "cot": cot,
    "sec": sec,
    "csc": csc,
    "asin": asin,
    "acos": acos,
    "atan": atan,
    "sinh": sinh,
    "cosh": cosh,
    "tanh": tanh,
    "asinh": asinh,
    "acosh": acosh,
    "atanh": atanh,
    "exp": exp,
    "log": log,
    "ln": log,
    "sqrt": sqrt,
    "abs": Abs,
    "Abs": Abs,
    "floor": floor,
    "ceil": ceiling,
    "ceiling": ceiling,
    "sign": sign,
}
_SAFE_GLOBALS = {"Integer": Integer, "Float": Float, "Symbol": Symbol}


class FunctionExpressionError(ValueError):
    """Raised when a function expression uses unsupported syntax."""


_REAL_FUNCTIONS: dict[str, Callable[[float], float]] = {
    "Abs": abs,
    "acos": math.acos,
    "acosh": math.acosh,
    "asin": math.asin,
    "asinh": math.asinh,
    "atan": math.atan,
    "atanh": math.atanh,
    "ceiling": math.ceil,
    "cos": math.cos,
    "cosh": math.cosh,
    "cot": lambda value: 1 / math.tan(value),
    "csc": lambda value: 1 / math.sin(value),
    "exp": math.exp,
    "floor": math.floor,
    "log": math.log,
    "sec": lambda value: 1 / math.cos(value),
    "sign": lambda value: (value > 0) - (value < 0),
    "sin": math.sin,
    "sinh": math.sinh,
    "tan": math.tan,
    "tanh": math.tanh,
}


def normalize_function_expression(raw: str) -> str:
    return sstr(_parse_function_expression(raw)).replace("**", "^")


def compile_function_expression(raw: str) -> Callable[[float], float | None]:
    """Compile a validated expression; undefined or non-real samples return None."""

    evaluate = _compile(_parse_function_expression(raw))

    def sample(x: float) -> float | None:
        try:
            value = evaluate(x)
            return float(value) if math.isfinite(value) else None
        except (ArithmeticError, TypeError, ValueError):  # TypeError: complex power.
            return None

    return sample


def _compile(node: Expr) -> Callable[[float], float]:
    """Turn a parsed tree into closures over `math`, without generating code."""

    if node == _X:
        return lambda x: x
    if not node.args:
        try:
            constant = float(node)
        except (ArithmeticError, TypeError, ValueError):
            constant = math.nan
        return lambda x: constant
    args = [_compile(arg) for arg in node.args]
    if node.is_Add:
        return lambda x: math.fsum(arg(x) for arg in args)
    if node.is_Mul:
        return lambda x: math.prod(arg(x) for arg in args)
    if node.is_Pow:
        base, exponent = args
        return lambda x: base(x) ** exponent(x)
    function = _REAL_FUNCTIONS.get(node.func.__name__)
    if function is None or len(args) != 1:
        raise FunctionExpressionError(f"Unsupported function '{node.func.__name__}'")
    return lambda x: function(args[0](x))


def _parse_function_expression(raw: str) -> Expr:
    trimmed = raw.strip()
    if not trimmed:
        raise FunctionExpressionError("The function expression cannot be empty")
    if not _ALLOWED_SOURCE.fullmatch(trimmed):
        raise FunctionExpressionError("The expression contains unsupported characters")

    expression = re.sub(r"^\s*y\s*=\s*", "", trimmed, flags=re.IGNORECASE)
    if not expression:
        raise FunctionExpressionError("Write an expression for y, for example y = sin(x)")

    try:
        parsed = parse_expr(
            expression,
            local_dict=_ALLOWED_NAMES,
            global_dict=_SAFE_GLOBALS,
            transformations=_TRANSFORMATIONS,
            evaluate=True,
        )
    except Exception as exc:
        raise FunctionExpressionError("Invalid real function expression") from exc

    if not isinstance(parsed, Expr):
        raise FunctionExpressionError("Invalid real function expression")

    free_symbols = parsed.free_symbols
    if free_symbols - {_X}:
        raise FunctionExpressionError("Only the real variable x is supported")

    return parsed
