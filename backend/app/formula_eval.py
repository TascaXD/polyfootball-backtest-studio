"""Indicadores causais: aritmética AST restrita e janelas de snapshots exatos."""

import ast
import math
import operator
import re
from collections.abc import Mapping
from functools import lru_cache
from numbers import Real

_TEAM_FIELDS = ("score", "red", "att", "datt", "shots", "sot", "corners", "cross", "xg", "poss")
_STATIC_FIELDS = frozenset(
    {
        "close_odd_home",
        "close_odd_draw",
        "close_odd_away",
        "close_ou25_over",
        "close_ou25_under",
        "close_goal_line",
        "home_win_prob_pre",
        "prelive_odd_home",
    }
)
_FIELDS = _STATIC_FIELDS | frozenset(
    {
        "minute",
        "score_total",
        "red_total",
        "odd_decimal",
        "liquidity",
        "volume_contracts",
        "has_live_stats",
        *(f"{field}_{side}" for field in _TEAM_FIELDS for side in ("h", "a")),
        *(f"{prefix}_{field}" for field in _TEAM_FIELDS for prefix in ("fav", "dog", "diff")),
    }
)
_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {"min": min, "max": max, "abs": abs}
_DELTA_SHORTHAND = re.compile(r"delta_(\d{1,3})m")


def _number(value):
    if not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


@lru_cache(maxsize=512)
def _parse(expression):
    if not isinstance(expression, str) or len(expression) > 2000:
        raise ValueError("Expressão inválida ou muito longa")
    try:
        tree = ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError) as error:
        raise ValueError("Expressão inválida") from error
    if sum(1 for _ in ast.walk(tree)) > 160:
        raise ValueError("Expressão muito complexa")
    return tree


def _delta_arguments(node):
    if not isinstance(node.func, ast.Name) or node.keywords:
        raise ValueError("Função inválida")
    if node.func.id == "delta":
        if (
            len(node.args) != 2
            or not isinstance(node.args[1], ast.Constant)
            or type(node.args[1].value) is not int
        ):
            raise ValueError("delta exige campo e janela inteira positiva")
        name, minutes = node.args[0], node.args[1].value
    else:
        shorthand = _DELTA_SHORTHAND.fullmatch(node.func.id)
        if not shorthand or len(node.args) != 1:
            raise ValueError("Função desconhecida")
        name, minutes = node.args[0], int(shorthand[1])
    if not isinstance(name, ast.Name) or not 1 <= minutes <= 120:
        raise ValueError("delta exige campo e janela entre 1 e 120 minutos")
    return name.id, minutes


