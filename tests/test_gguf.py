"""Preflight bad offline files before sending the payload to the model service."""
from io import BytesIO
from struct import pack

import pytest

from app.common.gguf import validate_gguf


def _text(value):
    return pack("<Q", len(value)) + value


def _sample(extra=b"", *, arch=b"qwen2", version=3):
    meta = _text(b"general.architecture") + pack("<I", 8) + _text(arch) + extra
    header = pack("<4sIQQ", b"GGUF", version, 1, 1 + bool(extra)) + meta
    header += _text(b"token_embd.weight") + pack("<IQQIQ", 2, 256, 2, 12, 0)
    return header + bytes(-len(header) % 32) + bytes(288)  # two Q4_K blocks


@pytest.mark.parametrize("version", [2, 3])
def test_preflight_rewinds_before_import(version):
    file = _sample(_text(b"tokenizer.ggml.tokens") + pack("<IIQ", 9, 8, 1) + _text(b"word"), version=version)
    stream = BytesIO(file)
    stream.seek(0, 2)
    validate_gguf(stream, len(file))
    assert stream.tell() == 0


@pytest.mark.parametrize(("file", "message"), [
    (b"", "GGUF"),
    (b"zip file".ljust(200), "GGUF"),
    (_sample(version=1), "版本"),
    (_sample()[:-1], "完整"),
    (_sample(arch=b"nomic-bert"), "向量"),
    (_sample(_text(b"general.type") + pack("<I", 8) + _text(b"adapter")), "适配"),
    (_sample(_text(b"split.count") + pack("<IH", 2, 2)), "分片"),
    (_sample(_text(b"tokenizer.ggml.tokens") + pack("<IIQ", 9, 8, 2**63)), "GGUF"),
    (pack("<4sIQQQ", b"GGUF", 3, 1, 1, 2**63), "GGUF"),
])
def test_reject_incompatible_file(file, message):
    with pytest.raises(ValueError, match=message):
        validate_gguf(BytesIO(file), len(file))
