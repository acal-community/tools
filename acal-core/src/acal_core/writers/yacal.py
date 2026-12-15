import sys
import ruamel.yaml

_yaml = ruamel.yaml.YAML()
_yaml.default_flow_style = False
# Never wrap. ruamel.yaml can fold a long double-quoted scalar straight after an escape such as
# "\t" without a "\" continuation, and a reader then turns that line break into a space: the
# string changes. Whether it happens depends on where the wrap falls, so on indentation depth.
# Writing a hub serialization is lossless, so long lines are the price.
_yaml.width = 2**31 - 1


def dump(data: dict, stream=None) -> None:
    if stream is None:
        stream = sys.stdout
    _yaml.dump(data, stream)
