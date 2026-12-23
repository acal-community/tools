"""
Axiomatics PDP 7.x ALFA dialect reader.

ALFA (Abbreviated Language for Authorization) was submitted to OASIS in March 2014
but was never published as a formally versioned standard. This reader targets the
Axiomatics PDP 7.x dialect, which is the de-facto reference implementation.
See https://alfa.guide/ for the canonical syntax and function reference.

Two-pass conversion:
  Pass 1: _collect_symbols(tree) — walk raw Lark Tree, build _SymbolTable
  Pass 2: AlfaTransformer(symbols, strict) — emit ACAL neutral dict

Grammar uses _ prefix on keyword terminals so they are auto-discarded from
transformer item lists; only value-carrying terminals (PERMIT_KW, CMP_OP, etc.)
remain visible to the transformer.

The grammar (_ALFA_GRAMMAR), the parser, both passes and _syntax_error live in
_alfa_parser.py, the only part of this importer that needs lark (the ``alfa`` extra).
This module imports it when it loads a file, so detection, the error classes and the
symbol-table projection work on a base install; loading without lark raises
ALFAUnsupportedFeatureError with an install hint, as the Cedar importer does without
cedarpy. The grammar is kept inline rather than as a separate .lark file to avoid
packaging complexity.
"""

from __future__ import annotations

import re
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Exception types
# ---------------------------------------------------------------------------


class ALFASyntaxError(ValueError):
    """Raised when input is not valid ALFA syntax."""


class ALFAUnsupportedFeatureError(ValueError):
    """Raised when a syntactically valid ALFA construct has no ACAL 1.0 equivalent."""



# The refusal error under the name every reader gives it (readers/__init__.py looks it up).
UnsupportedFeatureError = ALFAUnsupportedFeatureError

class ALFANoPolicyError(ValueError):
    """Raised when an ALFA file declares no policy: a declaration library, not a policy.

    Such a file (attributes, obligations, advice, categories, functions) is valid ALFA, but
    there is no ACAL document to convert it to: `{}` is neither a Policy nor a Bundle. It is
    meant to be passed with --include, which reads only its declarations.
    """


# ---------------------------------------------------------------------------
# Lookup tables
# ---------------------------------------------------------------------------

ACAL_COMBINING_ALGO_MAP: dict[str, str] = {
    "denyOverrides":          "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-overrides",
    "permitOverrides":        "urn:oasis:names:tc:acal:1.0:combining-algorithm:permit-overrides",
    "firstApplicable":        "urn:oasis:names:tc:acal:1.0:combining-algorithm:first-applicable",
    "denyUnlessPermit":       "urn:oasis:names:tc:acal:1.0:combining-algorithm:deny-unless-permit",
    "permitUnlessDeny":       "urn:oasis:names:tc:acal:1.0:combining-algorithm:permit-unless-deny",
    "onlyOneApplicable":      "urn:oasis:names:tc:acal:1.0:combining-algorithm:only-one-applicable",
    # Ordered variants and onPermitApplySecond — documented on alfa.guide
    "orderedDenyOverrides":   "urn:oasis:names:tc:acal:1.0:combining-algorithm:ordered-deny-overrides",
    "orderedPermitOverrides": "urn:oasis:names:tc:acal:1.0:combining-algorithm:ordered-permit-overrides",
    "onPermitApplySecond":    "urn:oasis:names:tc:acal:1.0:combining-algorithm:on-permit-apply-second",
}

ACAL_CATEGORY_MAP: dict[str, str] = {
    "subject":     "urn:oasis:names:tc:acal:1.0:subject-category:access-subject",
    "resource":    "urn:oasis:names:tc:acal:1.0:attribute-category:resource",
    "action":      "urn:oasis:names:tc:acal:1.0:attribute-category:action",
    "environment": "urn:oasis:names:tc:acal:1.0:attribute-category:environment",
}

# Canonical Attributes.<category>.<id> form → resolved category URN
_CANONICAL_PREFIXES: dict[str, str] = {
    "Attributes.subject":     ACAL_CATEGORY_MAP["subject"],
    "Attributes.resource":    ACAL_CATEGORY_MAP["resource"],
    "Attributes.action":      ACAL_CATEGORY_MAP["action"],
    "Attributes.environment": ACAL_CATEGORY_MAP["environment"],
}

_ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"

_INFIX_FUNCTION_MAP: dict[str, str] = {
    "&&":  _ACAL_FN + "and",
    "||":  _ACAL_FN + "or",
    "!":   _ACAL_FN + "not",
}

# ACAL comparison functions are per-datatype: there is no generic `equal`, and no
# `*-not-equal` at all (`!=` is `not(<type>-equal(...))`). The datatype an infix operator
# resolves to therefore decides the function, and picking the wrong one silently changes
# the decision — `boolean == boolean` compiled as string-equal is not the same predicate.
#
# Types below are exactly those for which ACAL 1.0 defines the corresponding functions;
# nothing here is synthesized from a naming pattern.
_EQUALITY_TYPES: frozenset[str] = frozenset({
    "string", "boolean", "integer", "double", "date", "dateTime", "time",
    "anyURI", "hexBinary", "base64Binary", "rfc822Name", "x500Name",
    "dayTimeDuration", "yearMonthDuration",
})

# Ordering is defined for a strictly smaller set — notably *not* boolean or anyURI.
_ORDERED_TYPES: frozenset[str] = frozenset({
    "string", "integer", "double", "date", "dateTime", "time",
})

_ORDERING_SUFFIX: dict[str, str] = {
    ">":  "greater-than",
    "<":  "less-than",
    ">=": "greater-than-or-equal",
    "<=": "less-than-or-equal",
}

# Datatype assumed when neither operand reveals one. ACAL's own default for an unstated
# DataType is string, so equality follows that; ordering has no meaningful default, and
# an unresolved ordering comparison is reported rather than guessed.
_DEFAULT_COMPARISON_TYPE = "string"

