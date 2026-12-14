-- This projection contains references only. It does not grant access to a report
-- or calculation. The graph checks both source records before drawing an edge.
CREATE TABLE project_graph_report_inputs (
    report_id TEXT NOT NULL REFERENCES artifacts (artifact_id) ON UPDATE CASCADE ON DELETE CASCADE,
    calculation_run_id TEXT NOT NULL,
    PRIMARY KEY (report_id, calculation_run_id)
);

CREATE INDEX project_graph_report_inputs_run_idx
    ON project_graph_report_inputs (calculation_run_id, report_id);

CREATE FUNCTION project_graph_declared_calculations(report_metadata JSONB)
RETURNS SETOF TEXT
LANGUAGE SQL IMMUTABLE
AS $$
    SELECT DISTINCT input.value #>> '{}'
    FROM jsonb_array_elements(
        CASE WHEN jsonb_typeof(report_metadata -> 'calculation_run_ids') = 'array'
             THEN report_metadata -> 'calculation_run_ids' ELSE '[]'::jsonb END
    ) AS input(value)
    WHERE report_metadata ->> 'artifact_type' = 'report'
      AND jsonb_typeof(input.value) = 'string'
      AND input.value #>> '{}' <> '';
$$;

CREATE FUNCTION project_graph_sync_report_inputs()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.status = NEW.status
                AND (OLD.metadata -> 'artifact_type') IS NOT DISTINCT FROM (NEW.metadata -> 'artifact_type')
                AND (OLD.metadata -> 'calculation_run_ids') IS NOT DISTINCT FROM (NEW.metadata -> 'calculation_run_ids') THEN
            RETURN NEW;
        END IF;
        DELETE FROM project_graph_report_inputs WHERE report_id = NEW.artifact_id;
    END IF;
    IF NEW.status = 'active' THEN
        INSERT INTO project_graph_report_inputs (report_id, calculation_run_id)
        SELECT NEW.artifact_id, calculation_id
        FROM project_graph_declared_calculations(NEW.metadata) AS calculation_id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER project_graph_artifact_inputs
    AFTER INSERT OR UPDATE OF status, metadata ON artifacts
    FOR EACH ROW EXECUTE FUNCTION project_graph_sync_report_inputs();

CREATE FUNCTION project_graph_rebuild_report_inputs()
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    -- Use the same lock order as artifact writers. Readers keep their last committed
    -- view until the replacement commits; no empty window or trigger race.
    LOCK TABLE artifacts IN SHARE ROW EXCLUSIVE MODE;
    DELETE FROM project_graph_report_inputs;
    INSERT INTO project_graph_report_inputs (report_id, calculation_run_id)
    SELECT report.artifact_id, calculation_id
    FROM artifacts AS report
    CROSS JOIN LATERAL project_graph_declared_calculations(report.metadata) AS calculation_id
    WHERE report.status = 'active';
END;
$$;

SELECT project_graph_rebuild_report_inputs();
