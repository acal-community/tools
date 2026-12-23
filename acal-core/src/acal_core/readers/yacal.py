"""Read a YACAL document into the document model.

A native ``application/yaml`` Body (ACAL Core 7.36) is not constructed: it is kept as the YAML
text of its node graph (:class:`acal_core.content.NativeYaml`), so that every scalar keeps its
text through a conversion, a number too large to construct included ("for YAML, the same node
graph"). Its keys must be unique (YAML 1.2.2 3.2.1.1, compared as the YACAL reader compares them),
and it holds no explicit tag, anchor or alias (YACAL). Everything else is constructed as before.
"""
import io

import ruamel.yaml
from ruamel.yaml.nodes import MappingNode, ScalarNode, SequenceNode

from ..content import DEFAULT_MEDIA, NativeYaml, yaml_presentation, yaml_text_of_node


class YACALContentError(ValueError):
    """A native YAML Body the YACAL representation does not allow."""


def load(path: str, strict: bool = False) -> dict:
    """Load a YACAL document. The strict parameter is accepted for API
    compatibility with the XACML reader but is currently a no-op.
    """
    yaml = ruamel.yaml.YAML()
    with open(path, encoding="utf-8") as fh:
        root = yaml.compose(fh)
    if root is None:
        return None
    bodies: dict[str, NativeYaml] = {}
    _set_aside_yaml_bodies(root, bodies)
    data = yaml.constructor.construct_document(root)
    return _to_plain(data, bodies)


def _scalar(node, key: str):
    if isinstance(node, MappingNode):
        for k, v in node.value:
            if isinstance(k, ScalarNode) and k.value == key:
                return k, v
    return None, None


def _set_aside_yaml_bodies(node, bodies: dict) -> None:
    """Replace each native application/yaml Body node by a placeholder, recording its text."""
    if isinstance(node, MappingNode):
        for key, value in node.value:
            if isinstance(key, ScalarNode) and key.value == "Content":
                for content in (value.value if isinstance(value, SequenceNode) else [value]):
                    _set_aside(content, bodies)
            else:
                _set_aside_yaml_bodies(value, bodies)
    elif isinstance(node, SequenceNode):
        for value in node.value:
            _set_aside_yaml_bodies(value, bodies)


def _set_aside(content, bodies: dict) -> None:
    if not isinstance(content, MappingNode):
        return
    _, media = _scalar(content, "MediaType")
    _, encoding = _scalar(content, "Encoding")
    effective = (media.value.split(";", 1)[0].strip().lower()
                 if isinstance(media, ScalarNode) else DEFAULT_MEDIA["yacal"] if media is None else None)
    key, body = _scalar(content, "Body")
    if (effective != DEFAULT_MEDIA["yacal"] or encoding is not None
            or not isinstance(body, (MappingNode, SequenceNode))):
        return
    text = yaml_text_of_node(body)
    feature = yaml_presentation(text)
    if feature:
        raise YACALContentError(
            f"A native application/yaml Body holds {feature}, which YACAL does not allow there "
            "(ACAL Core 7.36).")
    from acal_rules import yaml_core
    repeated = yaml_core.repeated_key(list(ruamel.yaml.YAML().parse(io.StringIO(text))))
    if repeated is not None:
        raise YACALContentError(
            f"A native application/yaml Body has a mapping that repeats the key {repeated!r} "
            "(YAML 1.2.2 Section 3.2.1.1).")
    marker = f"\x00acal-native-yaml-{len(bodies)}\x00"
    bodies[marker] = NativeYaml(text)
    placeholder = ScalarNode("tag:yaml.org,2002:str", marker,
                             start_mark=body.start_mark, end_mark=body.end_mark)
    content.value = [(k, placeholder) if k is key else (k, v) for k, v in content.value]


def _to_plain(obj, bodies: dict):
    """Recursively convert ruamel.yaml CommentedMap/CommentedSeq to plain dict/list, and put the
    native YAML Bodies back in place of their placeholders."""
    if isinstance(obj, dict):
        return {k: _to_plain(v, bodies) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_plain(v, bodies) for v in obj]
    if isinstance(obj, str) and obj in bodies:
        return bodies[obj]
    return obj
