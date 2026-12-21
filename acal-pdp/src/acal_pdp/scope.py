"""Variable scopes (Sections 7.13, 7.25, 8.8) and policy and shared-variable parameters (7.6).

A ``Binding`` evaluates its expression the first time it is referenced and keeps the result, a
value or an Indeterminate, for every later reference in the same evaluation (Section 8.8: "the
value of an ExpressionType object remains the same for the entire policy evaluation"). A
reference reached again while its own value is being computed is circular (Section 8.8).
"""
from __future__ import annotations

from typing import Any, Callable

from .errors import Indeterminate, processing_error


class Binding:
    _UNSET = object()

    def __init__(self, name: str, compute: Callable[[], Any]) -> None:
        self.name = name
        self._compute = compute
        self._value: Any = Binding._UNSET
        self._error: Indeterminate | None = None
        self._active = False

    def get(self) -> Any:
        if self._error is not None:
            raise self._error
        if self._value is not Binding._UNSET:
            return self._value
        if self._active:
            raise processing_error(f"The variable {self.name} refers to itself (a circular reference).")
        self._active = True
        try:
            self._value = self._compute()
        except Indeterminate as exc:
            self._error = exc
            raise
        finally:
            self._active = False
        return self._value


class Scope:
    def __init__(self, parent: "Scope | None" = None) -> None:
        self.parent = parent
        self.bindings: dict[str, Binding] = {}

    def bind(self, name: str, compute: Callable[[], Any]) -> None:
        self.bindings[name] = Binding(name, compute)

    def lookup(self, name: str) -> Binding | None:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.bindings:
                return scope.bindings[name]
            scope = scope.parent
        return None
