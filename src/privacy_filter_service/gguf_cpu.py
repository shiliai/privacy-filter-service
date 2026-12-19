"""CPU-only privacy-filter.cpp ABI v1 adapter."""

import ctypes as c
import os
import re
import threading
import weakref
from collections import Counter
from collections.abc import Iterable

from .config import ServiceConfig
from .models import LABELS, DetectedSpan, RedactionResult, RedactionSummary


class Entity(c.Structure):
    _fields_ = [("start", c.c_int32), ("end", c.c_int32),
                ("score", c.c_float), ("label", c.c_char_p)]


# As in the hook fallback, cover email missed in long code contexts.
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,63}")


def convert(text: str, raw: bytes, entities: Iterable[Entity]) -> RedactionResult:
    ranges = []
    offset = 0
    for entity in entities:
        label = entity.label.decode("ascii")
        if label not in LABELS or not offset <= entity.start < entity.end <= len(raw):
            raise ValueError("Invalid native privacy span")
        raw[entity.start:entity.end].decode()
        ranges.append((entity.start, entity.end, label))
        offset = entity.end
    ranges.extend((m.start(), m.end(), "private_email") for m in EMAIL.finditer(raw))
    merged = []
    for start, end, label in sorted(ranges):
        if merged and start < merged[-1][1]:
            left, right, previous = merged.pop()
            merged.append((left, max(end, right), previous))
        else:
            merged.append((start, end, label))

    parts, spans = [], []
    offset = pos = 0
    for left, right, label in merged:
        gap = raw[offset:left].decode()
        value = raw[left:right].decode()
        start = pos + len(gap)
        pos = start + len(value)
        placeholder = f"<{label.upper()}>"
        spans.append(DetectedSpan(label=label, start=start, end=pos,
                                  text=value, placeholder=placeholder))
        parts.extend((gap, placeholder))
        offset = right
    parts.append(raw[offset:].decode())
    return RedactionResult(
        text=text, redacted_text="".join(parts), detected_spans=spans,
        summary=RedactionSummary(output_mode="typed", span_count=len(spans),
                                 by_label=Counter(s.label for s in spans)),
    )


class GGUFEngine:
    def __init__(self, config: ServiceConfig):
        self.lock = threading.Lock()
        lib = self.lib = c.CDLL(str(config.gguf_library))
        if lib.pf_abi_version() != 1:
            raise RuntimeError("Unsupported privacy-filter.cpp ABI")
        lib.pf_load.argtypes = [c.c_char_p, c.c_char_p, c.c_int]
        lib.pf_load.restype = c.c_void_p
        lib.pf_last_error.argtypes = [c.c_void_p]
        lib.pf_last_error.restype = c.c_char_p
        lib.pf_free.argtypes = [c.c_void_p]
        lib.pf_free.restype = None
        lib.pf_classify.argtypes = [c.c_void_p, c.c_char_p, c.c_size_t, c.c_float,
                                    c.POINTER(c.POINTER(Entity)), c.POINTER(c.c_size_t)]
        lib.pf_entities_free.argtypes = [c.POINTER(Entity), c.c_size_t]
        lib.pf_entities_free.restype = None
        self.ctx = lib.pf_load(os.fsencode(config.model_path), b"cpu", config.gguf_threads)
        weakref.finalize(self, lib.pf_free, self.ctx)
        if not self.ctx or lib.pf_last_error(self.ctx):
            raise RuntimeError("Cannot initialize GGUF privacy model")

    def redact(self, text: str) -> RedactionResult:
        raw = text.encode()
        out, count = c.POINTER(Entity)(), c.c_size_t()
        # A cancelled asyncio caller can leave its worker running.
        with self.lock:
            try:
                if self.lib.pf_classify(self.ctx, raw, len(raw), 0, c.byref(out), c.byref(count)):
                    raise RuntimeError("Native privacy classification failed")
                return convert(text, raw, out[:count.value] if count.value else [])
            finally:
                self.lib.pf_entities_free(out, count)
