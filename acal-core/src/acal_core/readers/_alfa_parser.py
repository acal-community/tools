"""The parsing half of the ALFA importer: grammar, parser, symbol collection, transformer.

Everything here needs ``lark``, which is the ``alfa`` extra of acal-core, not a base dependency.
`alfa` imports this module only when it loads a file, so the rest of the importer (sniffing,
the error classes, the symbol-table projection) works without lark, as the Cedar importer
works without cedarpy.
"""

from __future__ import annotations

import warnings
from typing import Any

from lark import Lark, Token, Transformer, Tree, UnexpectedInput, v_args
from lark.exceptions import VisitError  # noqa: F401  (used by alfa.load_with_symbols)

from acal_rules.functions import SINGLE, signature

from . import _bags
from ._swapped import swapped
from .alfa import (
    ACAL_CATEGORY_MAP,
    ACAL_COMBINING_ALGO_MAP,
    ALFASyntaxError,
    ALFAUnsupportedFeatureError,
    _ACAL_FN,
    _AttributeDecl,
    _CANONICAL_PREFIXES,
    _DEFAULT_COMPARISON_TYPE,
    _EQUALITY_TYPES,
    _INFIX_FUNCTION_MAP,
    _NAMED_FUNCTION_MAP,
    _ORDERED_TYPES,
    _ORDERING_SUFFIX,
    _SymbolTable,
    _operand_datatype,
)


# ---------------------------------------------------------------------------
# Grammar
#
# Covers the Axiomatics PDP 7.x ALFA dialect as documented on https://alfa.guide/
# Structural keywords use _ prefix so Lark discards them from transformer
# item lists.  Value-carrying terminals (PERMIT_KW, DENY_KW, CMP_OP, etc.)
# keep their names so the transformer can read their values.
# ---------------------------------------------------------------------------

_ALFA_GRAMMAR = r"""
start: namespace_decl+

namespace_decl: _NAMESPACE_KW DOTTED_ID "{" namespace_body "}"
namespace_body: (namespace_decl
               | import_stmt
               | attribute_decl
               | obligation_decl
               | advice_decl
               | policyset_decl
               | policy_decl
               | rulecombinator_decl
               | policycombinator_decl
               | type_sys_decl
               | category_sys_decl
               | function_decl
               | infix_decl)*

import_stmt: _IMPORT_KW DOTTED_ID

attribute_decl: _ATTRIBUTE_KW IDENTIFIER "{" attribute_body "}"
attribute_body: (category_clause | id_clause | type_clause | datatype_clause)*
category_clause: _CATEGORY_KW "=" category_value ";"?
id_clause: _ID_KW "=" STRING ";"?
type_clause: _TYPE_KW "=" IDENTIFIER ";"?
datatype_clause: _DATATYPE_KW "=" IDENTIFIER ";"?
category_value: DOTTED_ID

obligation_decl: _OBLIGATION_KW DOTTED_ID ("=" STRING | STRING)? ";"?
advice_decl:     _ADVICE_KW     DOTTED_ID ("=" STRING | STRING)? ";"?

// system.alfa-style runtime config declarations — parsed and discarded
rulecombinator_decl:   "ruleCombinator"   IDENTIFIER "=" STRING ";"?
policycombinator_decl: "policyCombinator" IDENTIFIER "=" STRING ";"?
type_sys_decl:         _TYPE_KW           IDENTIFIER "=" STRING ";"?
category_sys_decl:     _CATEGORY_KW       IDENTIFIER "=" STRING ";"?
function_decl:         "function"         IDENTIFIER "=" STRING SYS_DECL_TAIL?
infix_decl:            "infix"            SYS_DECL_HEADER "{" INFIX_BODY? "}" SYS_DECL_TAIL?

SYS_DECL_TAIL:   /[^\n\r]+/
SYS_DECL_HEADER: /[^{\n\r]+/
INFIX_BODY:      /[^}]+/

policyset_decl: _POLICYSET_KW IDENTIFIER applying_kw? "{" policyset_body "}"
policyset_body: (namespace_decl | policyset_decl | policy_decl | target_clause | on_clause | var_decl | ref_stmt | applying_kw)*
applying_kw: _APPLY_KW (DOTTED_ID | IDENTIFIER)

// Bare policy/policyset reference (e.g. cross-references within a namespace)
ref_stmt: DOTTED_ID

policy_decl: _POLICY_KW IDENTIFIER applying_kw? "{" policy_body "}"
policy_body: (rule_decl | target_clause | on_clause | var_decl | applying_kw)*

rule_decl: _RULE_KW IDENTIFIER? "{" rule_body "}"
rule_body: (effect_clause | target_clause | condition_clause | on_clause)*

effect_clause: (PERMIT_KW | DENY_KW)
target_clause:    _TARGET_KW    _CLAUSE_KW? condition_expr
condition_clause: _CONDITION_KW condition_expr

on_clause: _ON_KW (PERMIT_KW | DENY_KW) "{" on_body "}"
on_body: (obligation_ref | advice_ref)*
obligation_ref: _OBLIGATION_KW DOTTED_ID ("{" aae_block "}" | ("(" aae_list? ")")? ";"?)
advice_ref:     _ADVICE_KW     DOTTED_ID ("{" aae_block "}" | ("(" aae_list? ")")? ";"?)
aae_block: aae_entry*
aae_list: aae_entry ("," aae_entry)*
aae_entry: DOTTED_ID "=" expr

var_decl: _VAR_KW IDENTIFIER "=" expr ";"?

// Expressions — precedence encoded in rule nesting
condition_expr: or_expr
or_expr:   and_expr ((OR_OP | OR_WORD_OP) and_expr)*
and_expr:  not_expr ((AND_OP | AND_WORD_OP) not_expr)*
not_expr:  NOT_OP not_expr  -> not_expr
          | cmp_expr
cmp_expr:  primary_expr (CMP_OP primary_expr)?
primary_expr: "(" condition_expr ")"   -> paren_expr
            | func_call
            | var_ref
            | attr_path
            | literal

func_call: DOTTED_ID "(" arg_list? ")"
arg_list:  expr ("," expr)*
expr:      condition_expr

var_ref: VAR_REF_KW "(" IDENTIFIER ")"

attr_path: DOTTED_ID

literal: STRING    -> string_literal
       | INTEGER   -> integer_literal
       | FLOAT     -> float_literal
       | BOOL_KW   -> bool_literal

// Terminals — _ prefix means Lark auto-discards from parse tree
_NAMESPACE_KW:  "namespace"
_IMPORT_KW:     "import"
_POLICYSET_KW:  "policyset"
_POLICY_KW:     "policy"
_RULE_KW:       "rule"
_ATTRIBUTE_KW:  "attribute"
_OBLIGATION_KW: "obligation"
_ADVICE_KW:     "advice"
_APPLY_KW:      "apply"
_TARGET_KW:     "target"
_CONDITION_KW:  "condition"
_ON_KW:         "on"
_VAR_KW:        "var"
_CATEGORY_KW:   "category"
_ID_KW:         "id"
_TYPE_KW:       "type"
_DATATYPE_KW:   "datatype"
_CLAUSE_KW:     "clause"

// Value-carrying terminals — kept in parse tree
PERMIT_KW:  "permit"
DENY_KW:    "deny"
BOOL_KW:    "true" | "false"
VAR_REF_KW: "variable"

OR_OP:       "||"
AND_OP:      "&&"
OR_WORD_OP:  /or(?![a-zA-Z0-9_-])/
AND_WORD_OP: /and(?![a-zA-Z0-9_-])/
NOT_OP: "!"
CMP_OP: "==" | "!=" | ">=" | "<=" | ">" | "<"

// DOTTED_ID must not match ALFA reserved words that have their own terminals.
// The negative lookahead excludes exact keyword matches at start of the token.
DOTTED_ID: /(?!(namespace|import|policyset|policy|rule|attribute|obligation|advice|apply|target|clause|condition|permit|deny|on\b|var\b|variable|category|id\b|type\b|datatype|true|false|and\b|or\b|function\b|infix\b|ruleCombinator\b|policyCombinator\b)[^a-zA-Z0-9_])[a-zA-Z_][a-zA-Z0-9_-]*(\.[a-zA-Z_][a-zA-Z0-9_-]*)*/
IDENTIFIER: /[a-zA-Z_][a-zA-Z0-9_]*/
INTEGER: /[0-9]+/
FLOAT:   /[0-9]+\.[0-9]*/
STRING:  /\"[^\"]*\"|'[^']*'/

%import common.WS
%ignore WS
%ignore /\/\/[^\n]*/
%ignore /\/\*(.|\n)*?\*\//
"""

