CREATE TABLE project_graph_report_datasets (
    report_id TEXT NOT NULL REFERENCES artifacts (artifact_id) ON UPDATE CASCADE ON DELETE CASCADE,
    dataset_version_id TEXT NOT NULL,
    PRIMARY KEY (report_id, dataset_version_id)
);

CREATE INDEX project_graph_report_datasets_version_idx
    ON project_graph_report_datasets (dataset_version_id, report_id);

CREATE FUNCTION project_graph_declared_datasets(primary_version TEXT, report_metadata JSONB)
RETURNS SETOF TEXT
LANGUAGE SQL IMMUTABLE
AS $$
    SELECT primary_version
    WHERE report_metadata ->> 'artifact_type' = 'report' AND primary_version <> ''
    UNION
    SELECT input.value #>> '{}'
    FROM jsonb_array_elements(
        CASE WHEN jsonb_typeof(report_metadata -> 'source_version_ids') = 'array'
             THEN report_metadata -> 'source_version_ids' ELSE '[]'::jsonb END
    ) AS input(value)
    WHERE report_metadata ->> 'artifact_type' = 'report'
      AND jsonb_typeof(input.value) = 'string'
      AND input.value #>> '{}' <> '';
$$;

CREATE FUNCTION project_graph_sync_report_datasets()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.status = NEW.status
                AND OLD.source_version_id IS NOT DISTINCT FROM NEW.source_version_id
                AND (OLD.metadata -> 'artifact_type') IS NOT DISTINCT FROM (NEW.metadata -> 'artifact_type')
                AND (OLD.metadata -> 'source_version_ids') IS NOT DISTINCT FROM (NEW.metadata -> 'source_version_ids') THEN
            RETURN NEW;
        END IF;
        DELETE FROM project_graph_report_datasets WHERE report_id = NEW.artifact_id;
    END IF;
    IF NEW.status = 'active' THEN
        INSERT INTO project_graph_report_datasets (report_id, dataset_version_id)
        SELECT NEW.artifact_id, version_id
        FROM project_graph_declared_datasets(NEW.source_version_id, NEW.metadata) AS version_id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER project_graph_artifact_datasets
    AFTER INSERT OR UPDATE OF status, source_version_id, metadata ON artifacts
    FOR EACH ROW EXECUTE FUNCTION project_graph_sync_report_datasets();

CREATE OR REPLACE FUNCTION project_graph_rebuild_report_inputs()
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    -- The source table lock serializes artifact changes and both projections.
    LOCK TABLE artifacts IN SHARE ROW EXCLUSIVE MODE;
    DELETE FROM project_graph_report_inputs;
    DELETE FROM project_graph_report_datasets;
    INSERT INTO project_graph_report_inputs (report_id, calculation_run_id)
    SELECT report.artifact_id, calculation_id
    FROM artifacts AS report
    CROSS JOIN LATERAL project_graph_declared_calculations(report.metadata) AS calculation_id
    WHERE report.status = 'active';
    INSERT INTO project_graph_report_datasets (report_id, dataset_version_id)
    SELECT report.artifact_id, version_id
    FROM artifacts AS report
    CROSS JOIN LATERAL project_graph_declared_datasets(report.source_version_id, report.metadata) AS version_id
    WHERE report.status = 'active';
END;
$$;

SELECT project_graph_rebuild_report_inputs();

-- alerts.rule_id is already the authoritative relation and is set to NULL when a
-- rule is removed. Index that foreign key for scoped traversal and cascade lookup.
CREATE INDEX project_graph_alerts_rule_idx
    ON alerts (rule_id, id DESC) WHERE rule_id IS NOT NULL;