# All named functions from system.alfa, converted to ACAL 1.0 URNs.
# See https://alfa.guide/ for the canonical Axiomatics PDP 7.x dialect reference.
_NAMED_FUNCTION_MAP: dict[str, str] = {
    # --- Equality ---
    "stringEqual":                   "urn:oasis:names:tc:acal:1.0:function:string-equal",
    "booleanEqual":                  "urn:oasis:names:tc:acal:1.0:function:boolean-equal",
    "integerEqual":                  "urn:oasis:names:tc:acal:1.0:function:integer-equal",
    "doubleEqual":                   "urn:oasis:names:tc:acal:1.0:function:double-equal",
    "dateEqual":                     "urn:oasis:names:tc:acal:1.0:function:date-equal",
    "timeEqual":                     "urn:oasis:names:tc:acal:1.0:function:time-equal",
    "dateTimeEqual":                 "urn:oasis:names:tc:acal:1.0:function:dateTime-equal",
    "dayTimeDurationEqual":          "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-equal",
    "yearMonthDurationEqual":        "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-equal",
    "stringEqualIgnoreCase":         "urn:oasis:names:tc:acal:1.0:function:string-equal-ignore-case",
    "anyURIEqual":                   "urn:oasis:names:tc:acal:1.0:function:anyURI-equal",
    "x500NameEqual":                 "urn:oasis:names:tc:acal:1.0:function:x500Name-equal",
    "rfc822NameEqual":               "urn:oasis:names:tc:acal:1.0:function:rfc822Name-equal",
    "hexBinaryEqual":                "urn:oasis:names:tc:acal:1.0:function:hexBinary-equal",
    "base64BinaryEqual":             "urn:oasis:names:tc:acal:1.0:function:base64Binary-equal",
    # --- Arithmetic ---
    "integerAdd":                    "urn:oasis:names:tc:acal:1.0:function:integer-add",
    "doubleAdd":                     "urn:oasis:names:tc:acal:1.0:function:double-add",
    "integerSubtract":               "urn:oasis:names:tc:acal:1.0:function:integer-subtract",
    "doubleSubtract":                "urn:oasis:names:tc:acal:1.0:function:double-subtract",
    "integerMultiply":               "urn:oasis:names:tc:acal:1.0:function:integer-multiply",
    "doubleMultiply":                "urn:oasis:names:tc:acal:1.0:function:double-multiply",
    "integerDivide":                 "urn:oasis:names:tc:acal:1.0:function:integer-divide",
    "doubleDivide":                  "urn:oasis:names:tc:acal:1.0:function:double-divide",
    "integerMod":                    "urn:oasis:names:tc:acal:1.0:function:integer-mod",
    "integerAbs":                    "urn:oasis:names:tc:acal:1.0:function:integer-abs",
    "doubleAbs":                     "urn:oasis:names:tc:acal:1.0:function:double-abs",
    "round":                         "urn:oasis:names:tc:acal:1.0:function:round",
    "floor":                         "urn:oasis:names:tc:acal:1.0:function:floor",
    # --- String manipulation ---
    "stringNormalizeSpace":          "urn:oasis:names:tc:acal:1.0:function:string-normalize-space",
    "stringNormalizeToLowerCase":    "urn:oasis:names:tc:acal:1.0:function:string-normalize-to-lower-case",
    "stringConcatenate":             "urn:oasis:names:tc:acal:1.0:function:string-concatenate",
    "stringContains":                "urn:oasis:names:tc:acal:1.0:function:string-contains",
    "stringStartsWith":              "urn:oasis:names:tc:acal:1.0:function:string-starts-with",
    "stringEndsWith":                "urn:oasis:names:tc:acal:1.0:function:string-ends-with",
    "stringSubString":               "urn:oasis:names:tc:acal:1.0:function:string-substring",
    "anyURIStartsWith":              "urn:oasis:names:tc:acal:1.0:function:anyURI-starts-with",
    "anyURIEndsWith":                "urn:oasis:names:tc:acal:1.0:function:anyURI-ends-with",
    "anyURIContains":                "urn:oasis:names:tc:acal:1.0:function:anyURI-contains",
    "anyURISubString":               "urn:oasis:names:tc:acal:1.0:function:anyURI-substring",
    # --- Type conversion ---
    "doubleToInteger":               "urn:oasis:names:tc:acal:1.0:function:double-to-integer",
    "integerToDouble":               "urn:oasis:names:tc:acal:1.0:function:integer-to-double",
    "booleanFromString":             "urn:oasis:names:tc:acal:1.0:function:boolean-from-string",
    "stringFromBoolean":             "urn:oasis:names:tc:acal:1.0:function:string-from-boolean",
    "integerFromString":             "urn:oasis:names:tc:acal:1.0:function:integer-from-string",
    "stringFromInteger":             "urn:oasis:names:tc:acal:1.0:function:string-from-integer",
    "doubleFromString":              "urn:oasis:names:tc:acal:1.0:function:double-from-string",
    "stringFromDouble":              "urn:oasis:names:tc:acal:1.0:function:string-from-double",
    "timeFromString":                "urn:oasis:names:tc:acal:1.0:function:time-from-string",
    "stringFromTime":                "urn:oasis:names:tc:acal:1.0:function:string-from-time",
    "dateFromString":                "urn:oasis:names:tc:acal:1.0:function:date-from-string",
    "stringFromDate":                "urn:oasis:names:tc:acal:1.0:function:string-from-date",
    "dateTimeFromString":            "urn:oasis:names:tc:acal:1.0:function:dateTime-from-string",
    "stringFromDateTime":            "urn:oasis:names:tc:acal:1.0:function:string-from-dateTime",
    "anyURIFromString":              "urn:oasis:names:tc:acal:1.0:function:anyURI-from-string",
    "stringFromAnyURI":              "urn:oasis:names:tc:acal:1.0:function:string-from-anyURI",
    "dayTimeDurationFromString":     "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-from-string",
    "stringFromDayTimeDuration":     "urn:oasis:names:tc:acal:1.0:function:string-from-dayTimeDuration",
    "yearMonthDurationFromString":   "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-from-string",
    "stringFromYearMonthDuration":   "urn:oasis:names:tc:acal:1.0:function:string-from-yearMonthDuration",
    "x500NameFromString":            "urn:oasis:names:tc:acal:1.0:function:x500Name-from-string",
    "stringFromX500Name":            "urn:oasis:names:tc:acal:1.0:function:string-from-x500Name",
    "rfc822NameFromString":          "urn:oasis:names:tc:acal:1.0:function:rfc822Name-from-string",
    "stringFromRfc822Name":          "urn:oasis:names:tc:acal:1.0:function:string-from-rfc822Name",
    "ipAddressFromString":           "urn:oasis:names:tc:acal:1.0:function:ipAddress-from-string",
    "stringFromIpAddress":           "urn:oasis:names:tc:acal:1.0:function:string-from-ipAddress",
    "dnsNameFromString":             "urn:oasis:names:tc:acal:1.0:function:dnsName-from-string",
    "stringFromDnsName":             "urn:oasis:names:tc:acal:1.0:function:string-from-dnsName",
    # --- Logical ---
    "not":                           "urn:oasis:names:tc:acal:1.0:function:not",
    "and":                           "urn:oasis:names:tc:acal:1.0:function:and",
    "or":                            "urn:oasis:names:tc:acal:1.0:function:or",
    "orFunction":                    "urn:oasis:names:tc:acal:1.0:function:or",
    "andFunction":                   "urn:oasis:names:tc:acal:1.0:function:and",
    "nOf":                           "urn:oasis:names:tc:acal:1.0:function:n-of",
    # --- Comparison (typed) ---
    "integerGreaterThan":            "urn:oasis:names:tc:acal:1.0:function:integer-greater-than",
    "integerGreaterThanOrEqual":     "urn:oasis:names:tc:acal:1.0:function:integer-greater-than-or-equal",
    "integerLessThan":               "urn:oasis:names:tc:acal:1.0:function:integer-less-than",
    "integerLessThanOrEqual":        "urn:oasis:names:tc:acal:1.0:function:integer-less-than-or-equal",
    "doubleGreaterThan":             "urn:oasis:names:tc:acal:1.0:function:double-greater-than",
    "doubleGreaterThanOrEqual":      "urn:oasis:names:tc:acal:1.0:function:double-greater-than-or-equal",
    "doubleLessThan":                "urn:oasis:names:tc:acal:1.0:function:double-less-than",
    "doubleLessThanOrEqual":         "urn:oasis:names:tc:acal:1.0:function:double-less-than-or-equal",
    "stringGreaterThan":             "urn:oasis:names:tc:acal:1.0:function:string-greater-than",
    "stringGreaterThanOrEqual":      "urn:oasis:names:tc:acal:1.0:function:string-greater-than-or-equal",
    "stringLessThan":                "urn:oasis:names:tc:acal:1.0:function:string-less-than",
    "stringLessThanOrEqual":         "urn:oasis:names:tc:acal:1.0:function:string-less-than-or-equal",
    "timeGreaterThan":               "urn:oasis:names:tc:acal:1.0:function:time-greater-than",
    "timeGreaterThanOrEqual":        "urn:oasis:names:tc:acal:1.0:function:time-greater-than-or-equal",
    "timeLessThan":                  "urn:oasis:names:tc:acal:1.0:function:time-less-than",
    "timeLessThanOrEqual":           "urn:oasis:names:tc:acal:1.0:function:time-less-than-or-equal",
    "timeInRange":                   "urn:oasis:names:tc:acal:1.0:function:time-in-range",
    "dateTimeGreaterThan":           "urn:oasis:names:tc:acal:1.0:function:dateTime-greater-than",
    "dateTimeGreaterThanOrEqual":    "urn:oasis:names:tc:acal:1.0:function:dateTime-greater-than-or-equal",
    "dateTimeLessThan":              "urn:oasis:names:tc:acal:1.0:function:dateTime-less-than",
    "dateTimeLessThanOrEqual":       "urn:oasis:names:tc:acal:1.0:function:dateTime-less-than-or-equal",
    "dateGreaterThan":               "urn:oasis:names:tc:acal:1.0:function:date-greater-than",
    "dateGreaterThanOrEqual":        "urn:oasis:names:tc:acal:1.0:function:date-greater-than-or-equal",
    "dateLessThan":                  "urn:oasis:names:tc:acal:1.0:function:date-less-than",
    "dateLessThanOrEqual":           "urn:oasis:names:tc:acal:1.0:function:date-less-than-or-equal",
    # --- Date/time arithmetic ---
    "dateTimeAddDayTimeDuration":    "urn:oasis:names:tc:acal:1.0:function:dateTime-add-dayTimeDuration",
    "dateTimeAddYearMonthDuration":  "urn:oasis:names:tc:acal:1.0:function:dateTime-add-yearMonthDuration",
    "dateTimeSubtractDayTimeDuration":   "urn:oasis:names:tc:acal:1.0:function:dateTime-subtract-dayTimeDuration",
    "dateTimeSubtractYearMonthDuration": "urn:oasis:names:tc:acal:1.0:function:dateTime-subtract-yearMonthDuration",
    "dateAddYearMonthDuration":      "urn:oasis:names:tc:acal:1.0:function:date-add-yearMonthDuration",
    "dateSubtractYearMonthDuration": "urn:oasis:names:tc:acal:1.0:function:date-subtract-yearMonthDuration",
    # --- Bag: one-and-only, bag-size, is-in, bag constructor ---
    "stringOneAndOnly":              "urn:oasis:names:tc:acal:1.0:function:string-one-and-only",
    "stringBagSize":                 "urn:oasis:names:tc:acal:1.0:function:string-bag-size",
    "stringIsIn":                    "urn:oasis:names:tc:acal:1.0:function:string-is-in",
    "stringBag":                     "urn:oasis:names:tc:acal:1.0:function:string-bag",
    "booleanOneAndOnly":             "urn:oasis:names:tc:acal:1.0:function:boolean-one-and-only",
    "booleanBagSize":                "urn:oasis:names:tc:acal:1.0:function:boolean-bag-size",
    "booleanIsIn":                   "urn:oasis:names:tc:acal:1.0:function:boolean-is-in",
    "booleanBag":                    "urn:oasis:names:tc:acal:1.0:function:boolean-bag",
    "integerOneAndOnly":             "urn:oasis:names:tc:acal:1.0:function:integer-one-and-only",
    "integerBagSize":                "urn:oasis:names:tc:acal:1.0:function:integer-bag-size",
    "integerIsIn":                   "urn:oasis:names:tc:acal:1.0:function:integer-is-in",
    "integerBag":                    "urn:oasis:names:tc:acal:1.0:function:integer-bag",
    "doubleOneAndOnly":              "urn:oasis:names:tc:acal:1.0:function:double-one-and-only",
    "doubleBagSize":                 "urn:oasis:names:tc:acal:1.0:function:double-bag-size",
    "doubleIsIn":                    "urn:oasis:names:tc:acal:1.0:function:double-is-in",
    "doubleBag":                     "urn:oasis:names:tc:acal:1.0:function:double-bag",
    "timeOneAndOnly":                "urn:oasis:names:tc:acal:1.0:function:time-one-and-only",
    "timeBagSize":                   "urn:oasis:names:tc:acal:1.0:function:time-bag-size",
    "timeIsIn":                      "urn:oasis:names:tc:acal:1.0:function:time-is-in",
    "timeBag":                       "urn:oasis:names:tc:acal:1.0:function:time-bag",
    "dateOneAndOnly":                "urn:oasis:names:tc:acal:1.0:function:date-one-and-only",
    "dateBagSize":                   "urn:oasis:names:tc:acal:1.0:function:date-bag-size",
    "dateIsIn":                      "urn:oasis:names:tc:acal:1.0:function:date-is-in",
    "dateBag":                       "urn:oasis:names:tc:acal:1.0:function:date-bag",
    "dateTimeOneAndOnly":            "urn:oasis:names:tc:acal:1.0:function:dateTime-one-and-only",
    "dateTimeBagSize":               "urn:oasis:names:tc:acal:1.0:function:dateTime-bag-size",
    "dateTimeIsIn":                  "urn:oasis:names:tc:acal:1.0:function:dateTime-is-in",
    "dateTimeBag":                   "urn:oasis:names:tc:acal:1.0:function:dateTime-bag",
    "anyURIOneAndOnly":              "urn:oasis:names:tc:acal:1.0:function:anyURI-one-and-only",
    "anyURIBagSize":                 "urn:oasis:names:tc:acal:1.0:function:anyURI-bag-size",
    "anyURIIsIn":                    "urn:oasis:names:tc:acal:1.0:function:anyURI-is-in",
    "anyURIBag":                     "urn:oasis:names:tc:acal:1.0:function:anyURI-bag",
    "hexBinaryOneAndOnly":           "urn:oasis:names:tc:acal:1.0:function:hexBinary-one-and-only",
    "hexBinaryBagSize":              "urn:oasis:names:tc:acal:1.0:function:hexBinary-bag-size",
    "hexBinaryIsIn":                 "urn:oasis:names:tc:acal:1.0:function:hexBinary-is-in",
    "hexBinaryBag":                  "urn:oasis:names:tc:acal:1.0:function:hexBinary-bag",
    "base64BinaryOneAndOnly":        "urn:oasis:names:tc:acal:1.0:function:base64Binary-one-and-only",
    "base64BinaryBagSize":           "urn:oasis:names:tc:acal:1.0:function:base64Binary-bag-size",
    "base64BinaryIsIn":              "urn:oasis:names:tc:acal:1.0:function:base64Binary-is-in",
    "base64BinaryBag":               "urn:oasis:names:tc:acal:1.0:function:base64Binary-bag",
    "dayTimeDurationOneAndOnly":     "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-one-and-only",
    "dayTimeDurationBagSize":        "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-bag-size",
    "dayTimeDurationIsIn":           "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-is-in",
    "dayTimeDurationBag":            "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-bag",
    "yearMonthDurationOneAndOnly":   "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-one-and-only",
    "yearMonthDurationBagSize":      "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-bag-size",
    "yearMonthDurationIsIn":         "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-is-in",
    "yearMonthDurationBag":          "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-bag",
    "x500NameOneAndOnly":            "urn:oasis:names:tc:acal:1.0:function:x500Name-one-and-only",
    "x500NameBagSize":               "urn:oasis:names:tc:acal:1.0:function:x500Name-bag-size",
    "x500NameIsIn":                  "urn:oasis:names:tc:acal:1.0:function:x500Name-is-in",
    "x500NameBag":                   "urn:oasis:names:tc:acal:1.0:function:x500Name-bag",
    "rfc822NameOneAndOnly":          "urn:oasis:names:tc:acal:1.0:function:rfc822Name-one-and-only",
    "rfc822NameBagSize":             "urn:oasis:names:tc:acal:1.0:function:rfc822Name-bag-size",
    "rfc822NameIsIn":                "urn:oasis:names:tc:acal:1.0:function:rfc822Name-is-in",
    "rfc822NameBag":                 "urn:oasis:names:tc:acal:1.0:function:rfc822Name-bag",
    "ipAddressOneAndOnly":           "urn:oasis:names:tc:acal:1.0:function:ipAddress-one-and-only",
    "ipAddressBagSize":              "urn:oasis:names:tc:acal:1.0:function:ipAddress-bag-size",
    "ipAddressBag":                  "urn:oasis:names:tc:acal:1.0:function:ipAddress-bag",
    "dnsNameOneAndOnly":             "urn:oasis:names:tc:acal:1.0:function:dnsName-one-and-only",
    "dnsNameBagSize":                "urn:oasis:names:tc:acal:1.0:function:dnsName-bag-size",
    "dnsNameBag":                    "urn:oasis:names:tc:acal:1.0:function:dnsName-bag",
    # --- Bag set operations ---
    "stringAtLeastOneMemberOf":      "urn:oasis:names:tc:acal:1.0:function:string-at-least-one-member-of",
    "stringSubset":                  "urn:oasis:names:tc:acal:1.0:function:string-subset",
    "stringSubSet":                  "urn:oasis:names:tc:acal:1.0:function:string-subset",
    "stringSetEquals":               "urn:oasis:names:tc:acal:1.0:function:string-set-equals",
    "stringIntersection":            "urn:oasis:names:tc:acal:1.0:function:string-intersection",
    "stringUnion":                   "urn:oasis:names:tc:acal:1.0:function:string-union",
    "booleanAtLeastOneMemberOf":     "urn:oasis:names:tc:acal:1.0:function:boolean-at-least-one-member-of",
    "booleanSubSet":                 "urn:oasis:names:tc:acal:1.0:function:boolean-subset",
    "booleanSetEquals":              "urn:oasis:names:tc:acal:1.0:function:boolean-set-equals",
    "booleanIntersection":           "urn:oasis:names:tc:acal:1.0:function:boolean-intersection",
    "booleanUnion":                  "urn:oasis:names:tc:acal:1.0:function:boolean-union",
    "integerAtLeastOneMemberOf":     "urn:oasis:names:tc:acal:1.0:function:integer-at-least-one-member-of",
    "integerSubSet":                 "urn:oasis:names:tc:acal:1.0:function:integer-subset",
    "integerSetEquals":              "urn:oasis:names:tc:acal:1.0:function:integer-set-equals",
    "integerIntersection":           "urn:oasis:names:tc:acal:1.0:function:integer-intersection",
    "integerUnion":                  "urn:oasis:names:tc:acal:1.0:function:integer-union",
    "doubleAtLeastOneMemberOf":      "urn:oasis:names:tc:acal:1.0:function:double-at-least-one-member-of",
    "doubleSubSet":                  "urn:oasis:names:tc:acal:1.0:function:double-subset",
    "doubleSetEquals":               "urn:oasis:names:tc:acal:1.0:function:double-set-equals",
    "doubleIntersection":            "urn:oasis:names:tc:acal:1.0:function:double-intersection",
    "doubleUnion":                   "urn:oasis:names:tc:acal:1.0:function:double-union",
    "timeAtLeastOneMemberOf":        "urn:oasis:names:tc:acal:1.0:function:time-at-least-one-member-of",
    "timeSubSet":                    "urn:oasis:names:tc:acal:1.0:function:time-subset",
    "timeSetEquals":                 "urn:oasis:names:tc:acal:1.0:function:time-set-equals",
    "timeIntersection":              "urn:oasis:names:tc:acal:1.0:function:time-intersection",
    "timeUnion":                     "urn:oasis:names:tc:acal:1.0:function:time-union",
    "dateAtLeastOneMemberOf":        "urn:oasis:names:tc:acal:1.0:function:date-at-least-one-member-of",
    "dateSubSet":                    "urn:oasis:names:tc:acal:1.0:function:date-subset",
    "dateSetEquals":                 "urn:oasis:names:tc:acal:1.0:function:date-set-equals",
    "dateIntersection":              "urn:oasis:names:tc:acal:1.0:function:date-intersection",
    "dateUnion":                     "urn:oasis:names:tc:acal:1.0:function:date-union",
    "dateTimeAtLeastOneMemberOf":    "urn:oasis:names:tc:acal:1.0:function:dateTime-at-least-one-member-of",
    "dateTimeSubSet":                "urn:oasis:names:tc:acal:1.0:function:dateTime-subset",
    "dateTimeSetEquals":             "urn:oasis:names:tc:acal:1.0:function:dateTime-set-equals",
    "dateTimeIntersection":          "urn:oasis:names:tc:acal:1.0:function:dateTime-intersection",
    "dateTimeUnion":                 "urn:oasis:names:tc:acal:1.0:function:dateTime-union",
    "anyURIAtLeastOneMemberOf":      "urn:oasis:names:tc:acal:1.0:function:anyURI-at-least-one-member-of",
    "anyURISubSet":                  "urn:oasis:names:tc:acal:1.0:function:anyURI-subset",
    "anyURISetEquals":               "urn:oasis:names:tc:acal:1.0:function:anyURI-set-equals",
    "anyURIIntersection":            "urn:oasis:names:tc:acal:1.0:function:anyURI-intersection",
    "anyURIUnion":                   "urn:oasis:names:tc:acal:1.0:function:anyURI-union",
    "hexBinaryAtLeastOneMemberOf":   "urn:oasis:names:tc:acal:1.0:function:hexBinary-at-least-one-member-of",
    "hexBinarySubSet":               "urn:oasis:names:tc:acal:1.0:function:hexBinary-subset",
    "hexBinarySetEquals":            "urn:oasis:names:tc:acal:1.0:function:hexBinary-set-equals",
    "hexBinaryIntersection":         "urn:oasis:names:tc:acal:1.0:function:hexBinary-intersection",
    "hexBinaryUnion":                "urn:oasis:names:tc:acal:1.0:function:hexBinary-union",
    "base64BinaryAtLeastOneMemberOf": "urn:oasis:names:tc:acal:1.0:function:base64Binary-at-least-one-member-of",
    "base64BinarySubSet":            "urn:oasis:names:tc:acal:1.0:function:base64Binary-subset",
    "base64BinarySetEquals":         "urn:oasis:names:tc:acal:1.0:function:base64Binary-set-equals",
    "base64BinaryIntersection":      "urn:oasis:names:tc:acal:1.0:function:base64Binary-intersection",
    "base64BinaryUnion":             "urn:oasis:names:tc:acal:1.0:function:base64Binary-union",
    "dayTimeDurationAtLeastOneMemberOf": "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-at-least-one-member-of",
    "dayTimeDurationSubSet":         "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-subset",
    "dayTimeDurationSetEquals":      "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-set-equals",
    "dayTimeDurationIntersection":   "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-intersection",
    "dayTimeDurationUnion":          "urn:oasis:names:tc:acal:1.0:function:dayTimeDuration-union",
    "yearMonthDurationAtLeastOneMemberOf": "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-at-least-one-member-of",
    "yearMonthDurationSubSet":       "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-subset",
    "yearMonthDurationSetEquals":    "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-set-equals",
    "yearMonthDurationIntersection": "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-intersection",
    "yearMonthDurationUnion":        "urn:oasis:names:tc:acal:1.0:function:yearMonthDuration-union",
    "x500NameAtLeastOneMemberOf":    "urn:oasis:names:tc:acal:1.0:function:x500Name-at-least-one-member-of",
    "x500NameSubSet":                "urn:oasis:names:tc:acal:1.0:function:x500Name-subset",
    "x500NameSetEquals":             "urn:oasis:names:tc:acal:1.0:function:x500Name-set-equals",
    "x500NameIntersection":          "urn:oasis:names:tc:acal:1.0:function:x500Name-intersection",
    "x500NameUnion":                 "urn:oasis:names:tc:acal:1.0:function:x500Name-union",
    "rfc822NameAtLeastOneMemberOf":  "urn:oasis:names:tc:acal:1.0:function:rfc822Name-at-least-one-member-of",
    "rfc822NameSubSet":              "urn:oasis:names:tc:acal:1.0:function:rfc822Name-subset",
    "rfc822NameSetEquals":           "urn:oasis:names:tc:acal:1.0:function:rfc822Name-set-equals",
    "rfc822NameIntersection":        "urn:oasis:names:tc:acal:1.0:function:rfc822Name-intersection",
    "rfc822NameUnion":               "urn:oasis:names:tc:acal:1.0:function:rfc822Name-union",
    # --- Higher-order bag functions ---
    "anyOf":                         "urn:oasis:names:tc:acal:1.0:function:any-of",
    "allOf":                         "urn:oasis:names:tc:acal:1.0:function:all-of",
    "anyOfAny":                      "urn:oasis:names:tc:acal:1.0:function:any-of-any",
    "allOfAny":                      "urn:oasis:names:tc:acal:1.0:function:all-of-any",
    "anyOfAll":                      "urn:oasis:names:tc:acal:1.0:function:any-of-all",
    "allOfAll":                      "urn:oasis:names:tc:acal:1.0:function:all-of-all",
    "map":                           "urn:oasis:names:tc:acal:1.0:function:map",
    # --- Match functions ---
    "x500NameMatch":                 "urn:oasis:names:tc:acal:1.0:function:x500Name-match",
    "rfc822NameMatch":               "urn:oasis:names:tc:acal:1.0:function:rfc822Name-match",
    "stringRegexpMatch":             "urn:oasis:names:tc:acal:1.0:function:string-regexp-match",
    "anyURIRegexpMatch":             "urn:oasis:names:tc:acal:1.0:function:anyURI-regexp-match",
    "ipAddressRegexpMatch":          "urn:oasis:names:tc:acal:1.0:function:ipAddress-regexp-match",
    "dnsNameRegexpMatch":            "urn:oasis:names:tc:acal:1.0:function:dnsName-regexp-match",
    "rfc822NameRegexpMatch":         "urn:oasis:names:tc:acal:1.0:function:rfc822Name-regexp-match",
    "x500NameRegexpMatch":           "urn:oasis:names:tc:acal:1.0:function:x500Name-regexp-match",
    # --- XPath functions (noted: the xpath type is not mapped to the XPath profile's) ---
    "xpathNodeCount":                "urn:oasis:names:tc:acal:1.0:function:xpath-node-count",
    "xpathNodeEqual":                "urn:oasis:names:tc:acal:1.0:function:xpath-node-equal",
    "xpathNodeMatch":                "urn:oasis:names:tc:acal:1.0:function:xpath-node-match",
}

