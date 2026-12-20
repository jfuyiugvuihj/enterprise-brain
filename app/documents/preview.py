from pathlib import Path

from app.documents.catalog import recorded_pdf_extraction
from app.rag.source_locations import document_locator
from app.rag.loader import (
    PAGE_SOURCE_OCR, PAGE_SOURCE_OCR_DEGRADED, PAGE_SOURCE_OCR_EMPTY,
    PAGE_SOURCE_TEXT_LAYER, docx_paragraphs, load_document, sanitize_text,
)


# R306: `.xlsx` / `.csv` preview as text too -- load_document() hands back the anchored
# markdown the indexer stores, so what a person reads is what a retrieval hit quotes.
# `display_name` is deliberately NOT passed here (R306 ruling 3): previewing a stored file
# is not a second read path, and the name that reaches this function is whatever the
# caller typed into /documents/{filename}/preview -- threading it into the parser would
# let one file carry two different anchors depending on who asked. So the anchor's first
# field stays the stored name in a preview, while the indexed body carries the uploaded
# name. That split is written down in docs/api/contract-v1.md, not left silent.
TEXT_EXTENSIONS = {".txt", ".md", ".doc", ".docx", ".xlsx", ".csv"}
PDF_EXTENSIONS = {".pdf"}
MAX_PREVIEW_CHARS = 200_000


def _pdf_parse_quality(version: dict | None) -> dict:
    row = version or {}
    readout = recorded_pdf_extraction(row) if row else None
    status = "failed" if row.get("parse_status") == "failed" else "unknown"
    if readout is not None:
        counts = readout["source_counts"]
        readable = counts.get(PAGE_SOURCE_TEXT_LAYER, 0) + counts.get(PAGE_SOURCE_OCR, 0)
        unreadable = counts.get(PAGE_SOURCE_OCR_DEGRADED, 0) + counts.get(PAGE_SOURCE_OCR_EMPTY, 0)
        if not readable:
            status = "unreadable"
        else:
            status = "partial" if unreadable else "readable"
    return {"status": status, "version": row.get("version"), "pdf_extraction": readout}


def build_document_preview(
    file_path: str,
    filename: str | None = None,
    max_chars: int = MAX_PREVIEW_CHARS,
    *, principal=None, version: dict | None = None, text_location: dict | None = None,
) -> dict:
    """Return browser-friendly metadata for a document preview."""
    path = Path(file_path)
    display_name = filename or path.name
    extension = path.suffix.lower()

    if extension in {'.csv', '.xlsx'} and principal is not None:
        import pandas as pd

        location = document_locator(text_location)
        if "sheet" in location:
            from app.rag.row_scope import spreadsheet_excerpt
            from app.rag.spreadsheets import load_spreadsheet

            from app.storage.department_mapping import mapping_for_path

            excerpt = spreadsheet_excerpt(load_spreadsheet(path, display_name=display_name), principal, location,
                                          mapping=mapping_for_path(path))
            if excerpt:
                text, verified = excerpt
                return {"filename": display_name, "kind": "text", "locator": verified,
                        "text": text[:max_chars], "truncated": len(text) > max_chars}
        from app.common.rbac import filter_dataframe_rows_with_scope
        from app.tools.excel import RECEIPT_KEYS, merged_value_ranges, merged_values_for_preview, merged_worksheet_frame
        from app.api.v1.data import _row_scope_status
        from app.storage import department_mapping

        mapping = department_mapping.mapping_for_path(path)
        if extension == '.xlsx':
            from openpyxl import load_workbook

            with pd.ExcelFile(load_workbook(path, data_only=True), engine='openpyxl') as workbook:
                options = {'dtype': dict.fromkeys(RECEIPT_KEYS, object)}
                if mapping:
                    options['keep_default_na'] = False
                    options['dtype'][mapping['column']] = object
                frames = [(name, workbook.parse(name, **options), merged_worksheet_frame(workbook.book[name]))
                          for name in workbook.sheet_names]
        else:
            frames = [(display_name, department_mapping.load_rows(path, mapping=mapping), None)]
        pieces = []
        counts = {'rows_in': 0, 'rows_visible': 0, 'reason_code': ''}
        for name, frame, merged in frames:
            visible, info = filter_dataframe_rows_with_scope(frame,
                role=principal.role, department=principal.department or '', dept_mapping=mapping, department_ids=principal.department_ids)
            counts['rows_in'] += len(frame)
            counts['rows_visible'] += len(visible)
            if info.get('reason_code'):
                counts['reason_code'] = info['reason_code']
            notes = []
            if merged is not None:
                spans = merged_value_ranges(merged.loc[merged.index.intersection(visible.index)])
                if len(visible) == len(frame) and mapping is None:
                    visible = merged.loc[visible.index]
                visible, notes = merged_values_for_preview(visible, spans, rows_limited=len(visible) < len(frame))
            pieces.append('\n'.join(['工作表：' + name, visible.to_csv(index=False), *notes]))
        text = '\n\n'.join(pieces)
        return {'filename': display_name, 'kind': 'text', 'text': text[:max_chars],
                'truncated': len(text) > max_chars, 'row_scope': _row_scope_status(counts)}

    if extension in PDF_EXTENSIONS:
        return {
            "filename": display_name,
            "kind": "pdf",
            "text": "",
            "parse_quality": _pdf_parse_quality(version),
        }

    if extension in TEXT_EXTENSIONS:
        location = document_locator(text_location)
        kind = "line" if extension in {".txt", ".md"} else "paragraph" if extension == ".docx" else ""
        text = None
        if kind and kind in location:
            if kind == "line":
                original = load_document(str(path))
                parts = original.split("\n")
            else:
                original = None
                parts = docx_paragraphs(str(path))
            start = location[kind]
            end = location.get(kind + "_end", start)
            if end <= len(parts):
                text = sanitize_text("\n".join(parts[start - 1:end]))
                return {
                    "filename": display_name, "kind": "text", "locator": location,
                    "text": text[:max_chars], "truncated": len(text) > max_chars,
                }
            text = original
        if text is None:
            text = load_document(str(path))
        return {
            "filename": display_name,
            "kind": "text",
            "text": text[:max_chars],
            "truncated": len(text) > max_chars,
        }

    raise ValueError(f"Unsupported preview format: {extension}")
