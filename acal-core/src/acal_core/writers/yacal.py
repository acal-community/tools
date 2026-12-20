import math
import re
import sys
import ruamel.yaml
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

_yaml = ruamel.yaml.YAML()
_yaml.default_flow_style = False
# Never wrap. ruamel.yaml can fold a long double-quoted scalar straight after an escape such as
# "\t" without a "\" continuation, and a reader then turns that line break into a space: the
# string changes. Whether it happens depends on where the wrap falls, so on indentation depth.
# Writing a hub serialization is lossless, so long lines are the price.
_yaml.width = 2**31 - 1


# A string that starts like an absolute URI. YACAL requires every URI to be quoted (5.1.3) and
# every version (5.3.3); quoting a string that only looks like a URI changes nothing it denotes.
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")


_DT_DOUBLE = "urn:oasis:names:tc:acal:1.0:data-type:double"


def _nonfinite_double(node):
    """The float a typed Double denotes, when it is not finite; None otherwise.

    YACAL writes infinity and not-a-number only as the Core Schema float scalars (.inf, -.inf,
    .nan): it SHALL NOT accept a typed Double whose value is not finite (YACAL 5.4.4.3). A float
    scalar is a Double by itself, so nothing is lost.
    """
    if not (isinstance(node, dict) and set(node) == {"DataType", "Value"}
            and node["DataType"] == _DT_DOUBLE and isinstance(node["Value"], str)):
        return None
    text = node["Value"].strip()
    try:
        value = float({"INF": "inf", "+INF": "inf", "-INF": "-inf", "NaN": "nan"}.get(text, text))
    except ValueError:
        return None
    return None if math.isfinite(value) else value


def _quote_uris(node, key=None):
    if isinstance(node, dict):
        special = _nonfinite_double(node)
        if special is not None:
            return special
        return {k: _quote_uris(v, k) for k, v in node.items()}
    if isinstance(node, list):
        return [_quote_uris(v, key) for v in node]
    if type(node) is str and (key == "Version" or _SCHEME.match(node)):
        return DoubleQuotedScalarString(node)
    return node


def dump(data: dict, stream=None) -> None:
    if stream is None:
        stream = sys.stdout
    _yaml.dump(_quote_uris(data), stream)
