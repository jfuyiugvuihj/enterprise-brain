"""Permission-aware cross-module relationship search."""

import asyncio
from typing import Literal

from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.approval import workflow
from app.common import auth, department_directory
from app.common.authorization import authorize_request, principal_from_request
from app.common.no_store import NO_STORE_HEADERS
from app.common.policy import ACTION_VIEW
from app.knowledge_graph.project_activity import recent_changes, saved_items, with_activity
from app.knowledge_graph.project_graph import ProjectGraph
from app.knowledge_graph.project_business import CODE, KINDS, collect_business
from app.knowledge_graph.project_organization import collect_organization
from app.knowledge_graph.project_sources import (
    collect_catalog, collect_document_relations, document_node, project_lookup_scope,
)
from app.knowledge_graph.project_types import node_key
from app.storage.persistence import persistence_read_scope

router = APIRouter(prefix="/project-graph", tags=["project graph"])


def _authorized(request: Request, response: Response):
    response.headers.update(NO_STORE_HEADERS)
    authorize_request(request, ACTION_VIEW, resource_name="project_graph")
    return principal_from_request(request)


def _project_graph(request, principal, extra_nodes=(), *, document_refs=None, document_query: str = "", business=None) -> ProjectGraph:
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
    if business:
        nodes.extend(business[0])
        edges.extend(business[1])
    nodes.extend(extra_nodes)
    return ProjectGraph(nodes, edges)


@router.get("/nodes")
async def nodes(
    request: Request, response: Response,
    q: str = Query("", max_length=160), kind: str = Query("", max_length=25),
    offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
):
    principal = _authorized(request, response)
    business = None
    if kind in KINDS or (not kind and CODE.fullmatch(q.strip()) and any(c.isdigit() for c in q)):
        business = await collect_business(request)
    return await asyncio.to_thread(_search, request, principal, q, kind, offset, limit, business)


def _search(request, principal, q, kind, offset, limit, business):
    if kind in KINDS:
        # No other collector supplies customer or project identifiers.
        return ProjectGraph(business[0], []).search(q, kind=kind, offset=offset, limit=limit)
    with project_lookup_scope():
        # Document links add older document versions. Other kinds never appear in those links.
        document_refs = None if kind in ("", "document") else set()
        graph = _project_graph(request, principal, document_refs=document_refs, document_query=q, business=business)
        return graph.search(q, kind=kind, offset=offset, limit=limit)


@router.get("/neighborhood")
async def neighborhood(
    request: Request, response: Response,
    kind: str = Query(..., min_length=1, max_length=25),
    id: str = Query(..., min_length=1, max_length=512),
    version: str = Query("", max_length=128),
    direction: Literal["both", "upstream", "downstream"] = "both",
    relation: str = Query("", max_length=80), depth: int = Query(1, ge=1, le=3),
    offset: int = Query(0, ge=0), limit: int = Query(40, ge=1, le=100),
    activity: bool = False,
):
    principal = _authorized(request, response)
    business = None
    if kind in KINDS:
        business = await collect_business(request)
    elif kind == "dataset" and version and direction != "downstream":
        business = await collect_business(request, version=version)
    return await asyncio.to_thread(
        _neighborhood, request, principal, kind, id, version, direction, relation, depth, offset, limit, business, activity
    )


def _neighborhood(request, principal, kind, id, version, direction, relation, depth, offset, limit, business, activity=False):
    if kind in KINDS and depth == 1:
        # All adjacent table versions were authorized and row-filtered by collect_business.
        # Fetch document/report provenance only on expansion of those tables.
        records, links = business
        endpoints = [edge.target for edge in links if edge.target.kind == "dataset"]
        graph = ProjectGraph([*records, *endpoints], links)
        result = graph.neighborhood(node_key(kind, id, version), direction=direction, relation=relation,
                                    depth=depth, offset=offset, limit=limit)
        if result is None:
            raise HTTPException(status_code=404, detail="resource_not_found", headers=NO_STORE_HEADERS)
        return with_activity(result, principal) if activity else result
    with project_lookup_scope(), persistence_read_scope():
        exact_document = document_node(principal, id, version) if kind == "document" else None
        key = exact_document.key if exact_document else node_key(kind, id, version)
        # At depth one, document links only matter if the selected object is their endpoint.
        document_refs = None
        if depth == 1:
            document_refs = {(exact_document.id, int(exact_document.version))} if exact_document else set()
        direct_inputs = direction == "upstream" and depth == 1
        if direct_inputs and kind == "dataset" and version and business is not None:
            # Only row-filtered business objects point into a table. A retained
            # version still needs the general graph to establish its visibility.
            from app.knowledge_graph.project_sources import dataset_node
            from app.storage.datasets import dataset_registry

            dataset = dataset_registry.dataset_for_version(version)
            current = dataset_node(principal, version) if dataset and dataset.current_version_id == version else None
            if current and current.key == key:
                records, links = business
                graph = ProjectGraph([current, *records], links)
            else:
                graph = _project_graph(request, principal, document_refs=set(), business=business)
        elif direct_inputs and kind == "calculation":
            # Direct inputs are the retained tables and metric, never downstream reports or alerts.
            from app.knowledge_graph.project_provenance import collect_provenance

            graph = ProjectGraph(*collect_provenance(request, principal, input_run_id=id))
        else:
            graph = _project_graph(
                request, principal, (exact_document,) if exact_document else (), document_refs=document_refs, business=business,
            )
        result = graph.neighborhood(key, direction=direction, relation=relation, depth=depth, offset=offset, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="resource_not_found", headers=NO_STORE_HEADERS)
    return with_activity(result, principal) if activity else result

class Shortcut(BaseModel):
    bookmark: str = Field(pattern="^[a-f0-9]{64}$")
    kind: str = Field(max_length=25)


class Shortcuts(BaseModel):
    items: list[Shortcut] = Field(max_length=50)


@router.post("/saved")
async def saved(request: Request, response: Response, shortcuts: Shortcuts):
    principal = _authorized(request, response)
    wanted = {item.bookmark: item.kind for item in shortcuts.items}
    if not wanted:
        return {"nodes": []}
    kinds = set(wanted.values())
    business = await collect_business(request) if kinds.intersection(KINDS) else None

    def resolve():
        with project_lookup_scope():
            if kinds.issubset(KINDS):
                visible = business[0]
            else:
                graph = _project_graph(request, principal, document_refs=set(), business=business)
                visible = graph.visible_nodes()
            return {"nodes": saved_items(principal, visible, wanted)}

    return await asyncio.to_thread(resolve)


@router.get("/changes")
async def changes(request: Request, response: Response, mine: bool = False, *,
                  q: str = "", kind: Literal["", "dataset", "document", "report"] = "",
                  oldest: bool = False, offset: int = 0, limit: int = 30, utc_offset: int = 0):
    principal = _authorized(request, response)
    if offset < 0 or not 1 <= limit <= 30 or len(q) > 160 or abs(utc_offset) > 840:
        raise HTTPException(status_code=422, detail="invalid_search")
    rows = await asyncio.to_thread(recent_changes, principal, mine, limit=None, kind=kind, q=q, utc_offset=utc_offset)
    if oldest:
        rows.reverse()
    end = offset + limit
    return {"nodes": rows[offset:end], "total": len(rows), "next_offset": end if end < len(rows) else None}
