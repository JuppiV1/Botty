"""
Safe calculator for the ``calc`` command, built on :mod:`ast` (replaces the old ``sly`` lexer/parser).

Supports + - * / // % ** (``^`` is translated to ``**`` like on a calculator), unary +/-, brackets, variable assignment,
multiline statements, constants (pi, tau, e, inf, nan) and round/sin/cos/tan/sqrt/abs/factorial.
Nothing is ever passed to eval()/exec().
"""
import ast
import math
import operator

from .exceptions import Overflow, ParsingError, Reserved, UndefinedVariable

CONSTANTS = {"pi": math.pi, "tau": math.tau, "e": math.e, "inf": math.inf, "nan": math.nan}
FUNCTIONS = {
    "round": round, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "sqrt": math.sqrt, "abs": abs, "factorial": math.factorial,
}
BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow
}
UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
MAX_EXPONENT = 10_000
MAX_FACTORIAL = 3_000
MAX_BITS = 100_000


class Evaluator:
    def __init__(self) -> None:
        self.variables: dict[str, float | int] = {}

    def run(self, source: str) -> list:
        try:
            tree = ast.parse(source.replace("×", "*").replace("÷", "/").replace("^", "**"), mode="exec")
        except SyntaxError as e:
            raise ParsingError(e.text[e.offset - 1] if e.text and e.offset else "?") from None
        results = []
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                name = stmt.targets[0].id
                if name in CONSTANTS or name in FUNCTIONS:
                    raise Reserved()
                self.variables[name] = value = self._eval(stmt.value)
                results.append(value)
            elif isinstance(stmt, ast.Expr):
                results.append(self._eval(stmt.value))
            else:
                raise ParsingError(type(stmt).__name__)
        return results

    def _eval(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in CONSTANTS:
                return CONSTANTS[node.id]
            if node.id in self.variables:
                return self.variables[node.id]
            raise UndefinedVariable(node.id)
        if isinstance(node, ast.UnaryOp) and type(node.op) in UNARYOPS:
            return UNARYOPS[type(node.op)](self._eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in BINOPS:
            left, right = self._eval(node.left), self._eval(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > MAX_EXPONENT or (isinstance(left, int) and abs(left).bit_length() * abs(right) > MAX_BITS):
                    raise Overflow()
            return BINOPS[type(node.op)](left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
            args = [self._eval(a) for a in node.args]
            if node.func.id == "factorial" and args and args[0] > MAX_FACTORIAL:
                raise Overflow()
            return FUNCTIONS[node.func.id](*args)
        raise ParsingError(type(node).__name__)
