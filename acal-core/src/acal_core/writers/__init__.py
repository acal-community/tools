import io
import sys

from ..languages import WRITE_FORMATS


def write(data: dict, fmt: str, stream=None, source: str | None = None) -> None:
    """Write *data* as *fmt*. Every Content Body is first given *fmt*'s form (ACAL Core 7.36,
    ``acal_core.content``); *source*, the representation the document was read from ("jacal",
    "yacal" or "xacml"), decides an omitted MediaType's meaning, and None keeps it as it is."""
    if fmt not in WRITE_FORMATS:
        raise ValueError(f"Unknown output format: {fmt!r}. Expected one of: {sorted(WRITE_FORMATS)}")
    if stream is None:
        stream = sys.stdout
    from ..content import prepare
    data = prepare(data, fmt, source)
    if fmt == "yacal":
        from . import yacal
        yacal.dump(data, stream)
    elif fmt == "xacml":
        from . import xacml
        xacml.dump(data, stream)
    else:
        from . import jacal
        jacal.dump(data, stream)


def write_to_string(data: dict, fmt: str, source: str | None = None) -> str:
    buf = io.StringIO()
    write(data, fmt, buf, source)
    return buf.getvalue()
