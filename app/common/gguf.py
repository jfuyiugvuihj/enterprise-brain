"""Bounded preflight of a single GGUF model. Ollama checks runtime compatibility."""
from math import prod
from typing import BinaryIO


# Little-endian GGUF v2/v3. Numeric keys and (weights per block, bytes per block)
# follow GGMLQuantizationType / GGML_QUANT_SIZES in llama.cpp/gguf-py/gguf/constants.py.
_BLOCKS = {
    0: (1, 4), 1: (1, 2), 2: (32, 18), 3: (32, 20), 6: (32, 22), 7: (32, 24),
    8: (32, 34), 9: (32, 36), 10: (256, 84), 11: (256, 110), 12: (256, 144),
    13: (256, 176), 14: (256, 210), 15: (256, 292), 16: (256, 66), 17: (256, 74),
    18: (256, 98), 19: (256, 50), 20: (32, 18), 21: (256, 110), 22: (256, 82),
    23: (256, 136), 24: (1, 1), 25: (1, 2), 26: (1, 4), 27: (1, 8), 28: (1, 8),
    29: (256, 56), 30: (1, 2), 34: (256, 54), 35: (256, 66), 39: (32, 17),
    40: (64, 36), 41: (128, 18), 42: (64, 18), 43: (1, 1), 143: (128, 28),
}
_SCALAR_WIDTH = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
_INVALID = "GGUF 文件不完整或格式有误，请重新选择完整的单文件模型。"


class _Header:
    def __init__(self, stream: BinaryIO, size: int):
        self.stream = stream
        self.remaining = min(size, 64 * 1024 * 1024)
        self.strings = 1_000_000

    def read(self, length: int) -> bytes:
        if length > self.remaining:
            raise ValueError(_INVALID)
        self.remaining -= length
        data = self.stream.read(length)
        if len(data) != length:
            raise ValueError(_INVALID)
        return data

    def number(self, width=4) -> int:
        return int.from_bytes(self.read(width), "little")

    def label(self) -> bytes:
        length = self.number(8)
        if not 0 < length <= 1024:
            raise ValueError(_INVALID)
        return self.read(length)

    def skip(self, length):
        if length <= 4096:
            self.read(length)
        elif length <= self.remaining:
            self.remaining -= length
            self.stream.seek(length, 1)
        else:
            raise ValueError(_INVALID)

    def skip_value(self, kind):
        count = 1
        if kind == 9:  # array
            kind, count = self.number(), self.number(8)
        if kind == 8:
            self.strings -= count
            if self.strings < 0:
                raise ValueError(_INVALID)
            for _ in range(count):
                self.skip(self.number(8))
        elif kind in _SCALAR_WIDTH:
            self.skip(count * _SCALAR_WIDTH[kind])
        else:
            raise ValueError(_INVALID)


def _metadata(header, count):
    seen = set()
    alignment = 32
    for _ in range(count):
        key, kind = header.label(), header.number()
        if key in seen:
            raise ValueError(_INVALID)
        seen.add(key)
        if key.startswith(b"adapter."):
            raise ValueError("不能单独导入适配器，请选择完整的对话模型。")
        if key in (b"general.architecture", b"general.type"):
            if kind != 8:
                raise ValueError(_INVALID)
            value = header.label().lower()
            if key == b"general.type" and value != b"model":
                raise ValueError("不能单独导入适配器或投影文件，请选择完整的对话模型。")
            if b"bert" in value or b"embed" in value or value in (b"clip", b"t5encoder"):
                raise ValueError("该文件用于向量检索或编码，请选择对话模型。")
        elif key in (b"split.count", b"split.no", b"general.alignment"):
            if kind not in (0, 2, 4, 10):
                raise ValueError(_INVALID)
            value = header.number(_SCALAR_WIDTH[kind])
            if key == b"general.alignment":
                if not 8 <= value <= 65536 or value % 8:
                    raise ValueError(_INVALID)
                alignment = value
            elif value != (1 if key == b"split.count" else 0):
                raise ValueError("不支持分片模型，请选择完整的单个 GGUF 文件。")
        else:
            header.skip_value(kind)
    if b"general.architecture" not in seen:
        raise ValueError(_INVALID)
    return alignment


def validate_gguf(stream: BinaryIO, size: int) -> None:
    """Reject invalid files before upload, leaving the stream ready for transfer."""
    try:
        if stream.seek(0, 2) != size:
            raise ValueError(_INVALID)
        stream.seek(0)
        header = _Header(stream, size)
        if header.read(4) != b"GGUF":
            raise ValueError(_INVALID)
        if header.number() not in (2, 3):
            raise ValueError("不支持该 GGUF 版本，请使用小端格式的第 2 或第 3 版文件。")
        tensors, pairs = header.number(8), header.number(8)
        if not 1 <= tensors <= 65536 or not 1 <= pairs <= 8192:
            raise ValueError(_INVALID)
        alignment = _metadata(header, pairs)
        ranges = []
        for _ in range(tensors):
            header.label()
            rank = header.number()
            if not 1 <= rank <= 4:
                raise ValueError(_INVALID)
            dims = [header.number(8) for _ in range(rank)]
            kind, offset = header.number(), header.number(8)
            if kind not in _BLOCKS:
                raise ValueError("不支持该 GGUF 权重格式，请更换量化版本。")
            block, width = _BLOCKS[kind]
            if not all(dims) or dims[0] % block or offset % alignment:
                raise ValueError(_INVALID)
            ranges.append((offset, offset + prod(dims) // block * width))
        available = size - ((stream.tell() + alignment - 1) // alignment * alignment)
        previous = 0
        for start, end in sorted(ranges):
            if start < previous or end > available:
                raise ValueError(_INVALID)
            previous = end
    finally:
        stream.seek(0)
