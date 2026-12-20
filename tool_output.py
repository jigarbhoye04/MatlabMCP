"""Helpers that keep MCP tool results within a predictable size."""

from typing import Any

import numpy as np

DEFAULT_MAX_ELEMENTS = 1000
DEFAULT_MAX_OUTPUT_CHARS = 20000


def bound_text(text: str, max_chars: int) -> dict[str, Any]:
    """Return at most max_chars characters, keeping the beginning and end of longer text."""
    if len(text) <= max_chars:
        return {"text": text, "truncated": False}
    # The marker counts toward the limit, and its length depends on the omitted count.
    kept = max_chars
    while True:
        marker = f"\n... [{len(text) - kept} characters omitted] ...\n"
        next_kept = max_chars - len(marker)
        if next_kept == kept or next_kept < 0:
            break
        kept = next_kept
    if next_kept < 0:
        return {"text": text[:max_chars], "truncated": True, "total_chars": len(text)}
    head = kept // 2
    tail = kept - head
    return {"text": text[:head] + marker + text[len(text) - tail:], "truncated": True, "total_chars": len(text)}


def bound_array(array: np.ndarray, max_elements: int) -> dict[str, Any]:
    """Return a JSON-ready array, or a MATLAB-ordered preview when it is too large."""
    if array.size <= max_elements:
        squeezed = array.squeeze()
        return {"value": squeezed.item() if squeezed.ndim == 0 else squeezed.tolist()}
    return {
        "value": array.ravel(order="F")[:max_elements].tolist(),
        "truncated": True,
        "size": list(array.shape),
        "numel": int(array.size),
    }
