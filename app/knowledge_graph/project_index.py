"""Read derived report inputs for already-authorized reports."""

from collections import defaultdict

from psycopg.errors import UndefinedTable
from psycopg.rows import tuple_row

from app.storage.persistence import PostgresPersistenceAdapter


def _declared_ids(values):
    return {value for value in values if isinstance(value, str) and value} if isinstance(values, list) else set()


def declared_calculation_ids(report):
    return _declared_ids(report.metadata.get("calculation_run_ids"))


def declared_report_datasets(report):
    ids = _declared_ids(report.metadata.get("source_version_ids"))
    if report.source_version_id:
        ids.add(report.source_version_id)
    return ids


def report_input_candidates(persistence, reports):
    """Return calculation and dataset candidates for live source checks."""
    if not reports:
        return {}, {}
    if isinstance(persistence, PostgresPersistenceAdapter):
        report_ids = [report.artifact_id for report in reports]
        try:
            with persistence.connection_factory() as connection, connection.cursor(row_factory=tuple_row) as cursor:
                pairs = cursor.execute("""
                    SELECT 'calculation', input.report_id, input.calculation_run_id
                    FROM project_graph_report_inputs AS input
                    JOIN calculation_runs AS run ON run.calculation_run_id = input.calculation_run_id
                    WHERE input.report_id = ANY(%s::text[]) AND run.status = 'completed'
                    UNION ALL
                    SELECT 'dataset', input.report_id, input.dataset_version_id
                    FROM project_graph_report_datasets AS input
                    JOIN dataset_versions AS version ON version.dataset_version_id = input.dataset_version_id
                    WHERE input.report_id = ANY(%s::text[])
                """, (report_ids, report_ids)).fetchall()
        except UndefinedTable:
            # During a rolling upgrade, the earlier schema can still supply the
            # versioned metadata from the same authoritative artifact records.
            pass
        else:
            calculations, datasets = defaultdict(set), defaultdict(set)
            by_kind = {"calculation": calculations, "dataset": datasets}
            for kind, report_id, input_id in pairs:
                by_kind[kind][report_id].add(input_id)
            return calculations, datasets
    return ({report.artifact_id: declared_calculation_ids(report) for report in reports},
            {report.artifact_id: declared_report_datasets(report) for report in reports})
