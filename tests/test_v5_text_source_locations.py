import pytest

from app.documents.preview import build_document_preview
from app.rag.loader import extract_document_with_reports, load_document
from tests.test_v5_ingest_pdf_sources import index_capture  # noqa: F401


@pytest.mark.parametrize("extension", [".txt", ".md"])
def test_index_preserves_chunks_and_points_to_actual_source_line(tmp_path, index_capture, extension):
    retriever, stored, _ = index_capture
    original = tmp_path / f"policy{extension}"
    original.write_bytes(("General rules. " + "A" * 390 + "\r\n\r\n"
                          + "第99页 is just text. Verify this requirement. " + "B" * 120).encode())
    extraction = extract_document_with_reports(str(original))
    assert extraction.text == load_document(str(original))

    assert retriever.add_document(original.name, extraction.text, text_origins=extraction.text_origins)[0]
    assert [row["content"] for row in stored] == retriever.splitter.split_text(extraction.text)
    assert len(stored) == 2
    hits = retriever._hit_dicts([row["content"] for row in stored], stored, "semantic")
    assert [row["locator"] for row in hits] == [{"line": 1}, {"line": 3}]
    preview = build_document_preview(str(original), text_location=hits[1]["locator"])
    assert preview["locator"] == {"line": 3}
    assert preview["text"].startswith("第99页 is just text.")
    assert not retriever.add_document(original.name, extraction.text, text_origins=extraction.text_origins)[0]
    assert retriever.add_document(original.name, extraction.text, force_reembed=True)[0]
    assert stored[1]["source_location"] == {"line": 3}


def test_docx_locations_count_original_paragraphs_including_blank_ones(tmp_path, index_capture):
    from docx import Document

    retriever, stored, _ = index_capture
    original = tmp_path / "policy.docx"
    doc = Document()
    doc.add_paragraph("Overview " + "A" * 420)
    doc.add_paragraph("")
    doc.add_paragraph("The exact requirement " + "B" * 240)
    doc.save(original)
    extraction = extract_document_with_reports(str(original))
    assert extraction.text == load_document(str(original))

    assert retriever.add_document(original.name, extraction.text, text_origins=extraction.text_origins)[0]
    assert [row["content"] for row in stored] == retriever.splitter.split_text(extraction.text)
    hits = retriever._hit_dicts([row["content"] for row in stored], stored, "semantic")
    assert [row["locator"] for row in hits] == [{"paragraph": 1}, {"paragraph": 3}]
    preview = build_document_preview(str(original), text_location=hits[1]["locator"])
    assert preview["locator"] == {"paragraph": 3}
    assert preview["text"].startswith("The exact requirement ")