_PARSER = Lark(_ALFA_GRAMMAR, parser="earley", ambiguity="resolve")


# ---------------------------------------------------------------------------
# Pass 1: symbol collection (works on raw Tree, before transformer)
# ---------------------------------------------------------------------------


def _token_value(node: Tree, token_type: str) -> str | None:
    """Return the value of the first Token with the given type among direct children."""
    for child in node.children:
        if isinstance(child, Token) and child.type == token_type:
            return str(child)
    return None


def _collect_symbols(tree: Tree, strict: bool = False) -> _SymbolTable:
    st = _SymbolTable()
    _walk_tree_for_namespaces(tree, st, [], strict)
    return st


def _merge_into(base: _SymbolTable, other: _SymbolTable) -> None:
    """Merge other's symbols into base in-place.

    Attribute, obligation, and advice mappings from other are added to base;
    keys already in base are overwritten (main file wins when processed last).
    namespace_parts: whichever is deeper wins — the main policy file is always
    processed after includes, so its namespace_parts take precedence when equal.
    """
    base.attributes.update(other.attributes)
    base.obligations.update(other.obligations)
    base.advice.update(other.advice)
    base.decl_namespace.update(other.decl_namespace)
    base.policy_names |= other.policy_names
    if len(other.namespace_parts) >= len(base.namespace_parts):
        base.namespace_parts = other.namespace_parts


def _walk_tree_for_namespaces(
    tree: Tree, st: _SymbolTable, parent_parts: list[str], strict: bool = False
) -> None:
    for child in tree.children:
        if isinstance(child, Tree) and child.data == "namespace_decl":
            _process_namespace(child, st, parent_parts, strict)


def _process_namespace(
    node: Tree, st: _SymbolTable, parent_parts: list[str], strict: bool = False
) -> None:
    dotted_id = _token_value(node, "DOTTED_ID")
    if dotted_id is None:
        return
    parts = parent_parts + dotted_id.split(".")

    body = next((c for c in node.children if isinstance(c, Tree) and c.data == "namespace_body"), None)
    if body is None:
        return

    for child in body.children:
        if not isinstance(child, Tree):
            continue
        if child.data == "namespace_decl":
            _process_namespace(child, st, parts, strict)
        elif child.data == "policy_decl":
            _process_policy_decl(child, st, parts)
        elif child.data == "policyset_decl":
            _process_policyset_decl(child, st, parts, strict)
        elif child.data == "attribute_decl":
            _process_attribute(child, st, parts, strict)
        elif child.data == "obligation_decl":
            _process_notice_decl(child, st, "obligation", parts)
        elif child.data == "advice_decl":
            _process_notice_decl(child, st, "advice", parts)

    # Track deepest namespace as PolicyId prefix
    if len(parts) >= len(st.namespace_parts):
        st.namespace_parts = parts


