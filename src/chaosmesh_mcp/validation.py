"""Input validation. Rules follow the Chaos Mesh admission webhooks, so bad input
fails here with a clear message instead of reaching the cluster."""

import re

MODES = ("one", "all", "fixed", "fixed-percent", "random-max-percent")
DIRECTIONS = ("to", "from", "both")

_NAME = re.compile(r"[a-z0-9]([-a-z0-9.]*[a-z0-9])?")
_NAMESPACE = re.compile(r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?")
_LABEL_VALUE = re.compile(r"[A-Za-z0-9]([-A-Za-z0-9_.]{0,61}[A-Za-z0-9])?")
_DURATION = re.compile(r"(\d+(?:\.\d+)?(?:ms|us|µs|ns|h|m|s))+")
_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(ms|us|µs|ns|h|m|s)")
_SECONDS = {"h": 3600, "m": 60, "s": 1, "ms": 1e-3, "us": 1e-6, "µs": 1e-6, "ns": 1e-9}


class ValidationError(ValueError):
    """The caller passed an argument that cannot be used."""


def _match(pattern: re.Pattern, value: str, field: str, hint: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValidationError(f"Invalid {field}: {value!r}. {hint}")
    return value


def name(value: str, field: str = "name") -> str:
    return _match(_NAME, value, field, "Use lowercase letters, digits, '-' or '.'.")


def namespace(value: str, field: str = "namespace") -> str:
    return _match(_NAMESPACE, value, field, "Use lowercase letters, digits or '-'.")


def label_value(value: str, field: str = "service") -> str:
    return _match(_LABEL_VALUE, value, field, "It must be a valid Kubernetes label value.")


def parse_duration(value: str, field: str = "duration") -> float:
    """Return a Go-style duration such as '30s' or '1m30s' in seconds."""
    _match(_DURATION, value, field, "Use a format such as '30s', '5m' or '1m30s'.")
    return sum(float(n) * _SECONDS[unit] for n, unit in _DURATION_PART.findall(value))


def experiment_duration(value: str, maximum: str) -> str:
    """An experiment without a duration never stops by itself, so one is mandatory."""
    seconds = parse_duration(value)
    if seconds <= 0:
        raise ValidationError("duration must be greater than zero.")
    if seconds > parse_duration(maximum):
        raise ValidationError(f"duration {value} exceeds the limit {maximum} (CHAOS_MAX_DURATION).")
    return value


def one_of(value: str, allowed: tuple[str, ...], field: str) -> str:
    if value not in allowed:
        raise ValidationError(f"Invalid {field}: {value!r}. Use one of: {', '.join(allowed)}.")
    return value


def percent(value: int | float | str, field: str) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = -1
    if not 0 <= number <= 100:
        raise ValidationError(f"Invalid {field}: {value!r}. It must be between 0 and 100.")
    return str(value)


def positive(value: int, field: str) -> int:
    if value <= 0:
        raise ValidationError(f"{field} must be greater than zero.")
    return value


def mode_spec(mode: str, value: str) -> dict:
    """Return the 'mode' and, where it applies, 'value' fields."""
    one_of(mode, MODES, "mode")
    if mode in ("one", "all"):
        return {"mode": mode}
    if not str(value).isdigit() or int(value) <= 0:
        raise ValidationError(f"mode '{mode}' needs a positive integer in 'value', got {value!r}.")
    if mode != "fixed" and int(value) > 100:
        raise ValidationError(f"mode '{mode}' needs a 'value' between 1 and 100.")
    return {"mode": mode, "value": str(value)}
