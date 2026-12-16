"""Which XPath 1.0 expressions mean the same thing under XPath 2.0.

ACAL's XPath profile supports XPath 2.0, 3.0 and 3.1, not 1.0. XPath 2.0 was designed to be
largely backwards compatible. Of the incompatibilities it lists (XPath 2.0, Appendix I), those
that bear on a location path come from its type system (numeric and Boolean conversions,
arithmetic, function results, comparisons with numbers, typed node values) or from its static
context (a default element namespace). The subset accepted here is built only
from steps, name and node-type tests, positional predicates, and existence or string-literal
equality tests, and it selects the same nodes under both versions given these preconditions:

- the Content is untyped (not schema-validated). Neither XACML nor ACAL's XPath profile types
  it, so this is an assumption, stated in each conversion note; on typed Content a string test
  may compare typed values differently;
- the same tree, context node and namespace bindings, with no default element namespace
  (XACML 3.0 gave unprefixed names none, and the converter carries none);
- codepoint string comparison, the default collation of both;
- a positional predicate written in ASCII digits and within 1 .. 2**53 - 1, where XPath 1.0's
  double and XPath 2.0's integer agree.

`difference(expression)` returns None for an expression in that subset, and otherwise a short
description of the first construct outside it. The reader converts the first kind and refuses
the second: a conversion must yield a conforming policy that means what the source meant, or
fail.
"""
from __future__ import annotations

import re

_AXES = {"child", "attribute", "descendant", "descendant-or-self", "self", "parent"}
_NODE_TYPES = {"text", "node", "comment"}

_TOKEN = re.compile(r"""
    \s*(?:
      (?P<literal>"[^"]*"|'[^']*')
    | (?P<number>[0-9]+(?:\.[0-9]*)?|\.[0-9]+)
    | (?P<op>//|::|!=|<=|>=|\.\.|[/\[\]()@,|=<>.*:+\-])
    | (?P<name>[A-Za-z_][\w.\-]*)
    | (?P<other>\S)
    )""", re.X)


def _tokens(expression: str) -> list[tuple[str, str]]:
    out = []
    pos = 0
    while pos < len(expression):
        m = _TOKEN.match(expression, pos)
        if not m or m.end() == pos:
            break
        pos = m.end()
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
    return out


class _Outside(Exception):
    """The expression uses something outside the subset."""


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.tokens = tokens
        self.i = 0

    def peek(self, offset: int = 0) -> tuple[str, str] | None:
        j = self.i + offset
        return self.tokens[j] if j < len(self.tokens) else None

    def next(self) -> tuple[str, str]:
        token = self.peek()
        if token is None:
            raise _Outside("an incomplete expression")
        self.i += 1
        return token

    def expect(self, value: str) -> None:
        kind, text = self.next()
        if text != value:
            raise _Outside(f"{text!r} where {value!r} was expected")

    def at(self, value: str) -> bool:
        token = self.peek()
        return token is not None and token[1] == value

    # Path := ('/' | '//')? Step (('/' | '//') Step)*   |   '/'
    def path(self) -> None:
        if self.at("/") or self.at("//"):
            lead = self.next()[1]
            if lead == "/" and (self.peek() is None or self.at("]") or self.peek()[1] in ("=", "!=")):
                return  # the root node alone
        self.step()
        while self.at("/") or self.at("//"):
            self.next()
            self.step()

    def step(self) -> None:
        if self.at(".") or self.at(".."):
            self.next()
            return
        if self.at("@"):
            self.next()
        elif self.peek(1) is not None and self.peek(1)[1] == "::":
            axis = self.next()[1]
            if axis not in _AXES:
                raise _Outside(f"the {axis} axis")
            self.next()
        self.node_test()
        while self.at("["):
            self.predicate()

    def node_test(self) -> None:
        kind, text = self.next()
        if text == "*":
            return
        if kind != "name":
            raise _Outside(f"{text!r}")
        if self.at("("):
            if text not in _NODE_TYPES:
                raise _Outside(f"the function {text}()")
            self.next()
            self.expect(")")
            return
        if self.at(":") and self.peek(1) is not None and self.peek(1)[1] != ":":
            self.next()
            kind2, text2 = self.next()
            if text2 != "*" and kind2 != "name":
                raise _Outside(f"{text2!r}")

    def predicate(self) -> None:
        self.expect("[")
        kind, text = self.peek() or ("", "")
        if kind == "number" and self.peek(1) is not None and self.peek(1)[1] == "]":
            # XPath 1.0 reads the literal as a double, XPath 2.0 as an exact integer; they agree
            # up to 2**53 - 1. ASCII digits only: Python's isdigit admits others.
            if not (text.isascii() and text.isdigit()) or not 1 <= int(text) <= 2**53 - 1:
                raise _Outside(f"the positional predicate [{text}]")
            self.next()
        else:
            self.boolean()
        self.expect("]")

    def boolean(self) -> None:
        self.test()
        while self.peek() is not None and self.peek()[1] in ("and", "or"):
            self.next()
            self.test()

    # test := path | path ('=' | '!=') literal | literal ('=' | '!=') path
    def test(self) -> None:
        kind, text = self.peek() or ("", "")
        if kind == "literal":
            self.next()
            self.comparison_operator()
            self.path()
            return
        if kind == "number":
            raise _Outside(f"the number {text} in a test")
        self.path()
        if self.peek() is not None and self.peek()[1] in ("=", "!=", "<", "<=", ">", ">="):
            self.comparison_operator()
            kind, text = self.next()
            if kind != "literal":
                raise _Outside(f"a comparison with {text!r} (only string literals compare alike)")

    def comparison_operator(self) -> None:
        _, text = self.next()
        if text not in ("=", "!="):
            raise _Outside(f"the comparison {text!r}")


def difference(expression: str) -> str | None:
    """None if *expression* means the same under XPath 2.0; else what may not."""
    tokens = _tokens(expression)
    other = next((text for kind, text in tokens if kind == "other"), None)
    if other is not None or not tokens:
        return f"{other!r}, which is not XPath syntax" if other else "an empty expression"
    parser = _Parser(tokens)
    try:
        parser.path()
        if parser.peek() is not None:
            raise _Outside(f"{parser.peek()[1]!r}")
    except _Outside as exc:
        return str(exc)
    return None