def _record_policy_name(node: Tree, st: _SymbolTable, parts: list[str]) -> None:
    """Record a policy's dotted name as the transformer will spell its PolicyId."""
    name = _token_value(node, "IDENTIFIER")
    if name is not None:
        st.policy_names.add(".".join(parts + [name]))


def _process_policy_decl(node: Tree, st: _SymbolTable, parts: list[str]) -> None:
    """Record the namespace enclosing this policy, and each of its rules (a policy
    body can only ever contain rules, never a nested policy/policyset — see grammar)."""
    st.decl_namespace[id(node.meta)] = parts
    _record_policy_name(node, st, parts)
    body = next((c for c in node.children if isinstance(c, Tree) and c.data == "policy_body"), None)
    if body is None:
        return
    for child in body.children:
        if isinstance(child, Tree) and child.data == "rule_decl":
            st.decl_namespace[id(child.meta)] = parts


def _process_policyset_decl(
    node: Tree, st: _SymbolTable, parts: list[str], strict: bool = False
) -> None:
    """Record the namespace enclosing this policyset, then recurse: a policyset body
    may itself contain namespace_decl, policy_decl and policyset_decl (unlike a plain
    policy body), so nested declarations need the same treatment as top-level ones."""
    st.decl_namespace[id(node.meta)] = parts
    _record_policy_name(node, st, parts)
    body = next((c for c in node.children if isinstance(c, Tree) and c.data == "policyset_body"), None)
    if body is None:
        return
    for child in body.children:
        if not isinstance(child, Tree):
            continue
        if child.data == "namespace_decl":
            _process_namespace(child, st, parts, strict)
        elif child.data == "policy_decl":
            _process_policy_decl(child, st, parts)
        elif child.data == "policyset_decl":
            _process_policyset_decl(child, st, parts, strict)
        elif child.data == "ref_stmt":
            st.decl_namespace[id(child.meta)] = parts


def _process_attribute(
    node: Tree, st: _SymbolTable, ns_parts: list[str], strict: bool = False
) -> None:
    local_name = _token_value(node, "IDENTIFIER")
    if local_name is None:
        return

    body = next((c for c in node.children if isinstance(c, Tree) and c.data == "attribute_body"), None)
    category_urn = ""
    attr_id = ".".join(ns_parts + [local_name])
    attr_type = ""
    is_bag = False

    if body:
        for clause in body.children:
            if not isinstance(clause, Tree):
                continue
            if clause.data == "category_clause":
                cat_node = next(
                    (c for c in clause.children if isinstance(c, Tree) and c.data == "category_value"),
                    None,
                )
                if cat_node:
                    raw = _token_value(cat_node, "DOTTED_ID") or ""
                    # Resolve shorthand category aliases (subjectCat → subject)
                    raw_lower = raw.replace("Cat", "").lower()
                    category_urn = ACAL_CATEGORY_MAP.get(raw_lower, ACAL_CATEGORY_MAP.get(raw, raw))
            elif clause.data == "id_clause":
                raw_str = _token_value(clause, "STRING") or ""
                attr_id = raw_str.strip("\"'")
            elif clause.data == "type_clause":
                attr_type = _token_value(clause, "IDENTIFIER") or ""
                if attr_type == "bag":
                    is_bag = True
                    attr_type = ""  # "bag" is a cardinality modifier, not a data type
            elif clause.data == "datatype_clause":
                if not attr_type:
                    attr_type = _token_value(clause, "IDENTIFIER") or ""

    if not category_urn:
        raise ALFASyntaxError(
            f"Attribute {local_name!r} has no 'category' clause. "
            "Every attribute block must declare a category."
        )

    if attr_type == "xpath":
        msg = (
            f"Attribute {local_name!r} declares type 'xpath', which acal-convert does not map to "
            "the xpathExpression data type of ACAL's XPath profile. "
            "The attribute will pass through as-is; XPath-dependent evaluation at the PDP may fail."
        )
        if strict:
            raise ALFAUnsupportedFeatureError(msg)
        warnings.warn(msg, UserWarning, stacklevel=4)

    decl = _AttributeDecl(id=attr_id, category=category_urn, type=attr_type, is_bag=is_bag)
    st.attributes[local_name] = decl
    # Also index by the namespace-qualified name (e.g. "resource.kind"), so a
    # reference written that way resolves even when it differs from the bare
    # local name — common idiomatic ALFA style, independent of what `id` is set to.
    qualified_name = ".".join(ns_parts + [local_name])
    if qualified_name != local_name:
        st.attributes.setdefault(qualified_name, decl)


def _process_notice_decl(
    node: Tree, st: _SymbolTable, kind: str, ns_parts: list[str]
) -> None:
    dotted = _token_value(node, "DOTTED_ID")
    if dotted is None:
        return
    local_name = dotted.split(".")[-1]
    # Use the explicit STRING URN if given, otherwise synthesize from namespace
    explicit_urn = _token_value(node, "STRING")
    if explicit_urn:
        urn = explicit_urn.strip("\"'")
    elif ":" in dotted:
        urn = dotted
    else:
        urn = "urn:" + ".".join(ns_parts + dotted.split("."))
    if kind == "obligation":
        st.obligations[local_name] = urn
    else:
        st.advice[local_name] = urn


# ---------------------------------------------------------------------------
# Pass 2: transformer
# ---------------------------------------------------------------------------


