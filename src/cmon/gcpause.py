"""Pause Python's cyclic garbage collector while an analysis runs (S3 performance, shared by the core,
the web routes and the gap engine).

The analysis allocates many short-lived objects next to a large live heap (the stored alerts, the
report), so the collector's passes, which walk that heap, dominated run time at 30k+ alerts. Reference
counting still frees almost everything; cycles left over are collected when the collector is re-enabled.

``gc.disable()`` is process-wide and the web server is threaded, so the pause is reference-counted: the
first concurrent user records whether the collector was enabled and disables it, and the last one to
leave restores that state. A collector that was already disabled stays disabled. Standard library only.
"""

from __future__ import annotations

import functools
import gc
import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

_lock = threading.Lock()
_depth = 0
_restore = False


@contextmanager
def gc_paused() -> Iterator[None]:
    """Context manager: the collector is disabled while any holder is inside; state restored by the last."""
    global _depth, _restore
    with _lock:
        if _depth == 0:
            _restore = gc.isenabled()
            gc.disable()
        _depth += 1
    try:
        yield
    finally:
        with _lock:
            _depth -= 1
            last = _depth == 0
            if last and _restore:
                gc.enable()
        if last and _restore:
            # P-2/PA-5: the cycles made while paused all sit in the youngest generation; collect it now, so they do
            # not wait for a rare full collection and pile up across requests (cost: the objects made, not the heap)
            gc.collect(0)


def paused(fn: F) -> F:
    """Decorator form of :func:`gc_paused`; the signature is kept (``functools.wraps``)."""
    @functools.wraps(fn)
    def run(*args: Any, **kwargs: Any) -> Any:
        with gc_paused():
            return fn(*args, **kwargs)
    return run  # type: ignore[return-value]


def depth() -> int:
    """How many holders are inside the pause now (for tests and diagnostics)."""
    return _depth
