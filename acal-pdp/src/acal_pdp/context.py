"""The request context (Sections 7.33 to 7.37, 8.4): the attributes of each category, how a named
attribute matches them (Section 8.4.4, 7.18), and the environment attributes the context handler
supplies (Section 8.4.6, Annex D.7).

Identifiers in the request have already been evaluated to absolute URIs (Section 8.3) by the
loader, so every comparison here is identifier equality, codepoint by codepoint (Section 8.18).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .config import Config
from .errors import Indeterminate, processing_error, syntax_error
from .ids import (
    CURRENT_DATE, CURRENT_DATETIME, CURRENT_TIME, ENVIRONMENT_CATEGORY, STATUS_PROCESSING_ERROR,
    type_name, type_uri,
)
from .values import Value, literal, nfc, parse_lexical, to_json

STRING = type_uri("string")

_ENVIRONMENT = {
    CURRENT_DATETIME: "dateTime",
    CURRENT_DATE: "date",
    CURRENT_TIME: "time",
}


def effective_data_type(attribute: dict) -> str:
    """Section 7.29: an attribute's DataType, or string when it is omitted."""
    dt = attribute.get("DataType")
    return dt if isinstance(dt, str) else STRING


def issuer_matches(wanted: str | None, attribute: dict) -> bool:
    """Section 7.18: an Issuer on the named attribute must match by string-equal; with none, the
    attribute's Issuer is ignored."""
    if wanted is None:
        return True
    actual = attribute.get("Issuer")
    return isinstance(actual, str) and nfc(actual) == nfc(wanted)


def match_values(attributes: list[dict], attribute_id: str, data_type: str,
                 issuer: str | None, config: Config) -> list[Value]:
    """The values of every attribute among *attributes* that the named attribute matches."""
    dt = type_name(data_type)
    out: list[Value] = []
    for attribute in attributes:
        if not isinstance(attribute, dict):
            continue
        if attribute.get("AttributeId") != attribute_id:
            continue
        if effective_data_type(attribute) != data_type:
            continue
        if not issuer_matches(issuer, attribute):
            continue
        if dt is None:
            raise processing_error(f"The data type {data_type} is not supported by this evaluator.")
        for raw in attribute.get("Value") or []:
            value = literal(raw, dt)
            if value.dt != dt:
                raise syntax_error(
                    f"A value of attribute {attribute_id} is of data type {value.dt}, not {dt}.")
            if dt == "integer" and not config.in_interval(value.v):
                # Annex C.2.6: an evaluation that requires an integer outside the interval.
                raise processing_error(
                    f"A value of attribute {attribute_id} is outside the supported integer interval.")
            out.append(value)
    return out


class RequestContext:
    def __init__(self, request: dict, config: Config) -> None:
        self.request = request
        self.config = config
        self.entities: dict[str, dict] = {}
        # Section 7.33: an error found in the request itself, which makes the result
        # Indeterminate before any policy is evaluated.
        self.error: Indeterminate | None = None
        self._cache: dict[tuple, list[Value]] = {}
        self._now = self._clock()

        if request.get("MultiRequests") is not None:
            # Section 7.40: an implementation without the Multiple Decision Profile "MUST
            # generate an Indeterminate response"; the status code is not given (reading R14).
            self.error = processing_error(
                "MultiRequests (the Multiple Decision Profile) is not supported.")
        elif request.get("CombinedDecision") is True:
            # Section 7.33: processing-error.
            self.error = processing_error(
                "CombinedDecision (the Multiple Decision Profile) is not supported.")
        for entity in request.get("RequestEntity") or []:
            category = entity.get("Category")
            if category in self.entities and self.error is None:
                # Section 7.33: without the Multiple Decision Profile, a repeated category is
                # a syntax error.
                self.error = syntax_error(
                    f"The request has more than one RequestEntity of category {category}.")
            self.entities.setdefault(category, entity)

    # -- Section 8.4.6 --------------------------------------------------------------------------

    def _clock(self) -> dict[str, Value]:
        if self.config.now is not None:
            text = self.config.now
        else:
            now = datetime.now(timezone.utc)
            text = now.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
        date_time = parse_lexical("dateTime", text)
        date_part, _, rest = text.partition("T")
        tz = ""
        for marker in ("Z", "+", "-"):
            if marker in rest:
                tz = rest[rest.index(marker):]
                break
        time_part = rest[: len(rest) - len(tz)] if tz else rest
        return {
            "dateTime": date_time,
            "date": parse_lexical("date", date_part + tz),
            "time": parse_lexical("time", time_part + tz),
        }

    # -- Section 8.4.5 --------------------------------------------------------------------------

    def designate(self, category: str, attribute_id: str, data_type: str,
                  issuer: str | None) -> list[Value]:
        """The values of the named attribute in a category. The same bag is returned every time
        it is asked for in one evaluation (Section 8.4.5)."""
        key = (category, attribute_id, data_type, issuer)
        if key not in self._cache:
            entity = self.entities.get(category)
            attributes = (entity or {}).get("RequestAttribute") or []
            values = match_values(attributes, attribute_id, data_type, issuer, self.config)
            if not values and category == ENVIRONMENT_CATEGORY and issuer is None:
                wanted = _ENVIRONMENT.get(attribute_id)
                if wanted is not None and type_name(data_type) == wanted:
                    values = [self._now[wanted]]
            self._cache[key] = values
        return self._cache[key]

    def supplied(self, category: str | None, attribute_id: str, data_type: str) -> bool:
        """Whether the request supplies values for an attribute (Section 8.17.3: a missing-attribute
        detail never lists one it supplies). Matched by category, identifier and data type."""
        entities = ([self.entities.get(category)] if category is not None
                    else list(self.entities.values()))
        for entity in entities:
            for attribute in (entity or {}).get("RequestAttribute") or []:
                if (attribute.get("AttributeId") == attribute_id
                        and effective_data_type(attribute) == data_type):
                    return True
        return False

    # -- Annex C.2.6 ----------------------------------------------------------------------------

    def out_of_interval_integers(self) -> list[str]:
        """The attribute identifiers that hold an integer outside the supported interval."""
        if self.config.integer_interval is None:
            return []
        found: list[str] = []
        for entity in self.entities.values():
            for attribute in entity.get("RequestAttribute") or []:
                if type_name(effective_data_type(attribute)) != "integer":
                    continue
                for raw in attribute.get("Value") or []:
                    try:
                        value = literal(raw, "integer")
                    except Indeterminate:
                        continue
                    if not self.config.in_interval(value.v):
                        found.append(attribute.get("AttributeId"))
        return found

    # -- Section 7.39 ResultEntity --------------------------------------------------------------

    def result_entities(self) -> list[dict]:
        out: list[dict] = []
        for entity in self.request.get("RequestEntity") or []:
            attributes = []
            for attribute in entity.get("RequestAttribute") or []:
                if attribute.get("IncludeInResult") is True:
                    copy = {k: v for k, v in attribute.items() if k != "IncludeInResult"}
                    dt = type_name(effective_data_type(attribute))
                    if dt is not None:
                        try:
                            copy["Value"] = [to_json(literal(raw, dt))
                                             for raw in attribute.get("Value") or []]
                        except Indeterminate:
                            pass  # kept as written
                    attributes.append(copy)
            if attributes:
                result: dict[str, Any] = {"Category": entity.get("Category")}
                if "Id" in entity:
                    result["Id"] = entity["Id"]
                result["Attribute"] = attributes
                out.append(result)
        return out


__all__ = ["RequestContext", "match_values", "effective_data_type", "STATUS_PROCESSING_ERROR"]