@v_args(inline=False)
class AlfaTransformer(Transformer):

    def __init__(self, symbols: _SymbolTable, strict: bool = False, fail_closed: bool = False) -> None:
        super().__init__()
        self._symbols = symbols
        self._strict = strict
        self._fail_closed = fail_closed
        self._current_vars: dict[str, str] = {}
        # VariableId -> (is a bag, type name), for bridging references to the variable.
        self._var_kinds: dict[str, tuple[bool, str | None]] = {}
        self._ns_parts: list[str] = list(symbols.namespace_parts)

    def _decl_ns_parts(self, meta) -> list[str]:
        """The namespace path actually enclosing this policy/policyset/rule
        declaration (recorded per-node during symbol collection, since Transformer
        runs bottom-up and can't otherwise tell a node which namespace it's in).

        Falls back to the single global namespace_parts (matching the reader's
        pre-fix behaviour) if this node wasn't seen during symbol collection —
        should not happen given the grammar, but keeps this from ever raising.
        """
        return self._symbols.decl_namespace.get(id(meta), self._ns_parts)

    def _must_be_present(self) -> bool:
        """ALFA compiles to XACML 3.0, whose MustBePresent default is False, so ALFA's real
        runtime behaviour is fail-open on a missing attribute. Emitted explicitly (never
        omitted) per presence-semantics-must-be-explicit; fail_closed flips it to deny."""
        return bool(self._fail_closed)

    def _warn_or_raise(self, msg: str) -> None:
        if self._strict:
            raise ALFAUnsupportedFeatureError(msg)
        warnings.warn(msg, UserWarning, stacklevel=4)

    # -----------------------------------------------------------------------
    # Top-level
    # -----------------------------------------------------------------------

    def start(self, items: list) -> dict:
        policies: list[dict] = []
        for item in items:
            if isinstance(item, dict):
                if "Policy" in item:
                    policies.append(item["Policy"])
                elif "PolicySet" in item:
                    policies.append(item["PolicySet"])
                elif "Bundle" in item:
                    policies.extend(item["Bundle"].get("Policy", []))
        if len(policies) == 1:
            return {"Policy": policies[0]}
        if policies:
            return {"Bundle": {"Policy": policies}}
        return {}

    def namespace_decl(self, items: list) -> dict:
        # items: [Token('DOTTED_ID', ...), namespace_body_result]
        # (NAMESPACE_KW is discarded via _ prefix)
        body = next((i for i in items if isinstance(i, list)), [])
        policies = []
        for item in body:
            if isinstance(item, dict):
                if "Policy" in item:
                    policies.append(item["Policy"])
                elif "PolicySet" in item:
                    # PolicySet at namespace level: expose as top-level Policy in neutral dict
                    policies.append(item["PolicySet"])
                elif "Bundle" in item:
                    policies.extend(item["Bundle"].get("Policy", []))
        if len(policies) == 1:
            return {"Policy": policies[0]}
        if policies:
            return {"Bundle": {"Policy": policies}}
        return {}

    def namespace_body(self, items: list) -> list:
        return [i for i in items if isinstance(i, dict)]

    # -----------------------------------------------------------------------
    # Declarations handled in pass 1; return None here
    # -----------------------------------------------------------------------

    def attribute_decl(self, items: list) -> None:
        return None

    def attribute_body(self, items: list) -> None:
        return None

    def category_clause(self, items: list) -> None:
        return None

    def id_clause(self, items: list) -> None:
        return None

    def type_clause(self, items: list) -> None:
        return None

    def datatype_clause(self, items: list) -> None:
        return None

    def category_value(self, items: list) -> None:
        return None

    def obligation_decl(self, items: list) -> None:
        return None

    def advice_decl(self, items: list) -> None:
        return None

    def import_stmt(self, items: list) -> None:
        # "import <namespace>" is a runtime PDP hint; symbols are loaded via --include at CLI level.
        return None

    def rulecombinator_decl(self, items: list) -> None:
        return None

    def policycombinator_decl(self, items: list) -> None:
        return None

    def type_sys_decl(self, items: list) -> None:
        return None

    def category_sys_decl(self, items: list) -> None:
        return None

    def function_decl(self, items: list) -> None:
        return None

    def infix_decl(self, items: list) -> None:
        return None

    # -----------------------------------------------------------------------
    # PolicySet
    # -----------------------------------------------------------------------

    @v_args(meta=True)
    def policyset_decl(self, meta, items: list) -> dict:
        # items: [Token('IDENTIFIER', name), optional_algo_str, optional_body_list]
        name = str(items[0])
        policy_id = ".".join(self._decl_ns_parts(meta) + [name])
        combining = None
        body_items: list = []
        for item in items[1:]:
            if isinstance(item, str):
                combining = item
            elif isinstance(item, list):
                body_items = item
        # applying_kw may appear inside body (Axiomatics style)
        if combining is None:
            for item in body_items:
                if isinstance(item, str):
                    combining = item
                    break
        body_items = [i for i in body_items if not isinstance(i, str)]
        notices, target, combiner_inputs, var_defs = self._split_body(body_items)
        p: dict = {"PolicyId": policy_id, "Version": "1.0"}
        if combining:
            p["CombiningAlgId"] = combining
        if target is not None:
            p["Target"] = target
        if var_defs:
            p["VariableDefinition"] = var_defs
        if combiner_inputs:
            p["CombinerInput"] = combiner_inputs
        if notices:
            p["NoticeExpression"] = notices
        # ACAL 1.0 absorbed PolicySet into Policy — there is no PolicySet object, and
        # CombinerInput admits only Rule / Policy / PolicyReference. Emitting a
        # {"PolicySet": ...} member made every nested `policyset` structurally invalid.
        return {"Policy": p}

    def policyset_body(self, items: list) -> list:
        return [i for i in items if i is not None]

    @v_args(meta=True)
    def ref_stmt(self, meta, items: list) -> dict:
        """A reference, resolved the way ALFA resolves a name: against the enclosing
        namespace, then each namespace outside it, then as written. Candidates are the
        policies the main file and its --include files declare. A name none of them
        declares stays as written, for `_resolve_policy_references` to report."""
        name = str(items[0])
        parts = self._decl_ns_parts(meta)
        for depth in range(len(parts), -1, -1):
            candidate = ".".join(parts[:depth] + [name])
            if candidate in self._symbols.policy_names:
                return {"PolicyReference": {"Id": candidate}}
        return {"PolicyReference": {"Id": name}}

    # -----------------------------------------------------------------------
    # Policy
    # -----------------------------------------------------------------------

    @v_args(meta=True)
    def policy_decl(self, meta, items: list) -> dict:
        # items: [Token('IDENTIFIER', name), optional_algo_str, optional_body_list]
        name = str(items[0])
        policy_id = ".".join(self._decl_ns_parts(meta) + [name])
        combining = None
        body_items: list = []
        self._current_vars = {}
        self._var_kinds = {}
        for item in items[1:]:
            if isinstance(item, str):
                combining = item
            elif isinstance(item, list):
                body_items = item
        # applying_kw may appear inside body (Axiomatics style)
        if combining is None:
            for item in body_items:
                if isinstance(item, str):
                    combining = item
                    break
        body_items = [i for i in body_items if not isinstance(i, str)]
        notices, target, combiner_inputs, var_defs = self._split_body(body_items)
        p: dict = {"PolicyId": policy_id, "Version": "1.0"}
        if combining:
            p["CombiningAlgId"] = combining
        if target is not None:
            p["Target"] = target
        if var_defs:
            p["VariableDefinition"] = var_defs
        if combiner_inputs:
            p["CombinerInput"] = combiner_inputs
        if notices:
            p["NoticeExpression"] = notices
        return {"Policy": p}

    def policy_body(self, items: list) -> list:
        return [i for i in items if i is not None]

    def applying_kw(self, items: list) -> str:
        # items: [Token('DOTTED_ID'|'IDENTIFIER', algo_name)]
        # (_APPLY_KW is discarded)
        algo_name = str(items[0])
        if algo_name in ACAL_COMBINING_ALGO_MAP:
            return ACAL_COMBINING_ALGO_MAP[algo_name]
        # A bare name is not an ACAL identifier (it would read as an unresolvable short
        # identifier), so it gets a URN the way an unknown function does (urn:custom:function:).
        alg_id = f"urn:custom:combining-algorithm:{algo_name}"
        self._warn_or_raise(
            f"Unknown combining algorithm {algo_name!r}. Mapping to {alg_id!r}; a PDP must "
            "implement it under that id. Standard: denyOverrides, permitOverrides, "
            "firstApplicable, denyUnlessPermit, permitUnlessDeny, onlyOneApplicable."
        )
        return alg_id

    def _split_body(self, body_items: list) -> tuple[list, Any, list, list]:
        notices: list = []
        target = None
        combiner_inputs: list = []
        var_defs: list = []
        for item in body_items:
            if not isinstance(item, dict):
                continue
            if "NoticeExpression" in item:
                notices.extend(item["NoticeExpression"])
            elif "Target" in item:
                target = item["Target"]
            elif "Rule" in item or "Policy" in item or "PolicyReference" in item:
                combiner_inputs.append(item)
            elif "VariableDefinition" in item:
                var_defs.append(item["VariableDefinition"])
        return notices, target, combiner_inputs, var_defs

    # -----------------------------------------------------------------------
    # Rule
    # -----------------------------------------------------------------------

    @v_args(meta=True)
    def rule_decl(self, meta, items: list) -> dict:
        # items: [Token('IDENTIFIER', name)?, rule_body_list]
        # (_RULE_KW discarded; IDENTIFIER is optional)
        name: str | None = None
        body_items: list = []
        for item in items:
            if isinstance(item, Token):
                name = str(item)
            elif isinstance(item, list):
                body_items = item
        effect = None
        target = None
        condition = None
        notices: list = []
        for item in body_items:
            if isinstance(item, dict):
                if "Effect" in item:
                    effect = item["Effect"]
                elif "Target" in item:
                    target = item["Target"]
                elif "Condition" in item:
                    condition = item["Condition"]
                elif "NoticeExpression" in item:
                    notices.extend(item["NoticeExpression"])
        # ACAL 1.0 RuleType has no Target — unlike PolicyType, a rule's applicability is
        # carried entirely by Condition (RuleType sets additionalProperties: false, so a
        # Rule.Target made the whole document structurally invalid). ALFA's rule-level
        # `target clause` and `condition` are both conjunctive applicability predicates,
        # so folding them under `and` preserves the source's meaning.
        if target is not None:
            condition = target if condition is None else {"Apply": {
                "FunctionId": _INFIX_FUNCTION_MAP["&&"],
                "Argument": [target, condition],
            }}

        rule: dict = {"Effect": effect or "Permit"}
        if name:
            rule["Id"] = ".".join(self._decl_ns_parts(meta) + [name])
        if condition is not None:
            rule["Condition"] = condition
        if notices:
            rule["NoticeExpression"] = notices
        return {"Rule": rule}

    def rule_body(self, items: list) -> list:
        return [i for i in items if i is not None]

    def effect_clause(self, items: list) -> dict:
        val = str(items[0])  # PERMIT_KW or DENY_KW
        return {"Effect": "Permit" if val == "permit" else "Deny"}

    def target_clause(self, items: list) -> dict:
        # items: [expr]  (_TARGET_KW discarded)
        return {"Target": items[0]}

    def condition_clause(self, items: list) -> dict:
        # items: [expr]  (_CONDITION_KW discarded)
        return {"Condition": items[0]}

    # -----------------------------------------------------------------------
    # On clauses (obligations / advice)
    # -----------------------------------------------------------------------

    def on_clause(self, items: list) -> dict:
        # items: [PERMIT_KW|DENY_KW, on_body_list]  (_ON_KW discarded)
        applies_to = "Permit" if str(items[0]) == "permit" else "Deny"
        body = items[1] if len(items) > 1 and isinstance(items[1], list) else []
        notices = []
        for notice_dict in body:
            if isinstance(notice_dict, dict):
                notice_dict["AppliesTo"] = applies_to
                notices.append(notice_dict)
        return {"NoticeExpression": notices}

    def on_body(self, items: list) -> list:
        return [i for i in items if i is not None]

    def obligation_ref(self, items: list) -> dict:
        return self._notice_ref(items, is_obligation=True)

    def advice_ref(self, items: list) -> dict:
        return self._notice_ref(items, is_obligation=False)

    def _notice_ref(self, items: list, is_obligation: bool) -> dict:
        dotted = str(items[0])
        local_name = dotted.split(".")[-1]
        lookup = self._symbols.obligations if is_obligation else self._symbols.advice
        if local_name in lookup:
            urn = lookup[local_name]
        elif ":" in dotted:
            urn = dotted
        else:
            self._warn_or_raise(
                f"{'Obligation' if is_obligation else 'Advice'} {local_name!r} "
                "not declared in the namespace. Using name as-is."
            )
            urn = dotted
        notice: dict = {"Id": urn, "IsObligation": is_obligation}
        aae = items[1] if len(items) > 1 and isinstance(items[1], list) else []
        if aae:
            notice["AttributeAssignmentExpression"] = aae
        return notice

    def aae_block(self, items: list) -> list:
        return [i for i in items if i is not None]

    def aae_list(self, items: list) -> list:
        return [i for i in items if i is not None]

    def aae_entry(self, items: list) -> dict:
        attr_id = str(items[0])
        expr = items[1] if len(items) > 1 else None
        entry: dict = {"AttributeId": attr_id}
        if expr is not None:
            entry["Expression"] = expr
        return entry

    # -----------------------------------------------------------------------
    # Variables
    # -----------------------------------------------------------------------

    def var_decl(self, items: list) -> dict:
        # items: [Token('IDENTIFIER', name), expr]  (_VAR_KW discarded)
        name = str(items[0])
        expr = items[1] if len(items) > 1 else None
        var_id = ".".join(self._ns_parts + [name])
        self._current_vars[name] = var_id
        if expr is not None:
            # What bridging needs to know about a reference to this variable later.
            self._var_kinds[var_id] = (
                _bags.is_bag_valued(expr, self._var_kinds),
                _bags.datatype_of(expr, self._var_kinds) or _operand_datatype(expr)[0],
            )
        vd: dict = {"VariableId": var_id}
        if expr is not None:
            vd["Expression"] = expr
        return {"VariableDefinition": vd}

    def var_ref(self, items: list) -> dict:
        # items: [Token('IDENTIFIER', name)]  (VAR_REF_KW kept but value not needed)
        name = str(items[-1])  # last item is IDENTIFIER; VAR_REF_KW may or may not appear
        var_id = self._current_vars.get(name, ".".join(self._ns_parts + [name]))
        return {"VariableReference": {"VariableId": var_id}}

    # -----------------------------------------------------------------------
    # Expression tree
    # -----------------------------------------------------------------------

    def condition_expr(self, items: list) -> Any:
        return items[0]

    def or_expr(self, items: list) -> Any:
        exprs = [i for i in items if not isinstance(i, Token)]
        if len(exprs) == 1:
            return exprs[0]
        return {"Apply": {"FunctionId": _INFIX_FUNCTION_MAP["||"], "Argument": exprs}}

    def and_expr(self, items: list) -> Any:
        exprs = [i for i in items if not isinstance(i, Token)]
        if len(exprs) == 1:
            return exprs[0]
        return {"Apply": {"FunctionId": _INFIX_FUNCTION_MAP["&&"], "Argument": exprs}}

    def not_expr(self, items: list) -> Any:
        # Called for both "NOT_OP not_expr" and "| cmp_expr" alternatives.
        # Distinguish by whether NOT_OP token is present.
        has_not = any(isinstance(i, Token) and i.type == "NOT_OP" for i in items)
        operand = next(i for i in items if not isinstance(i, Token))
        if has_not:
            return {"Apply": {"FunctionId": _INFIX_FUNCTION_MAP["!"], "Argument": [operand]}}
        return operand

    def cmp_expr(self, items: list) -> Any:
        non_tokens = [i for i in items if not isinstance(i, Token)]
        tokens = [i for i in items if isinstance(i, Token)]

        def _strip(node: Any) -> Any:
            if isinstance(node, dict) and "_bag" in node:
                return {k: v for k, v in node.items() if k != "_bag"}
            return node

        if len(non_tokens) == 1:
            return _strip(non_tokens[0])

        lhs = _strip(non_tokens[0])
        rhs = _strip(non_tokens[1])
        op = str(tokens[0])

        if op in _INFIX_FUNCTION_MAP:  # && || ! — not comparisons, no datatype involved
            return {"Apply": {"FunctionId": _INFIX_FUNCTION_MAP[op], "Argument": [lhs, rhs]}}
        return self._typed_comparison(op, lhs, rhs)

    def _typed_comparison(self, op: str, lhs: Any, rhs: Any) -> dict:
        """Build a comparison Apply for the operands' datatype, bridging bag operands.

        Two rules combine here. ACAL has no generic equality and no `*-not-equal`, so the
        datatype decides the function and `!=` is `not(<type>-equal(...))`. And the typed
        comparison functions take *single* values while an attribute designator yields a
        *bag*, so a comparison involving a designator must be lifted rather than applied
        directly — passing a bag straight in is a type error the schema does not catch.
        """
        if op not in _ORDERING_SUFFIX and op not in ("==", "!="):
            raise ALFAUnsupportedFeatureError(f"Unknown comparison operator: {op!r}")

        dtype = self._comparison_datatype(op, lhs, rhs)
        negate = op == "!="

        if op in ("==", "!="):
            if dtype not in _EQUALITY_TYPES:
                self._warn_or_raise(
                    f"No ACAL equality function for datatype {dtype!r}; "
                    f"using {_DEFAULT_COMPARISON_TYPE}-equal."
                )
                dtype = _DEFAULT_COMPARISON_TYPE
            fn_id = f"{_ACAL_FN}{dtype}-equal"
        else:
            if dtype not in _ORDERED_TYPES:
                raise ALFAUnsupportedFeatureError(
                    f"ACAL defines no {op!r} comparison for datatype {dtype!r}. "
                    f"Ordering is defined for {sorted(_ORDERED_TYPES)}. "
                    "Declare the attribute's type, or compare a datatype that is ordered."
                )
            fn_id = f"{_ACAL_FN}{dtype}-{_ORDERING_SUFFIX[op]}"

        result = self._bridge_bags(fn_id, dtype, negate or op == "==", lhs, rhs)
        if negate:
            # ALFA's `!=` on a bag means no member matches, which is the negation of the
            # existential form above — the same shape the declared-bag path always used.
            return {"Apply": {"FunctionId": _INFIX_FUNCTION_MAP["!"], "Argument": [result]}}
        return result

    def _bridge_bags(
        self, fn_id: str, dtype: str, is_equality: bool, lhs: Any, rhs: Any
    ) -> dict:
        """Apply `fn_id` to operands that may be bags.

        Three shapes, in order of how specifically they fit:

        * neither operand is a bag — apply the function directly;
        * equality with exactly one bag — ``<type>-is-in(single, bag)``, the two-argument
          idiom for membership, and what the reader already emitted for attributes
          declared ``type = bag``;
        * anything else (two bags, or an ordering against a bag) — ``any-of-any``, which
          takes the function plus operands that may each be a single value or a bag and
          applies it across their cross product. Operand order is preserved, so an
          ordering comparison keeps its orientation.
        """
        return _bags.lift(fn_id, dtype, lhs, rhs, equality=is_equality,
                          variables=self._var_kinds)

    def _comparison_datatype(self, op: str, lhs: Any, rhs: Any) -> str:
        """The datatype an infix comparison operates on.

        A declared type on either side wins over a bare string literal. When both sides
        declare and disagree, the source has a type mismatch that no single function can
        honour, so it is reported rather than silently resolved to one side.
        """
        left, left_declared = _operand_datatype(lhs)
        right, right_declared = _operand_datatype(rhs)

        if left_declared and right_declared and left and right and left != right:
            self._warn_or_raise(
                f"Comparison {op!r} between {left!r} and {right!r} mixes datatypes; "
                f"using {left!r}. Convert one side explicitly in the source."
            )
            return left

        for dtype, declared in ((left, left_declared), (right, right_declared)):
            if declared and dtype:
                return dtype
        # Only weak evidence (a string literal), or none at all.
        for dtype, _ in ((left, left_declared), (right, right_declared)):
            if dtype:
                return dtype
        if op in _ORDERING_SUFFIX:
            self._warn_or_raise(
                f"Cannot determine the datatype of an {op!r} comparison — neither operand "
                "declares one. Declare the attribute's type with 'type =' so the correct "
                "ordering function can be selected."
            )
        return _DEFAULT_COMPARISON_TYPE

    def primary_expr(self, items: list) -> Any:
        return items[0]

    def paren_expr(self, items: list) -> Any:
        return items[0]

    def func_call(self, items: list) -> dict:
        # items: [Token('DOTTED_ID', name), optional_arg_list]
        name = str(items[0])
        args = items[1] if len(items) > 1 and isinstance(items[1], list) else []
        fn_id = _NAMED_FUNCTION_MAP.get(name)
        if fn_id is None:
            fn_id = f"urn:custom:function:{name}"
            self._warn_or_raise(
                f"Unknown ALFA function {name!r}. Mapping to {fn_id!r}. "
                "Add to _NAMED_FUNCTION_MAP if an ACAL equivalent exists."
            )
        if swapped(fn_id) and len(args) == 2:
            # ALFA writes these in XACML's order, pattern first (system.alfa declares
            # anyURIStartsWith : string anyURI); ACAL takes the candidate first.
            args = [args[1], args[0]]
        apply: dict = {"FunctionId": fn_id}
        if args:
            apply["Argument"] = [
                self._reduce_bag_argument(a, fn_id, i) for i, a in enumerate(args)]
        return {"Apply": apply}

    def _reduce_bag_argument(self, argument: Any, fn_id: str, index: int) -> Any:
        """Reduce a bag passed to an explicitly named function where it takes a single value.

        Bridged by reduction (`<type>-one-and-only`) rather than by the existential lift
        used for infix comparisons, and the difference is deliberate. An infix `==` is ALFA
        sugar whose bag behaviour the reference compiler defines existentially. A written-out
        `dateGreaterThan(hireDate, …)` instead names a function whose signature takes single
        values, so the faithful reading is that the author means the single value. Reduction
        also works for functions that do not return a boolean — `any-of-any` cannot lift
        those, since it requires a Boolean function.

        Whether position *index* takes a single value comes from the function's signature,
        the validators' own table; a custom function has none, and is left alone.
        """
        sig = signature(fn_id)
        if sig is None or sig.kind_at(index) != SINGLE:
            return argument
        if not _bags.is_bag_valued(argument, self._var_kinds):
            return argument
        dtype = _bags.datatype_of(argument, self._var_kinds) or _operand_datatype(argument)[0]
        if dtype not in _EQUALITY_TYPES:
            return argument  # no <type>-one-and-only to reduce with
        return {"Apply": {
            "FunctionId": f"{_ACAL_FN}{dtype}-one-and-only",
            "Argument": [argument],
        }}

    def arg_list(self, items: list) -> list:
        return list(items)

    def expr(self, items: list) -> Any:
        return items[0]

    def attr_path(self, items: list) -> dict:
        # items: [Token('DOTTED_ID', 'Attributes.subject.role')]
        dotted = str(items[0])
        return self._resolve_attr_path(dotted)

    def _resolve_attr_path(self, dotted: str) -> dict:
        # Canonical: Attributes.<category>.<id>
        for prefix, cat_urn in _CANONICAL_PREFIXES.items():
            if dotted.startswith(prefix + "."):
                attr_id = dotted[len(prefix) + 1:]
                return {"AttributeDesignator": {
                    "Category": cat_urn, "AttributeId": attr_id,
                    "MustBePresent": self._must_be_present(),
                }}

        decl, rest = self._lookup_attribute(dotted)
        if decl is not None:
            attr_id = decl.id + rest if rest else decl.id
            desig: dict = {"Category": decl.category, "AttributeId": attr_id}
            if decl.type:
                desig["DataType"] = decl.type
            desig["MustBePresent"] = self._must_be_present()
            result: dict = {"AttributeDesignator": desig}
            if decl.is_bag:
                # Private marker consumed by cmp_expr for bag overloading.
                # Stripped before the dict is returned from any expression context.
                result["_bag"] = True
            return result

        # Unresolvable. This raises unconditionally rather than warning, per ADR-0002
        # (docs/design/0002-no-silent-drops.md): the reader has no mapping for this
        # reference, and the only alternative is a designator with an empty Category —
        # which the ACAL schema rejects (Category is required, minLength 1) and no PDP
        # could evaluate. There is no useful lenient output here, so --no-strict does not
        # soften it; a wrong or unusable document is worse than a clear failure.
        raise ALFAUnsupportedFeatureError(
            f"Attribute path {dotted!r} could not be resolved to a declared attribute. "
            "Declare it in an 'attribute { }' block, pass the registry that declares it "
            "with --include, or write the canonical 'Attributes.<category>.<id>' form."
        )

    def _lookup_attribute(self, dotted: str) -> tuple[_AttributeDecl | None, str]:
        """Find the declaration a reference names, plus any trailing path to append.

        Tried in order of specificity:

        1. the whole path as a declared name (a qualified name, or a single-segment local);
        2. the whole path as a unique *suffix* of a declared qualified name — ALFA resolves
           a reference relative to its enclosing namespace, so ``user.role`` written inside
           ``namespace axiomatics.demo`` names ``axiomatics.demo.user.role``. This is the
           partially-qualified form real ALFA policies are written in;
        3. the leading segment as a declared local name, with the remainder appended to its
           id — the compound-path fallback (``someAttr.sub.field``).

        Suffix matching is tried before the leading-segment fallback because it consumes the
        whole reference: matching only the first segment and blind-appending the rest would
        resolve ``user.role`` against an unrelated attribute named ``user`` and silently
        fabricate the id ``<user's id>.role``.
        """
        attrs = self._symbols.attributes

        decl = attrs.get(dotted)
        if decl is not None:
            return decl, ""

        candidates = sorted(key for key in attrs if key.endswith("." + dotted))
        distinct_ids = {attrs[key].id for key in candidates}
        if len(distinct_ids) == 1:
            return attrs[candidates[0]], ""
        if len(distinct_ids) > 1:
            raise ALFAUnsupportedFeatureError(
                f"Attribute reference {dotted!r} is ambiguous: it matches "
                f"{sorted(distinct_ids)}. Qualify the reference to disambiguate."
            )

        first = dotted.split(".")[0]
        decl = attrs.get(first)
        if decl is not None:
            return decl, dotted[len(first):]
        return None, ""

    # -----------------------------------------------------------------------
    # Literals
    # -----------------------------------------------------------------------

    def string_literal(self, items: list) -> dict:
        return {"Value": str(items[0]).strip("\"'")}

    def integer_literal(self, items: list) -> dict:
        return {"Value": int(str(items[0]))}

    def float_literal(self, items: list) -> dict:
        return {"Value": float(str(items[0]))}

    def bool_literal(self, items: list) -> dict:
        return {"Value": str(items[0]) == "true"}

def _syntax_error(label: str, exc: UnexpectedInput) -> ALFASyntaxError:
    """Build an ALFASyntaxError with location info when the parser provides it."""
    line = getattr(exc, "line", None)
    col = getattr(exc, "column", None)
    if line is not None and col is not None:
        loc = f" at line {line}, col {col}"
    else:
        loc = ""
    return ALFASyntaxError(f"Syntax error in {label}{loc}: {exc}")
