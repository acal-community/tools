from acal_rules import json_text


def load(path: str, strict: bool = False) -> dict:
    """Load a JACAL document. An object that repeats a name is refused (JACAL 5.2, ACAL Core
    7.1.1 and 7.36): ``json_text.DuplicateName`` names it. The strict parameter is accepted for
    API compatibility with the XACML reader but is currently a no-op.
    """
    with open(path, encoding="utf-8") as fh:
        return json_text.loads(fh.read())
