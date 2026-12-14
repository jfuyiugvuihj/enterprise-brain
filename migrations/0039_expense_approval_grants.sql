CREATE TABLE IF NOT EXISTS expense_approver_grants (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('department', 'finance', 'central')),
    department TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (user_id, kind, department),
    CHECK ((kind = 'department') = (department <> ''))
);

-- Preserve named assignments that admins already configured, including unfinished requests.
WITH previously_assigned AS (
    SELECT approver_id AS user_id, CASE mode WHEN 'central' THEN 'central' ELSE 'finance' END AS kind,
           '' AS department FROM expense_workflow_process
    UNION
    SELECT approver_id, 'department', department FROM expense_workflow_department_reviewers
    UNION
    SELECT first_approver_id, 'department', department FROM expense_workflow_rules
    UNION
    SELECT second_approver_id, 'finance', '' FROM expense_workflow_rules
    UNION
    SELECT (step->>'approver_id')::BIGINT, scope.kind,
           CASE WHEN scope.kind = 'department' THEN request.department ELSE '' END
    FROM expense_workflow_requests AS request
    CROSS JOIN LATERAL jsonb_array_elements(request.steps) AS item(step)
    CROSS JOIN LATERAL (SELECT COALESCE(step->>'scope',
        CASE step->>'sequence' WHEN '1' THEN 'department' ELSE 'finance' END) AS kind) AS scope
    WHERE request.status = 'pending' AND step->>'status' IN ('pending', 'waiting')
)
INSERT INTO expense_approver_grants (user_id, kind, department)
SELECT p.user_id, p.kind, p.department
FROM previously_assigned AS p JOIN users AS u ON u.id = p.user_id
WHERE u.status = 'active' AND u.role IN ('manager', 'admin') AND NOT u.must_change_password
  AND (p.kind <> 'department' OR p.department <> '')
ON CONFLICT DO NOTHING;