def _dependencies(node):
    """Valida estrutura inteira e retorna os nomes que precisam ser resolvidos."""
    if isinstance(node, ast.Constant):
        if type(node.value) not in (int, float) or _number(node.value) is None:
            raise ValueError("Constante numérica inválida")
        return set()
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        return _dependencies(node.left) | _dependencies(node.right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _dependencies(node.operand)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        name = node.func.id
        if name in _FUNCTIONS:
            if not node.args or (name == "abs" and len(node.args) != 1):
                raise ValueError("Quantidade de argumentos inválida")
            return set().union(*map(_dependencies, node.args))
        return {_delta_arguments(node)[0]}
    raise ValueError("Operação não permitida")


def _indicator_trees(expression, indicators):
    if indicators is None:
        indicators = {}
    elif not isinstance(indicators, Mapping):
        entries = list(indicators)
        indicators = {item["id"]: item["expression"] for item in entries}
        if len(indicators) != len(entries):
            raise ValueError("IDs de indicadores duplicados")
    if len(indicators) > 100:
        raise ValueError("Muitos indicadores")
    for name in indicators:
        if (
            not isinstance(name, str)
            or not name.isidentifier()
            or name in _FIELDS
            or name.startswith("__")
            or name in _FUNCTIONS
            or name == "delta"
            or _DELTA_SHORTHAND.fullmatch(name)
        ):
            raise ValueError(f"ID de indicador inválido: {name}")

    if not isinstance(expression, str):
        raise TypeError("Expressão inválida")
    root = _parse(expression)
    trees = {}
    visiting = set()

    def check(tree):
        for name in _dependencies(tree):
            if name in _FIELDS or name in trees:
                continue
            if name not in indicators:
                raise ValueError(f"Variável desconhecida: {name}")
            if name in visiting or len(visiting) >= 16:
                raise ValueError("Dependência circular ou profunda entre indicadores")
            visiting.add(name)
            if not isinstance(indicators[name], str):
                raise TypeError(f"Expressão inválida: {name}")
            parsed = _parse(indicators[name])
            check(parsed)
            visiting.remove(name)
            trees[name] = parsed

    check(root)
    return root, trees


def validate(expression, indicators=None):
    """Valida fórmula e indicadores alcançáveis, sem consultar dados de partida."""
    _indicator_trees(expression, indicators)


def dependencies(expression, indicators=None):
    """Campos de origem e janelas exigidos pela expressão, incluindo indicadores."""
    root, trees = _indicator_trees(expression, indicators)
    fields, windows = set(), set()

    def visit(node):
        if isinstance(node, ast.Name):
            if node.id in trees:
                visit(trees[node.id])
            else:
                fields.add(node.id)
        elif isinstance(node, ast.BinOp):
            visit(node.left)
            visit(node.right)
        elif isinstance(node, ast.UnaryOp):
            visit(node.operand)
        elif isinstance(node, ast.Call):
            if node.func.id in _FUNCTIONS:
                for argument in node.args:
                    visit(argument)
            else:
                field, minutes = _delta_arguments(node)
                windows.add(minutes)
                visit(ast.Name(id=field))

    visit(root)
    return {'fields': sorted(fields), 'history_minutes': sorted(windows)}


def _field_value(name, row):
    if name in ("score_total", "red_total"):
        field = name.removesuffix("_total")
        home, away = (_number(row.get(f"{field}_{side}")) for side in ("h", "a"))
        if home is not None and away is not None:
            return _number(home + away)
    prefix, _, field = name.partition("_")
    if prefix in ("fav", "dog", "diff") and field in _TEAM_FIELDS:
        favorite_side = row.get("favorite_side")
        if favorite_side not in ("HOME", "AWAY"):
            return None
        fav = _field_value(f"{field}_{'h' if favorite_side == 'HOME' else 'a'}", row)
        dog = _field_value(f"{field}_{'a' if favorite_side == 'HOME' else 'h'}", row)
        if prefix == "fav":
            return fav
        if prefix == "dog":
            return dog
        return _number(fav - dog) if fav is not None and dog is not None else None
    if name in row:
        return _number(row[name])
    if name == "poss_a":
        home = _number(row.get("poss_h"))
        return 100 - home if home is not None and 0 <= home <= 100 else None
    return None


def evaluate(expression, row, history=None, indicators=None):
    """Avalia fórmula; dados ausentes e divisão por zero retornam None.

    history mapeia minuto inteiro para snapshot da mesma partida. Janela exige o
    minuto exato, nunca interpola nem utiliza dados posteriores. diff é fav - dog.
    """
    root, trees = _indicator_trees(expression, indicators)
    history = history if history is not None else {}
    cache = {}

    def resolve(name, snapshot):
        if name not in trees:
            return _field_value(name, snapshot)
        key = (id(snapshot), name)
        if key not in cache:
            # Cache restrito à avaliação atual e ao próprio objeto de snapshot.
            cache[key] = run(trees[name], snapshot)
        return cache[key]

    historical_rows = {}

    def earlier(snapshot, minutes):
        minute = _number(snapshot.get("minute"))
        if minute is None or not minute.is_integer() or minute < minutes:
            return None
        target = int(minute) - minutes
        if target not in historical_rows:
            source = history.get(target)
            if source is None:
                return None
            reported_minute = _number(source.get("minute", target))
            if reported_minute != target:
                return None
            static = {
                field: row[field] for field in _STATIC_FIELDS | {"favorite_side"} if field in row
            }
            historical_rows[target] = {**static, **source, "minute": target}
        return historical_rows[target]

    def run(node, snapshot):
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.Name):
            return resolve(node.id, snapshot)
        if isinstance(node, ast.BinOp):
            left, right = run(node.left, snapshot), run(node.right, snapshot)
            if left is None or right is None or (isinstance(node.op, ast.Div) and right == 0):
                return None
            return _number(_OPERATORS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp):
            operand = run(node.operand, snapshot)
            return None if operand is None else _number(_UNARY[type(node.op)](operand))
        name = node.func.id
        if name in _FUNCTIONS:
            arguments = [run(arg, snapshot) for arg in node.args]
            if any(arg is None for arg in arguments):
                return None
            return _number(abs(arguments[0]) if name == "abs" else _FUNCTIONS[name](arguments))
        field, minutes = _delta_arguments(node)
        previous = earlier(snapshot, minutes)
        if previous is None:
            return None
        current_value, old_value = resolve(field, snapshot), resolve(field, previous)
        if current_value is None or old_value is None:
            return None
        return _number(current_value - old_value)

    return run(root, row)
