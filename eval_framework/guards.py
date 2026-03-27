from __future__ import annotations

from dataclasses import dataclass


class GuardDslError(ValueError):
    pass


PREDICATE_CATALOG: set[str] = {
    "redline_ok",
    "non_regression",
    "winner_exists",
    "needs_direction_decision",
}


@dataclass(slots=True)
class GuardExpression:
    source: str
    rpn_tokens: list[str]


_OPERATORS: dict[str, tuple[int, str]] = {
    "!": (3, "right"),
    "&&": (2, "left"),
    "||": (1, "left"),
}


def _tokenize(expr: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    while i < len(expr):
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if ch in "()":
            tokens.append(ch)
            i += 1
            continue
        if expr[i : i + 2] in ("&&", "||"):
            tokens.append(expr[i : i + 2])
            i += 2
            continue
        if ch == "!":
            tokens.append(ch)
            i += 1
            continue
        start = i
        while i < len(expr) and (expr[i].isalnum() or expr[i] == "_"):
            i += 1
        if start == i:
            raise GuardDslError(f"Invalid token near position {i}: {expr[i:i+10]!r}")
        tokens.append(expr[start:i])
    return tokens


def compile_guard(expr: str) -> GuardExpression:
    output: list[str] = []
    stack: list[str] = []
    for token in _tokenize(expr):
        if token == "(":
            stack.append(token)
            continue
        if token == ")":
            while stack and stack[-1] != "(":
                output.append(stack.pop())
            if not stack:
                raise GuardDslError("Mismatched parenthesis: missing '('")
            stack.pop()
            continue
        if token in _OPERATORS:
            prec, assoc = _OPERATORS[token]
            while stack and stack[-1] in _OPERATORS:
                top_prec, _ = _OPERATORS[stack[-1]]
                if (assoc == "left" and prec <= top_prec) or (
                    assoc == "right" and prec < top_prec
                ):
                    output.append(stack.pop())
                else:
                    break
            stack.append(token)
            continue
        output.append(token)

    while stack:
        op = stack.pop()
        if op in ("(", ")"):
            raise GuardDslError("Mismatched parenthesis in expression")
        output.append(op)

    return GuardExpression(source=expr, rpn_tokens=output)


def evaluate_guard(compiled: GuardExpression, predicates: dict[str, bool]) -> bool:
    stack: list[bool] = []
    for token in compiled.rpn_tokens:
        if token == "!":
            if not stack:
                raise GuardDslError(f"Invalid unary operation in {compiled.source!r}")
            stack.append(not stack.pop())
            continue
        if token in ("&&", "||"):
            if len(stack) < 2:
                raise GuardDslError(f"Invalid binary operation in {compiled.source!r}")
            rhs = stack.pop()
            lhs = stack.pop()
            stack.append(lhs and rhs if token == "&&" else lhs or rhs)
            continue
        if token not in predicates:
            raise GuardDslError(f"Unknown predicate {token!r} in {compiled.source!r}")
        stack.append(bool(predicates[token]))
    if len(stack) != 1:
        raise GuardDslError(f"Invalid guard expression: {compiled.source!r}")
    return stack[0]
