"""Project graph views derived from the organization and expense approval ledgers."""

from urllib.parse import urlencode

from app.approval import workflow
from app.common import auth, department_directory, job_roles
from app.common.policy import ACTION_MANAGE_USERS, authorization_decision
from app.knowledge_graph.project_types import Edge, Node


def collect_organization(principal) -> tuple[list[Node], list[Edge]]:
    admin = authorization_decision(principal, None, action=ACTION_MANAGE_USERS).allowed
    scopes = set(principal.department_ids or ()) | {principal.department}
    entries = department_directory.list_departments()
    departments = {
        item["key"]: Node("department", item["key"], "", item["name"])
        for item in entries
        if admin or item["key"] in scopes
    }
    nodes = list(departments.values())
    edges = []
    for entry in entries:
        parent = departments.get(entry.get("parent_key"))
        child = departments.get(entry["key"])
        if parent and child:
            edges.append(Edge(parent, child, "department_parent", "上级部门", "组织目录"))

    users = {}
    if admin:
        directory = job_roles.directory()
        roles = {row["id"]: Node("role", row["id"], "", row["name"]) for row in directory["job_roles"]}
        roster = {row["username"]: row for row in auth.list_users(denial=auth.DENIAL_RAISES)}
        users = {name: Node("user", str(row["id"]), "", name) for name, row in roster.items()
                 if row["status"] == "active"}
        nodes.extend(roles.values())
        nodes.extend(users.values())
        for assignment in directory["assignments"]:
            user = users.get(assignment["username"])
            role = roles.get(assignment["job_role_id"])
            department = departments.get(assignment["department"])
            if role and user:
                edges.append(Edge(role, user, "job_assignment", "分配岗位", "岗位目录"))
            if department and user:
                edges.append(Edge(department, user, "department_membership", "归属部门", "账号主部门"))
    else:
        with job_roles.connection() as connection:
            account = workflow._actor(connection, principal)
        current = Node("user", str(account["id"]), "", principal.username)
        users[principal.username] = current
        nodes.append(current)
        for department in departments.values():
            edges.append(Edge(department, current, "department_membership", "归属部门", "账号部门范围"))

    offset = 0
    while True:
        rows = workflow.list_requests(principal, offset=offset)
        for row in rows[:100]:
            request_id = str(row["id"])
            expense = Node("expense", request_id, "", f"{row['expense_type']} · {row['expense_date']}",
                           "/expense-approval?" + urlencode({"request": request_id}),
                           owner=row.get("current_approver") or "")
            nodes.append(expense)
            department = departments.get(row["department"])
            if department:
                edges.append(Edge(department, expense, "expense_department", "申请归属", "提交时的所属部门"))
            applicant = users.get(row["applicant"])
            if applicant:
                edges.append(Edge(applicant, expense, "expense_applicant", "提交费用申请", "费用单据"))
            for step in row["steps"]:
                reviewer = users.get(step["approver"])
                if reviewer:
                    edges.append(Edge(reviewer, expense, f"expense_review_{step['sequence']}", "审批指派",
                                      f"第 {step['sequence']} 级 · {step['status']}"))
        if len(rows) <= 100:
            return nodes, edges
        offset += 100
