import io
import math
import re
import sys
import uuid

import ruamel.yaml
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from acal_rules.json_text import JsonNumber

from ..content import NativeYaml

# Tokens that stand for native YAML Bodies while the rest of the document is dumped.
_RUN = uuid.uuid4().hex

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


def _represent_json_number(representer, data):
    """A number kept as its exact JSON text (native data of a media type a profile defines)."""
    text = str.__str__(data)
    tag = "tag:yaml.org,2002:int" if not any(c in text for c in ".eE") else "tag:yaml.org,2002:float"
    return representer.represent_scalar(tag, text)


_yaml.representer.add_representer(JsonNumber, _represent_json_number)


def _set_aside_native_yaml(node, bodies: dict):
    """*node* with each native YAML Body replaced by a unique plain token, recorded in *bodies*."""
    if isinstance(node, NativeYaml):
        token = f"acal-native-yaml-{_RUN}-{len(bodies)}"
        bodies[token] = str.__str__(node)
        return token
    if isinstance(node, dict):
        return {k: _set_aside_native_yaml(v, bodies) for k, v in node.items()}
    if isinstance(node, list):
        return [_set_aside_native_yaml(v, bodies) for v in node]
    return node


def _splice(text: str, bodies: dict) -> str:
    """Put each native YAML Body's text where its token stands, as the value of its Body key: the
    node graph as it was read, never constructed (ACAL Core 7.36: "the same node graph")."""
    for token, body in bodies.items():
        at = text.index(f"Body: {token}\n")
        line_start = text.rfind("\n", 0, at) + 1
        indent = " " * (at - line_start + 2)
        lines = body.rstrip("\n").split("\n")
        if len(lines) == 1 and lines[0][:1] in "{[":
            replacement = f"Body: {lines[0]}\n"  # an empty or flow collection stays on the line
        else:
            replacement = "Body:\n" + "".join(f"{indent}{line}\n" if line else "\n" for line in lines)
        text = text[:at] + replacement + text[at + len(f"Body: {token}\n"):]
    return text


def dump(data: dict, stream=None) -> None:
    if stream is None:
        stream = sys.stdout
    bodies: dict[str, str] = {}
    prepared = _set_aside_native_yaml(_quote_uris(data), bodies)
    if not bodies:
        _yaml.dump(prepared, stream)
        return
    buf = io.StringIO()
    _yaml.dump(prepared, buf)
    stream.write(_splice(buf.getvalue(), bodies))
