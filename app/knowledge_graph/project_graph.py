"""Search and walk project relations after the source policies have been applied."""

from collections import defaultdict, deque
from collections.abc import Iterable

from app.knowledge_graph.project_types import Edge, Node, matches_graph_text


class ProjectGraph:
    def __init__(self, nodes: Iterable[Node], edges: Iterable[Edge]):
        self._nodes = {node.key: node for node in nodes}
        self._incoming: dict[str, list[Edge]] = defaultdict(list)
        self._outgoing: dict[str, list[Edge]] = defaultdict(list)
        # Endpoints must independently be visible. Never traverse a withheld hop
        # or let it affect counts, pagination, or which other nodes are found.
        admitted = {}
        for edge in edges:
            if edge.source.key in self._nodes and edge.target.key in self._nodes:
                admitted.setdefault(edge.key, edge)
        for key in sorted(admitted):
            edge = admitted[key]
            self._incoming[edge.target.key].append(edge)
            self._outgoing[edge.source.key].append(edge)

    def visible_nodes(self) -> Iterable[Node]:
        return self._nodes.values()

    def search(self, query: str, *, kind: str = "", offset: int = 0, limit: int = 30) -> dict:
        terms = query.casefold().split()
        matches = []
        for node in self._nodes.values():
            if kind and node.kind != kind:
                continue
            fields = (node.label, node.id, node.version)
            direct = matches_graph_text(terms, *fields)
            if direct or (node.search_terms and matches_graph_text(terms, *fields, *node.search_terms)):
                matches.append((not direct, node))
        # Resolve exact business codes before slicing, even among many similarly named projects.
        exact = query.strip()
        matches.sort(key=lambda match: (
            not (match[1].kind in {"project", "customer"} and match[1].id == exact),
            match[0], match[1].label.casefold(), match[1].kind, match[1].id, match[1].version,
        ))
        end = offset + limit
        return {
            "nodes": [dict(node.as_dict(), **({"matched_by_alias": True} if related else {}))
                      for related, node in matches[offset:end]],
            "next_offset": end if end < len(matches) else None,
        }

    def neighborhood(
        self, key: str, *, direction: str = "both", relation: str = "",
        depth: int = 1, offset: int = 0, limit: int = 40,
    ) -> dict | None:
        focus = self._nodes.get(key)
        if focus is None:
            return None
        traversed = self._walk(key, direction, relation, depth)
        end = offset + limit
        selected = traversed[offset:end]
        nodes = {key: focus}
        for edge in selected:
            nodes[edge.source.key] = self._nodes[edge.source.key]
            nodes[edge.target.key] = self._nodes[edge.target.key]
        return {
            "focus": focus.as_dict(),
            "nodes": [node.as_dict() for node in nodes.values()],
            "edges": [edge.as_dict() for edge in selected],
            "next_offset": end if end < len(traversed) else None,
        }

    def _walk(self, key: str, direction: str, relation: str, depth: int) -> list[Edge]:
        remaining = deque([(key, 0)])
        visited = {key}
        found: dict[str, Edge] = {}
        while remaining:
            current, level = remaining.popleft()
            if level >= depth:
                continue
            neighbors = []
            if direction != "downstream":
                neighbors.extend((edge, edge.source.key) for edge in self._incoming[current])
            if direction != "upstream":
                neighbors.extend((edge, edge.target.key) for edge in self._outgoing[current])
            for edge, neighbor in neighbors:
                if relation and edge.relation != relation:
                    continue
                found.setdefault(edge.key, edge)
                if neighbor not in visited:
                    visited.add(neighbor)
                    remaining.append((neighbor, level + 1))
        return list(found.values())
