"""Block names that Unicode retired, in the regular expressions of XACML 1.0 to 3.0 and ALFA.

Their regular expressions are XML Schema 1.0's, whose block names come from Unicode 3.1. Three
of those names no longer exist (XSD 1.1 Part 2 lists them as superseded):

=========================  =========================================  ===========================
Unicode 3.1 name           Ranges (XSD 1.1)                           Written in ACAL as
=========================  =========================================  ===========================
Greek                      0370..03FF                                 IsGreekandCoptic
CombiningMarksforSymbols   20D0..20FF                                 IsCombiningDiacriticalMarksforSymbols
PrivateUse                 E000..F8FF, F0000..FFFFD, 100000..10FFFD   IsPrivateUseArea and the two
                                                                      supplementary ranges, as
                                                                      literal characters
=========================  =========================================  ===========================

ACAL uses one Unicode version, in which these names are undefined, so ``\\p{IsGreek}`` in a
converted policy is an invalid expression (XF 3.1 5.6.1.5). The readers rewrite each one to the
same set of characters in current names: a content change, reported and refused under --strict.
The two supplementary private use blocks of later Unicode run to FFFFF and 10FFFF, which the
Unicode 3.1 block did not hold, so they are written as ranges, not escapes. A ``\\P{IsPrivateUse}``
inside a character class cannot be written that way and is refused.

Only a pattern the policy writes as a literal can be rewritten: the second argument of a
``*-regexp-match`` function, a literal in the bag a higher-order function applies one to, or the
literal a variable referenced there is defined as. Any other string literal that still names one
of these blocks is kept, with a conversion note: its use is not known. Other block names whose ranges Unicode later extended keep their names: XSD 1.0 left the
Unicode version open ("the grouping of code points into blocks might be updated").
"""
from __future__ import annotations

from typing import Any, Callable

_ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"
_HIGHER_ORDER = frozenset({"any-of", "all-of", "any-of-any", "all-of-any", "any-of-all",
                           "all-of-all", "map"})

_RENAMED = {"Greek": "GreekandCoptic",
            "CombiningMarksforSymbols": "CombiningDiacriticalMarksforSymbols"}
# The Unicode 3.1 PrivateUse block, as items of a character class.
_PRIVATE_USE_ITEMS = "\\p{IsPrivateUseArea}\U000F0000-\U000FFFFD\U00100000-\U0010FFFD"


class SupersededBlockError(ValueError):
    """A superseded block name in a form that cannot be rewritten exactly."""


def rewrite_pattern(pattern: str) -> str:
    """*pattern* with every superseded block escape written in current names."""
    out: list[str] = []
    depth = 0  # character class nesting (a subtraction opens a nested class)
    i, n = 0, len(pattern)
    while i < n:
        c = pattern[i]
        if c == "\\":
            kind = pattern[i + 1: i + 2]
            if kind in ("p", "P") and pattern[i + 2: i + 3] == "{":
                end = pattern.find("}", i + 3)
                name = pattern[i + 3: end] if end != -1 else ""
                if name.startswith("Is") and (name[2:] in _RENAMED or name[2:] == "PrivateUse"):
                    out.append(_replacement(kind, name[2:], depth > 0, pattern))
                    i = end + 1
                    continue
            out.append(pattern[i: i + 2])
            i += 2
            continue
        if c == "[":
            depth += 1
        elif c == "]" and depth:
            depth -= 1
        out.append(c)
        i += 1
    return "".join(out)


def _replacement(kind: str, name: str, in_class: bool, pattern: str) -> str:
    if name in _RENAMED:
        return f"\\{kind}{{Is{_RENAMED[name]}}}"
    if kind == "p":
        return _PRIVATE_USE_ITEMS if in_class else f"[{_PRIVATE_USE_ITEMS}]"
    if not in_class:
        return f"[^{_PRIVATE_USE_ITEMS}]"
    raise SupersededBlockError(
        f"The regular expression {pattern!r} uses \\P{{IsPrivateUse}} inside a character class. "
        "IsPrivateUse is a Unicode 3.1 block name ACAL's Unicode does not define, and its "
        "complement cannot be written inside a class in current names.")


