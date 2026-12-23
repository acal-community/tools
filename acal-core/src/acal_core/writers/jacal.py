import sys

from acal_rules.json_text import dumps


def dump(data: dict, stream=None) -> None:
    """Write *data* as JACAL: ``json.dumps(data, indent=2)``, except that a number kept as its
    exact text (a JsonNumber, in a Content Body) is written as that text (ACAL Core 7.36)."""
    if stream is None:
        stream = sys.stdout
    stream.write(dumps(data, indent=2))
    stream.write("\n")
