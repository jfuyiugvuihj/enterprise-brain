"""Validated locators for source chunks and historical document references."""
from bisect import bisect_right
from dataclasses import dataclass


@dataclass(frozen=True)
class TextOrigins:
    kind: str
    positions: tuple[tuple[int, int], ...]
    length: int

    @classmethod
    def from_parts(cls, kind, parts):
        pieces, positions = [], []
        offset = 0
        for number, text in parts:
            positions.append((offset, number))
            pieces.append(text)
            offset += len(text) + 1
        body = "\n".join(pieces)
        return body, cls(kind, tuple(positions), len(body))

    def locator_for(self, content, chunk):
        start = content.find(chunk)
        if start < 0 or not chunk or content.find(chunk, start + 1) >= 0:
            return {}
        end = start + len(chunk) - 1
        if end >= self.length:
            return {}
        first = bisect_right(self.positions, (start, float("inf"))) - 1
        last = bisect_right(self.positions, (end, float("inf"))) - 1
        if first < 0 or last < first:
            return {}
        a, b = self.positions[first][1], self.positions[last][1]
        return {self.kind: a, **({self.kind + "_end": b} if b != a else {})}


def document_locator(value: object) -> dict:
    if not isinstance(value, dict):
        return {}
    sheet, row = value.get("sheet"), value.get("row")
    end_row = value.get("row_end", row)
    if (isinstance(sheet, str) and 0 < len(sheet) <= 100 and type(row) is int and type(end_row) is int
            and 0 < row <= end_row < 2**31):
        first, last = value.get("column_start"), value.get("column_end")
        return {"sheet": sheet, "row": row, **({"row_end": end_row} if end_row != row else {}),
                **({"column_start": first, "column_end": last}
                   if type(first) is int and type(last) is int and 0 < first <= last <= 16384 else {})}
    for key in ("page", "line", "paragraph"):
        number = value.get(key)
        if type(number) is not int or not 0 < number < 2**31:
            continue
        if key == "page":
            return {key: number}
        end = value.get(key + "_end", number)
        if type(end) is int and number <= end < 2**31:
            return {key: number, **({key + "_end": end} if end != number else {})}
    return {}


def source_page_fields(page: object, location: object = None) -> dict:
    locator = document_locator({"page": page}) or document_locator(location)
    return {"locator": locator} if locator else {}