def note(old: str, new: str) -> str:
    """The content-change message for one rewritten pattern."""
    return (f"The regular expression {old!r} names a Unicode block by its Unicode 3.1 name "
            "(IsGreek, IsCombiningMarksforSymbols or IsPrivateUse), which ACAL's Unicode does not "
            f"define; it was written as {new!r}, the same characters in current names.")


def holds_superseded(text: str) -> bool:
    """Whether *text*, read as a regular expression, names a superseded block."""
    try:
        return rewrite_pattern(text) != text
    except SupersededBlockError:
        return True


def leftover_note(text: str) -> str:
    """The conversion note for a string that still holds a superseded block name."""
    return (f"The string {text!r} names a Unicode block by its Unicode 3.1 name (IsGreek, "
            "IsCombiningMarksforSymbols or IsPrivateUse), which ACAL's Unicode does not define. "
            "It is not where a *-regexp-match takes its pattern, so it was kept as written; if it "
            "is used as a regular expression, ACAL evaluates it as an invalid expression "
            "(processing-error).")


def rewrite_policy(doc: Any, report: Callable[[str, str], None],
                   leftover: Callable[[str], None] | None = None) -> None:
    """Rewrite, in place, every literal regular expression in *doc* that uses a superseded
    block name; *report(old, new)* is called for each pattern changed.

    A pattern is rewritten where a ``*-regexp-match`` takes it: its second argument, or a literal
    in the bag a higher-order function applies one to, or the literal (or ``string-bag`` of
    literals) a variable is defined as, when a reference to that variable stands there; the
    definition is looked up in the innermost rule or policy that defines the variable. Then
    *leftover(text)* is called for every other string literal that still names a superseded
    block, whose use cannot be known."""
    rewritten: set[int] = set()

    def literal(node: Any, scopes: list[dict[str, Any]]) -> None:
        if not isinstance(node, dict):
            return
        if isinstance(node.get("Value"), str):
            new = rewrite_pattern(node["Value"])
            if new != node["Value"]:
                report(node["Value"], new)
                node["Value"] = new
            return
        body = node.get("Apply")
        if isinstance(body, dict) and body.get("FunctionId") == _ACAL_FN + "string-bag":
            for argument in body.get("Argument") or []:
                literal(argument, scopes)
            return
        reference = node.get("VariableReference")
        if isinstance(reference, dict):
            for scope in reversed(scopes):
                definition = scope.get(reference.get("VariableId"))
                if definition is not None:
                    if id(definition) not in rewritten:
                        rewritten.add(id(definition))
                        literal(definition.get("Expression"), scopes)
                    return

    def visit(node: Any, scopes: list[dict[str, Any]]) -> None:
        if isinstance(node, list):
            for item in node:
                visit(item, scopes)
            return
        if not isinstance(node, dict):
            return
        definitions = node.get("VariableDefinition")
        if isinstance(definitions, list) and ("PolicyId" in node or "Effect" in node):
            scopes = scopes + [{d.get("VariableId"): d for d in definitions if isinstance(d, dict)}]
        apply = node.get("Apply")
        if isinstance(apply, dict):
            name = str(apply.get("FunctionId", ""))
            name = name[len(_ACAL_FN):] if name.startswith(_ACAL_FN) else ""
            arguments = apply.get("Argument") or []
            position = None
            if name.endswith("-regexp-match"):
                position = 1
            elif name in _HIGHER_ORDER and arguments and isinstance(arguments[0], dict):
                applied = str((arguments[0].get("Function") or {}).get("Id", ""))
                if applied.startswith(_ACAL_FN) and applied.endswith("-regexp-match"):
                    position = 2  # the applied function's second parameter
            if position is not None and isinstance(arguments, list) and len(arguments) > position:
                literal(arguments[position], scopes)
        for value in node.values():
            visit(value, scopes)

    def remaining(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                remaining(item)
        elif isinstance(node, dict):
            if isinstance(node.get("Value"), str) and holds_superseded(node["Value"]):
                leftover(node["Value"])
            for value in node.values():
                remaining(value)

    visit(doc, [])
    if leftover is not None:
        remaining(doc)
