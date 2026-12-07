from app.documents import catalog
from app.documents.preview import build_document_preview


def test_pdf_preview_uses_the_selected_versions_recorded_parse_quality(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, 'DOCUMENTS_DIR', str(tmp_path))
    filename = 'policy.pdf'
    path_v1 = tmp_path / 'policy__v1.pdf'
    path_v2 = tmp_path / 'policy__v2.pdf'
    # This read path has no reason to open a PDF or invoke OCR.
    version_v1 = catalog.record_local_document_version(
        filename, 1, '', str(path_v1), 1, parse_status='ready',
        pdf_extraction={
            'page_count': 3, 'scanned_pages': 2, 'scanned_page_numbers': [2, 3],
            'source_counts': {'text-layer': 1, 'ocr': 1, 'ocr-degraded': 1},
            'ocr_degraded_page_numbers': [3], 'ocr_available': True,
            'file_path': str(path_v1), 'degradation_note': f'parser failed at {path_v1}',
        },
    )
    version_v2 = catalog.record_local_document_version(
        filename, 1, '', str(path_v2), 2, parse_status='failed',
    )

    def reopen(row):
        return build_document_preview(row['storage_path'], filename, version=dict(row))['parse_quality']

    v1 = reopen(version_v1)
    assert v1['status'] == 'partial'
    assert v1['version'] == 1
    assert v1['pdf_extraction']['ocr_degraded_page_numbers'] == [3]
    assert v1['pdf_extraction']['source_counts']['ocr'] == 1
    assert str(tmp_path) not in str(v1)
    assert reopen(version_v2) == {'status': 'failed', 'version': 2, 'pdf_extraction': None}


def test_pdf_preview_keeps_missing_or_mismatched_history_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, 'DOCUMENTS_DIR', str(tmp_path))
    source = tmp_path / 'policy__v1.pdf'
    row = catalog.record_local_document_version(
        'policy.pdf', 1, '', str(source), 1, parse_status='ready',
        pdf_extraction={'page_count': 1, 'source_counts': {'text-layer': 1}},
    )
    moved = tmp_path / 'different.pdf'
    quality = build_document_preview(str(moved), 'policy.pdf', version={
        **row, 'storage_path': str(moved),
    })['parse_quality']
    assert quality == {'status': 'unknown', 'version': 1, 'pdf_extraction': None}

    older = catalog.record_local_document_version('legacy.pdf', 1, '', str(source), 1, parse_status='ready')
    assert build_document_preview(str(source), version=older)['parse_quality']['status'] == 'unknown'