_ACAL_DATATYPE = "urn:oasis:names:tc:acal:1.0:data-type:"
_ACAL_STRING_DATATYPE = _ACAL_DATATYPE + "string"

# ALFA declares a datatype by short name (`type = boolean`); ACAL identifies it by URN.
# Every name here was checked to exist as urn:oasis:names:tc:acal:1.0:data-type:<name>.
# Two ALFA type names are deliberately absent:
#   `xpath` — not mapped to the XPath profile's xpathExpression; reported by _process_attribute;
#   `bag`   — a cardinality modifier, stripped at declaration time and never a DataType.
_ALFA_DATATYPE_NAMES: frozenset[str] = frozenset({
    "string", "boolean", "integer", "double", "date", "dateTime", "time",
    "dayTimeDuration", "yearMonthDuration", "anyURI", "dnsName", "ipAddress",
    "x500Name", "rfc822Name", "hexBinary", "base64Binary",
})


def _apply_return_type(fn_id: str) -> str | None:
    """Datatype an Apply yields, where the function's own name settles it.

    Only shapes whose return type is unambiguous from the ACAL function name are read:
    ``<type>-one-and-only`` yields that type, ``<type>-bag-size`` yields integer, and
    ``<type>-from-string`` yields that type. Anything else returns None rather than a guess.
    """
    tail = fn_id.rsplit(":", 1)[-1]
    if tail.endswith("-bag-size"):
        return "integer"
    for suffix in ("-one-and-only", "-from-string"):
        if tail.endswith(suffix):
            candidate = tail[: -len(suffix)]
            if candidate in _EQUALITY_TYPES:
                return candidate
    return None




