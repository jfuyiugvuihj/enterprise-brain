"""Project spreadsheet recall through the same row policy used by data tools."""
import os
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pandas as pd

from app.common.logger import logger
from app.common.policy import is_administrator
from app.common.rbac import filter_dataframe_rows
from app.rag.spreadsheets import SEGMENT_CHAR_BUDGET, load_spreadsheet
from app.rag.tables import render_tables


def _authorized_rows(block, principal, mapping):
    frame = pd.DataFrame(block.rows, columns=block.header)
    origin = object()
    frame[origin] = range(len(frame))
    visible = filter_dataframe_rows(frame, role=principal.role, department=principal.department, dept_mapping=mapping, department_ids=principal.department_ids)
    return visible, origin


def _sheet_locator(block, positions):
    if not positions or not block.origin_rows or not block.origin_columns:
        return {}
    rows = sorted(block.origin_rows[position] for position in positions)
    if rows[-1] - rows[0] + 1 != len(rows):
        return {}
    return {
        "sheet": block.origin_sheet, "row": rows[0],
        **({"row_end": rows[-1]} if len(rows) > 1 else {}),
        "column_start": block.origin_columns[0], "column_end": block.origin_columns[-1],
    }


def spreadsheet_excerpt(sheet, principal, locator, *, mapping=None):
    for block in sheet.blocks:
        if block.origin_sheet != locator["sheet"]:
            continue
        first = locator["row"]
        last = locator.get("row_end", first)
        visible, origin = _authorized_rows(block, principal, mapping)
        selected = visible.loc[
            visible[origin].map(lambda index: first <= block.origin_rows[index] <= last)
        ]
        confirmed = _sheet_locator(block, selected[origin].tolist())
        if confirmed.get("row") != first or confirmed.get("row_end", first) != last:
            return None
        text = selected.drop(columns=[origin]).to_csv(index=False)
        return text, confirmed
    return None


def project_spreadsheet_hit(hit, sheet, principal, *, target=None, mapping=None):
    admin = is_administrator(principal)
    content = str(hit.get("content") or "").strip()
    original = sheet.text
    start = original.find(content) if content else -1
    if start < 0:
        return hit if admin and not target else None
    stop = start + len(content)
    blocks = []
    locations = []
    offset = 0
    for block in sheet.blocks:
        rendered = render_tables([block], SEGMENT_CHAR_BUDGET)
        position = original.find(rendered, offset)
        if position < 0:
            return hit if admin and not target else None
        offset = position + len(rendered)
        if position >= stop or offset <= start or (target and block.origin_sheet != target['sheet']):
            continue
        visible, origin = _authorized_rows(block, principal, mapping)
        row_lines = block.row_lines
        # A clipped or repeated row has no unambiguous original coordinate.
        matching = set(content.splitlines())
        counts = Counter(row_lines)
        visible = visible.loc[visible[origin].map(lambda index: row_lines[index] in matching)]
        if target:
            visible = visible.loc[visible[origin].map(lambda index: block.origin_rows[index] == target["row"])]
        if not visible.empty:
            positions = visible[origin].tolist()
            locator = (_sheet_locator(block, positions) if all(counts[row_lines[index]] == 1 for index in positions)
                       else {})
            locations.append(locator)
            blocks.append(replace(block, rows=tuple(visible.drop(columns=[origin]).itertuples(index=False, name=None)),
                                  captions=(), full_width_rows=(), context=""))
    safe = content if admin and not target else render_tables(blocks, SEGMENT_CHAR_BUDGET) if blocks else ""
    if not safe.strip():
        return None
    locator = locations[0] if len(locations) == 1 and original.find(content, start + 1) < 0 else {}
    if target and not locator:
        return None
    return {**hit, "content": safe, **({"locator": locator} if locator else {})}


def spreadsheet_projector(principal, scope, *, target=None):
    """One request-local parse per source; only catalogued files under storage roots."""
    from app.documents.catalog import latest_document_version
    from app.rag.retriever import DocumentRetriever
    from app.storage.department_mapping import mapping_for_path

    parsed = {}
    roots = [Path(os.getenv(key, default)).resolve()
             for key, default in (("DATA_DIR", "./data"), ("DOCUMENTS_DIR", "./documents"))]

    admin = is_administrator(principal)

    def project(hit):
        filename = str(hit.get("source") or "")
        if Path(filename).suffix.lower() not in (".csv", ".xlsx"):
            return hit
        try:
            if filename not in parsed:
                row = latest_document_version(filename)
                if not row or not scope.allows(row):
                    parsed[filename] = None
                else:
                    path = Path(str(row.get("storage_path") or "")).resolve()
                    if not any(path.is_relative_to(root) for root in roots):
                        parsed[filename] = None
                    else:
                        sheet = load_spreadsheet(path, display_name=filename)
                        parsed[filename] = (sheet, row["version"], DocumentRetriever._file_hash(sheet.text), mapping_for_path(path))
            source = parsed[filename]
            if source is None:
                return hit if admin and not target else None
            sheet, version_number, digest, mapping = source
            if (target or mapping is not None) and hit.get("content_sha256") != digest:
                return None
            projected = project_spreadsheet_hit(hit, sheet, principal, target=target, mapping=mapping)
            if projected is not None and mapping:
                projected['department_mapping_revision'] = mapping['revision']
                projected['document_version_id'] = version_number
            if projected is None or not projected.get("locator"):
                return projected
            if hit.get("content_sha256") != digest:
                return {**projected, "locator": {}}
            return {**projected, "document_version_id": version_number}
        except Exception as exc:
            logger.warning("Spreadsheet row projection refused: %s", type(exc).__name__)
            return hit if admin and not target else None

    return project
