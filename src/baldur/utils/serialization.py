"""JSON serialization utilities.

Used across WAL, Audit, Kafka, and Redis hot paths. Every function uses the
stdlib ``json`` module. orjson used to back them when it was installed; it was
dropped because its unpatched memory-safety and key-confusion vulnerabilities
(PYSEC-2026-4403 to PYSEC-2026-4406) are reachable from data stored here.

Functions:
    fast_dumps:           Fast serialization → bytes (for file/network I/O)
    fast_dumps_str:       Fast serialization → str (for Redis/API)
    fast_canonical_dumps: Deterministic serialization → bytes (for hash computation)
    fast_dumps_pretty:    Pretty-printed serialization → str (for CLI/debug only)
    fast_loads:           Fast deserialization (accepts bytes or str)

Usage:
    from baldur.utils.serialization import fast_dumps, fast_loads

    encoded = fast_dumps(data)        # bytes
    decoded = fast_loads(encoded)     # dict
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from enum import Enum
from typing import Any
from uuid import UUID

__all__ = [
    "fast_dumps",
    "fast_dumps_str",
    "fast_dumps_str_compact",
    "fast_canonical_dumps",
    "fast_dumps_pretty",
    "fast_loads",
    "FAST_JSON_AVAILABLE",
]

# Kept for callers that read it. No accelerated backend is used any more.
FAST_JSON_AVAILABLE = False


def _encode_common_types(value: Any) -> Any:
    """``default=`` hook used when the caller passes none.

    Covers the non-JSON types callers could already store without a hook while
    orjson was installed, in the same form. Anything else raises ``TypeError``.
    """
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if is_dataclass(value) and not isinstance(value, type):
        return {
            f.name: getattr(value, f.name)
            for f in fields(value)
            if not f.name.startswith("_")
        }
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def fast_dumps(
    obj: Any,
    *,
    default: Callable[[Any], Any] | None = None,
) -> bytes:
    """Compact JSON serialization (returns bytes).

    For file/network I/O paths (WAL, Kafka, HTTP).

    Args:
        obj: Object to serialize.
        default: Serializer for non-standard types (e.g., ``str``). When
            omitted, enums, dates, times, UUIDs and dataclasses are encoded.

    Returns:
        UTF-8 encoded JSON bytes.
    """
    return json.dumps(
        obj,
        separators=(",", ":"),
        default=default or _encode_common_types,
        ensure_ascii=False,
    ).encode("utf-8")


def fast_loads(data: bytes | str) -> Any:
    """JSON deserialization.

    Args:
        data: JSON bytes or string.

    Returns:
        Deserialized Python object.
    """
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    return json.loads(data)


def fast_dumps_pretty(
    obj: Any,
    *,
    default: Callable[[Any], Any] | None = None,
) -> str:
    """Pretty-printed JSON for CLI/debug output only.

    NOT for hot paths.

    Args:
        obj: Object to serialize.
        default: Serializer for non-standard types, as in :func:`fast_dumps`.

    Returns:
        Indented JSON string.
    """
    return json.dumps(
        obj, indent=2, default=default or _encode_common_types, ensure_ascii=False
    )


def fast_dumps_str(
    obj: Any,
    *,
    default: Callable[[Any], Any] | None = None,
) -> str:
    """Fast JSON serialization (returns str).

    For Redis storage, API responses, pub/sub.

    Args:
        obj: Object to serialize.
        default: Fallback serializer for non-standard types.

    Returns:
        JSON string.
    """
    return fast_dumps(obj, default=default).decode("utf-8")


def fast_dumps_str_compact(
    data: dict[str, Any],
    *,
    defaults: dict[str, Any],
    default: Callable[[Any], Any] | None = None,
) -> str:
    """Encode dict with default-valued keys dropped (top level only).

    Keys whose value compares equal to the matching entry in ``defaults``
    are omitted before encoding. The decode-side dataclass is responsible
    for restoring dropped fields via its own defaults — no marker is
    written, so the decoded shape exactly matches a non-compact decode.

    Recursion is intentionally not performed: nested dict/list values are
    encoded as-is. Storage savings come from omitting top-level field
    names whose values are typically empty (snapshot_data={}, error_code='').
    """
    filtered = {k: v for k, v in data.items() if k not in defaults or v != defaults[k]}
    return fast_dumps_str(filtered, default=default)


def fast_canonical_dumps(
    obj: Any,
    *,
    default: Callable[[Any], Any] | None = None,
) -> bytes:
    """Deterministic JSON serialization for hash computation.

    Guarantees: sort_keys + compact separators + ensure_ascii=False + UTF-8.
    For hash chains, Merkle trees, checksums, idempotency keys.

    ALWAYS uses stdlib json.dumps, and never the encoders above: a change to
    their output must not invalidate stored hash chains or Merkle roots.

    NOT for general serialization — sort_keys has ~20% performance cost.

    Args:
        obj: Object to serialize.
        default: Fallback serializer for non-standard types.

    Returns:
        UTF-8 encoded deterministic JSON bytes.
    """
    return json.dumps(
        obj,
        sort_keys=True,
        default=default,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