def _operand_datatype(node: Any) -> tuple[str | None, bool]:
    """(datatype, is_declared) for a comparison operand.

    ``is_declared`` marks evidence that settles the type — a designator's declared
    DataType, a resolvable function return type, or a non-string literal. A bare string
    literal is *not* declarative: ALFA compares string literals against several datatypes,
    so it must not override the other operand's declared type.
    """
    if not isinstance(node, dict):
        return None, False
    if "AttributeDesignator" in node:
        return node["AttributeDesignator"].get("DataType") or None, True
    if "Apply" in node:
        return _apply_return_type(node["Apply"].get("FunctionId", "")), True
    if "Value" in node:
        value = node["Value"]
        # bool before int: bool is a subclass of int in Python.
        if isinstance(value, bool):
            return "boolean", True
        if isinstance(value, int):
            return "integer", True
        if isinstance(value, float):
            return "double", True
        if isinstance(value, str):
            return "string", False
    return None, False


# ---------------------------------------------------------------------------
# Symbol table
# ---------------------------------------------------------------------------


@dataclass
class _AttributeDecl:
    id: str       # full AttributeId (URN or qualified name)
    category: str  # ACAL category URN
    type: str      # "string", "integer", etc.  ("" if unknown)
    is_bag: bool


@dataclass
class _SymbolTable:
    namespace_parts: list[str] = field(default_factory=list)
    attributes: dict[str, _AttributeDecl] = field(default_factory=dict)
    obligations: dict[str, str] = field(default_factory=dict)
    advice: dict[str, str] = field(default_factory=dict)
    # id(Tree.meta) of each policy_decl/policyset_decl node -> the namespace path
    # enclosing it. Tree.meta is the same object across the symbol-collection pass
    # and the transform pass (both walk the one parse tree), so its identity is a
    # stable key even though Transformer processes bottom-up and can't otherwise
    # tell a policy_decl which namespace it's nested in.
    decl_namespace: dict[int, list[str]] = field(default_factory=dict)
    # The full dotted name of every policy and policyset declared, in the main file and in
    # every --include file. A reference to a policy in another file resolves against these,
    # the way an ALFA compiler compiles files together.
    policy_names: set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# Post-processing: synthesize anonymous Rule IDs
