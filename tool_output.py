"""Helpers that keep MCP tool results within a predictable size."""

from typing import Any, Dict

import numpy as np

DEFAULT_MAX_ELEMENTS = 1000
DEFAULT_MAX_OUTPUT_CHARS = 20000


def bound_text(text: str, max_chars: int) -> Dict[str, Any]:
    """Keep the beginning and end of text that exceeds max_chars."""
    if len(text) <= max_chars:
        return {"text": text, "truncated": False}
    marker = f"\n... [{len(text) - max_chars} characters omitted] ...\n"
    head = max_chars // 2
    tail = max_chars - head
    return {"text": text[:head] + marker + text[len(text) - tail:], "truncated": True, "total_chars": len(text)}


def bound_array(array: np.ndarray, max_elements: int) -> Dict[str, Any]:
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
