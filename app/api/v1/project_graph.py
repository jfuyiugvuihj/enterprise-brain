"""Permission-aware cross-module relationship search."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.approval import workflow
from app.common import auth, department_directory
from app.common.authorization import authorize_request, principal_from_request
from app.common.no_store import NO_STORE_HEADERS
from app.common.policy import ACTION_VIEW
from app.knowledge_graph.project_graph import ProjectGraph
from app.knowledge_graph.project_organization import collect_organization
from app.knowledge_graph.project_sources import (
    collect_catalog, collect_document_relations, document_node, project_lookup_scope,
)
from app.knowledge_graph.project_types import node_key

router = APIRouter(prefix="/project-graph", tags=["project graph"])


def _authorized(request: Request, response: Response):
    response.headers.update(NO_STORE_HEADERS)
    authorize_request(request, ACTION_VIEW, resource_name="project_graph")
    return principal_from_request(request)


def _project_graph(request, principal, extra_nodes=(), *, document_refs=None, document_query: str = "") -> ProjectGraph:
    from app.knowledge_graph.project_provenance import collect_provenance

    nodes, edges = collect_catalog(principal)
    business_nodes, business_edges = collect_provenance(request, principal)
    nodes.extend(business_nodes)
    edges.extend(business_edges)
    if document_refs is None or document_refs:
        document_nodes, document_edges = collect_document_relations(
            principal, documents=document_refs, query=document_query,
        )
        nodes.extend(document_nodes)
        edges.extend(document_edges)
    try:
        org_nodes, org_edges = collect_organization(principal)
    except (workflow.Forbidden, auth.UserStoreUnavailable, department_directory.DirectoryUnavailable):
        # Organization-wide visibility requires a current organization account.
        # The resource-view grant alone does not expose any organization row.
        org_nodes, org_edges = (), ()
    nodes.extend(org_nodes)
    edges.extend(org_edges)
    nodes.extend(extra_nodes)
    return ProjectGraph(nodes, edges)


@router.get("/nodes")
def nodes(
    request: Request, response: Response,
    q: str = Query("", max_length=160), kind: str = Query("", max_length=25),
    offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
):
    principal = _authorized(request, response)
    with project_lookup_scope():
        # Document links add older document versions. Other kinds never appear in those links.
        document_refs = None if kind in ("", "document") else set()
        graph = _project_graph(request, principal, document_refs=document_refs, document_query=q)
        return graph.search(q, kind=kind, offset=offset, limit=limit)


@router.get("/neighborhood")
def neighborhood(
    request: Request, response: Response,
    kind: str = Query(..., min_length=1, max_length=25),
    id: str = Query(..., min_length=1, max_length=512),
    version: str = Query("", max_length=128),
    direction: Literal["both", "upstream", "downstream"] = "both",
    relation: str = Query("", max_length=80), depth: int = Query(1, ge=1, le=3),
    offset: int = Query(0, ge=0), limit: int = Query(40, ge=1, le=100),
):
    principal = _authorized(request, response)
    with project_lookup_scope():
        exact_document = document_node(principal, id, version) if kind == "document" else None
        key = exact_document.key if exact_document else node_key(kind, id, version)
        # At depth one, document links only matter if the selected object is their endpoint.
        document_refs = None
        if depth == 1:
            document_refs = {(exact_document.id, int(exact_document.version))} if exact_document else set()
        graph = _project_graph(
            request, principal, (exact_document,) if exact_document else (), document_refs=document_refs,
        )
        result = graph.neighborhood(key, direction=direction, relation=relation, depth=depth, offset=offset, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="resource_not_found", headers=NO_STORE_HEADERS)
    return result