# ---------------------------------------------------------------------------


def _bundle_policies(doc: dict) -> list[dict]:
    """Top-level policies, whether the document is a Bundle or a bare Policy."""
    if "Bundle" in doc:
        return doc["Bundle"].get("Policy", [])
    if "Policy" in doc:
        return [doc["Policy"]]
    return []


def _walk_policy_refs(node: Any, out: list[dict]) -> None:
    """Collect every PolicyReference object anywhere in the document."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "PolicyReference" and isinstance(value, dict):
                out.append(value)
            else:
                _walk_policy_refs(value, out)
    elif isinstance(node, list):
        for item in node:
            _walk_policy_refs(item, out)


def _all_policy_ids(node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        pid = node.get("PolicyId")
        if isinstance(pid, str):
            out.add(pid)
        for value in node.values():
            _all_policy_ids(value, out)
    elif isinstance(node, list):
        for item in node:
            _all_policy_ids(item, out)


def _resolve_policy_references(
    doc: dict, strict: bool = False, declared: frozenset[str] | set[str] = frozenset()
) -> dict:
    """Rewrite relative cross-references to the PolicyId they actually name.

    ALFA resolves a reference relative to its enclosing namespace: inside
    ``namespace aerospace``, the statement ``globalchecks`` names
    ``aerospace.globalchecks``. The transformer records the reference as written, so a
    relative reference would otherwise point at a PolicyId no policy in the document has
    — a dangling reference the ACAL schema does not reject (an Id is just a URI).

    Resolution is by unique suffix match against the real PolicyIds, and against
    ``declared``, the policies the main file and its ``--include`` files declare. That
    handles the relative and already-qualified forms without needing namespace context
    here, and lets a reference name a policy in another file.

    A reference that resolves to nothing is a loss note, and an error under ``--strict``.
    It is left as written, and qualified like any policy id, but the reader cannot tell
    a namespace-relative reference (``records`` inside ``axiomatics.demo``) from an
    absolute one (``aerospace.aerospace``), so the result may not match the PolicyId its
    target gets. Passing the defining file with ``--include`` resolves it.
    """
    known: set[str] = set(declared)
    _all_policy_ids(doc, known)
    refs: list[dict] = []
    _walk_policy_refs(doc, refs)

    for ref in refs:
        name = ref.get("Id")
        if not isinstance(name, str) or name in known:
            continue
        candidates = sorted(pid for pid in known if pid.endswith("." + name))
        if len(candidates) == 1:
            ref["Id"] = candidates[0]
        elif not candidates:
            msg = (
                f"Policy reference {name!r} names no policy in this file or its --include "
                "files. It was kept as written, so it may not match the PolicyId its target "
                "gets; pass the file that defines it with --include."
            )
            if strict:
                raise ALFAUnsupportedFeatureError(msg)
            warnings.warn(msg, UserWarning, stacklevel=3)
        else:
            msg = (
                f"Policy reference {name!r} is ambiguous — it matches {candidates}. "
                "Qualify the reference in the source to disambiguate."
            )
            if strict:
                raise ALFAUnsupportedFeatureError(msg)
            warnings.warn(msg, UserWarning, stacklevel=3)
    return doc


def _designate_bundle_entry_point(doc: dict, strict: bool = False) -> dict:
    """Name the policy that decides, per ADR-0004 (docs/design/0004-unambiguous-output.md).

    ``Bundle.Policy[]`` is a definition pool; ``Bundle.PolicyReference`` names the entry
    point. Without it, a multi-policy Bundle is schema-valid but does not say which policy
    is the decision. ALFA has no explicit "main policy" declaration, so the entry point is
    inferred structurally: the one top-level policy that nothing else references.

    No Version is emitted on the reference. ALFA has no policy-version syntax, and Version
    on a reference is an optional *match* pattern — omitting it matches any version, which
    is the faithful reading of a language that does not express versions at all.
    """
    bundle = doc.get("Bundle")
    if not isinstance(bundle, dict) or "PolicyReference" in bundle:
        return doc
    policies = bundle.get("Policy", [])
    if len(policies) < 2:
        return doc  # a single policy is the decision by construction

    top_ids = [p["PolicyId"] for p in policies if isinstance(p.get("PolicyId"), str)]
    refs: list[dict] = []
    _walk_policy_refs(bundle, refs)
    referenced = {r["Id"] for r in refs if isinstance(r.get("Id"), str)}
    roots = [pid for pid in top_ids if pid not in referenced]

    if len(roots) == 1:
        bundle["PolicyReference"] = {"Id": roots[0]}
        return doc

    detail = (
        f"none of them are unreferenced (a reference cycle): {top_ids}"
        if not roots else
        f"these are all unreferenced: {roots}"
    )
    msg = (
        f"Cannot determine which policy decides — {detail}. The Bundle is a definition pool "
        "with no entry point, so which policy produces the decision is undefined. Give the "
        "source a single top-level policyset that references the others."
    )
    if strict:
        raise ALFAUnsupportedFeatureError(msg)
    warnings.warn(msg, UserWarning, stacklevel=3)
    return doc


def _normalize_datatypes(node: Any) -> None:
    """Rewrite ALFA short-name DataTypes as ACAL data-type URNs, in place.

    Runs as a post-pass rather than at emission because the reader's own type logic keys
    off the ALFA short names — typed comparison selection (`_operand_datatype`) and bag
    function selection (`_bags.lift`, by type name) both look up `boolean`, `double` and friends.
    Normalizing at emission would force every one of those consumers to parse URNs back
    into short names.

    A DataType resolving to the ACAL default is dropped rather than restated, matching the
    XACML reader's ``optional_datatype()`` and the convention in ``test_attribute_omits_datatype``:
    the schema already defaults DataType to string, so spelling it out adds bytes, not meaning.

    Values that already contain ``:`` are left alone, so this is idempotent, and an
    unrecognized short name (``xpath``) passes through — its lack of an ACAL equivalent was
    already reported when the attribute was declared.
    """
    if isinstance(node, dict):
        dtype = node.get("DataType")
        if isinstance(dtype, str) and ":" not in dtype and dtype in _ALFA_DATATYPE_NAMES:
            if dtype == "string":
                del node["DataType"]
            else:
                node["DataType"] = _ACAL_DATATYPE + dtype
        for value in node.values():
            _normalize_datatypes(value)
    elif isinstance(node, list):
        for item in node:
            _normalize_datatypes(item)


def _synthesize_rule_ids(doc: dict) -> dict:
    if "Policy" in doc:
        _fill_rule_ids(doc["Policy"])
    elif "Bundle" in doc:
        for policy in doc["Bundle"].get("Policy", []):
            _fill_rule_ids(policy)
    return doc


def _fill_rule_ids(policy: dict) -> None:
    """Name each anonymous rule `rule_<n>`, skipping any Id a named rule in the policy has.

    A rule Id is a local identifier, unique within its policy, so it needs no policy prefix,
    and it must not carry one: a PolicyId may contain `:` or be a whole URI, neither of which
    a local identifier admits.
    """
    entries = policy.get("CombinerInput", [])
    taken = {e["Rule"]["Id"] for e in entries if "Rule" in e and "Id" in e["Rule"]}
    counter = 0
    for entry in entries:
        if "Rule" in entry:
            rule = entry["Rule"]
            if "Id" not in rule:
                while f"rule_{counter}" in taken:
                    counter += 1
                rule["Id"] = f"rule_{counter}"
                taken.add(rule["Id"])
        elif "Policy" in entry:
            _fill_rule_ids(entry["Policy"])


# ---------------------------------------------------------------------------
# Content-sniff helper
# ---------------------------------------------------------------------------

_UTF8_BOM = b"\xef\xbb\xbf"
_C_LINE_COMMENT = re.compile(r"//[^\n]*")
_C_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


def _looks_like_alfa(chunk: bytes) -> bool:
    """Return True if chunk looks like an ALFA document."""
    text = chunk.lstrip(_UTF8_BOM).decode("utf-8", errors="replace")
    text = _C_LINE_COMMENT.sub("", text)
    text = _C_BLOCK_COMMENT.sub("", text)
    text = text.lstrip()
    if not text:
        return False
    m = re.match(r"([a-zA-Z_][a-zA-Z0-9_]*)", text)
    if m is None:
        return False
    word = m.group(1)
    if word not in ("namespace", "import"):
        return False
    rest = text[len(word):].lstrip()
    # "namespace:" is a YAML key — not ALFA
    return not rest.startswith(":")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------




def symbol_table_as_dict(st: _SymbolTable) -> dict[str, Any]:
    """Project the symbol table into plain JSON-able data.

    ALFA declarations do not survive conversion. An attribute declaration binds four
    facts — short name, `id`, `category`, `type` — and the transformer spends three of
    them: it resolves the short name away and stamps category and datatype onto every
    referencing `AttributeDesignator`. The binding itself is gone, and with it the only
    record that the source ever used a name rather than a URN.

    This projection is what a future ALFA writer would need to put the declarations back.
    It preserves; it does not restore. There is no ALFA writer today
    (`languages.py`: ALFA is ``can_write=False``), so nothing consumes it yet beyond
    ``--provenance``.

    Only what the symbol table actually holds is projected: attribute, obligation and
    advice declarations. ALFA's category, type, function and combining-algorithm
    declarations are parsed and discarded during collection, so they are absent here —
    a gap in the reader, not in the container carrying this.

    Returns an empty dict when the source declared nothing, so callers can treat "no
    declarations" and "nothing worth recording" as the same falsy case.
    """
    attributes = {
        name: {"id": d.id, "category": d.category, "type": d.type, "is_bag": d.is_bag}
        for name, d in st.attributes.items()
    }
    if not (attributes or st.obligations or st.advice):
        return {}

    data: dict[str, Any] = {}
    # The namespace is only meaningful alongside declarations that sit in it.
    if st.namespace_parts:
        data["namespace"] = ".".join(st.namespace_parts)
    if attributes:
        data["attributes"] = attributes
    if st.obligations:
        data["obligations"] = dict(st.obligations)
    if st.advice:
        data["advice"] = dict(st.advice)
    return data


def _dump_symbol_table(st: _SymbolTable) -> None:
    import json as _json
    import sys as _sys
    print("=== ALFA symbol table ===", file=_sys.stderr)
    print(_json.dumps(symbol_table_as_dict(st), indent=2), file=_sys.stderr)
    print("=========================", file=_sys.stderr)


def _parser():
    """The lark-dependent half of this importer, or an install hint if lark is missing."""
    try:
        from . import _alfa_parser
    except ImportError as exc:
        if (exc.name or "").split(".")[0] != "lark":
            raise
        raise ALFAUnsupportedFeatureError(
            "Reading ALFA policies requires the 'lark' package. "
            "Install it with:  pip install 'acal-core[alfa]'"
        ) from exc
    return _alfa_parser


def load(
    path: str,
    strict: bool = False,
    include: Sequence[str] = (),
    debug: bool = False,
    fail_closed: bool = False,
) -> dict[str, Any]:
    """Parse an ALFA policy file and return a neutral ACAL dict.

    include: zero or more additional ALFA files (attribute registries, standard
    namespaces) whose symbol tables are merged before the main file is converted.
    These files contribute only to symbol resolution; no output is generated from
    them.  This mirrors how real ALFA compilers handle separate attribute-registry
    files and ``import`` statements.

    debug: if True, dump the combined symbol table to stderr before transforming.
    Useful for troubleshooting shorthand resolution or namespace issues.
    """
    return load_with_symbols(
        path, strict=strict, include=include, debug=debug, fail_closed=fail_closed
    )[0]


def load_with_symbols(
    path: str,
    strict: bool = False,
    include: Sequence[str] = (),
    debug: bool = False,
    fail_closed: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """`load`, but also returning the declarations the conversion consumed.

    Same document, plus the projection described in `symbol_table_as_dict`. Split from
    `load` rather than folded into it because the symbol table is a fact about the
    *source*, not about the ACAL document — most callers want the document alone, and
    widening the common return type to make one caller happy would be the wrong trade.
    """
    p = _parser()
    combined = _SymbolTable()

    for inc_path in include:
        with open(inc_path, encoding="utf-8") as fh:
            inc_source = fh.read()
        try:
            inc_tree = p._PARSER.parse(inc_source)
        except p.UnexpectedInput as exc:
            raise p._syntax_error(f"include file {inc_path!r}", exc) from exc
        p._merge_into(combined, p._collect_symbols(inc_tree, strict=strict))

    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    try:
        tree = p._PARSER.parse(source)
    except p.UnexpectedInput as exc:
        raise p._syntax_error(f"ALFA file {path!r}", exc) from exc

    p._merge_into(combined, p._collect_symbols(tree, strict=strict))

    if debug:
        _dump_symbol_table(combined)

    try:
        doc = p.AlfaTransformer(combined, strict=strict, fail_closed=fail_closed).transform(tree)
    except p.VisitError as exc:
        cause = exc.__context__
        if isinstance(cause, (ALFASyntaxError, ALFAUnsupportedFeatureError)):
            raise cause from None
        raise
    if not doc:
        raise ALFANoPolicyError(
            f"ALFA file {path!r} contains no policy or policyset; it is a declaration "
            "library. Pass it with --include when converting the policy that uses it."
        )
    doc = _synthesize_rule_ids(doc)
    # Order matters: references must be resolved to real PolicyIds before the entry point
    # can be inferred, since inference asks which top-level policy nothing references.
    doc = _resolve_policy_references(doc, strict=strict, declared=combined.policy_names)
    doc = _designate_bundle_entry_point(doc, strict=strict)
    # Must stay outside the transformer: the type logic in cmp_expr matches ALFA short
    # names, so normalizing at the designator instead would make every lookup miss and
    # silently fall back to string-equal. Position among the post-passes does not matter.
    _normalize_datatypes(doc)
    _superseded_block_names(doc, strict)
    return doc, symbol_table_as_dict(combined)


def _superseded_block_names(doc: dict, strict: bool) -> None:
    """ALFA's regular expressions are XACML's (XML Schema 1.0): a literal pattern that uses a
    Unicode 3.1 block name ACAL's Unicode does not define is written in current names
    (``_regex_blocks``), a content change refused under --strict."""
    from ..report import ContentChangeWarning
    from ._regex_blocks import SupersededBlockError, leftover_note, note, rewrite_policy

    def report(old: str, new: str) -> None:
        msg = note(old, new)
        if strict:
            raise ALFAUnsupportedFeatureError(f"{msg} Refused under --strict.")
        warnings.warn(ContentChangeWarning(msg, "regular expression", old, new), stacklevel=4)

    def leftover(text: str) -> None:
        msg = leftover_note(text)
        if strict:
            raise ALFAUnsupportedFeatureError(f"{msg} Refused under --strict.")
        warnings.warn(msg, UserWarning, stacklevel=4)
    try:
        rewrite_policy(doc, report, leftover)
    except SupersededBlockError as exc:
        raise ALFAUnsupportedFeatureError(str(exc)) from None
