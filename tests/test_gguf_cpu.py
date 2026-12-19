import pytest
from pydantic import ValidationError

from privacy_filter_service.config import Settings
from privacy_filter_service.gguf_cpu import Entity, convert


def test_byte_offsets_are_character_offsets():
    text = "中文 ABC: XYZ"
    result = convert(text, text.encode(), [
        Entity(7, 10, 1, b"secret"), Entity(12, 15, 1, b"secret"),
    ])
    assert result.redacted_text == "中文 <SECRET>: <SECRET>"
    assert result.summary.by_label == {"secret": 2}
    assert [(s.start, s.end) for s in result.detected_spans] == [(3, 6), (8, 11)]


@pytest.mark.parametrize("start,end,label", [
    (1, 3, b"secret"), (0, 4, b"secret"), (0, 3, b"unknown"), (0, 0, b"secret"),
])
def test_invalid_spans_fail_closed(start, end, label):
    with pytest.raises(ValueError):
        convert("中", "中".encode(), [Entity(start, end, 1, label)])


def test_email_union_preserves_partial_detections():
    text = "a@" + "example.test"
    for entities in ([], [Entity(0, 4, 1, b"private_email")]):
        result = convert(text, text.encode(), entities)
        assert result.redacted_text == "<PRIVATE_EMAIL>"
        assert result.summary.span_count == 1


def test_only_native_cpu_allows_large_files():
    service = dict(device="cpu", model_path="/model", gguf_library="/libpf.so",
                   decode_backend="gguf_cpu")
    assert Settings(service=service).hook.max_file_bytes == 262144
    for invalid in (dict(device="cuda"), dict(decode_backend="upstream"),
                    dict(gguf_library=None), dict(decode_mode="argmax")):
        with pytest.raises(ValidationError):
            Settings(service=service | invalid)
