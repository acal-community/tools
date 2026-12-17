"""Functions whose arguments ACAL swapped relative to XACML, for every reader of a language that
writes them in XACML's order (XACML 1.0-3.0, and ALFA, which compiles to XACML).

ACAL Core 1.0 lists, among its changes from XACML 3.0: "The arguments to each of the following
functions have been swapped". ACAL takes the candidate first and the pattern second (for
`string-ends-with`, "true if the first string ends with the second string"; for
`string-regexp-match`, "the first argument SHALL be a general string and the second argument
SHALL be a regular expression"). XACML took the pattern first. A reader that maps such a call to
the ACAL identifier without reordering its arguments converts it into a test of the opposite
thing; for the string-to-string ones nothing else would notice.

The ACAL XPath Profile swapped `xpath-node-match` the same way: candidate node first, ancestor
second, the reverse of XACML 3.0's order.
"""
from __future__ import annotations

_ACAL_FN = "urn:oasis:names:tc:acal:1.0:function:"

SWAPPED_FUNCTIONS = frozenset(
    f"{_ACAL_FN}{name}" for name in (
        "string-starts-with", "anyURI-starts-with", "string-ends-with", "anyURI-ends-with",
        "string-contains", "anyURI-contains", "x500Name-match", "rfc822Name-match",
        "string-regexp-match", "anyURI-regexp-match", "ipAddress-regexp-match",
        "dnsName-regexp-match", "rfc822Name-regexp-match", "x500Name-regexp-match",
    )
)
XPATH_NODE_MATCH = f"{_ACAL_FN}xpath-node-match"


def swapped(acal_function_id: str | None) -> bool:
    """Whether an ACAL function takes its two arguments in the reverse of XACML's order."""
    return acal_function_id in SWAPPED_FUNCTIONS or acal_function_id == XPATH_NODE_MATCH
