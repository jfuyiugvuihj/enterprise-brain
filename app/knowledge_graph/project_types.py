"""Shared graph identity and provenance wire representations."""

import json
from dataclasses import dataclass


def node_key(kind: str, resource_id: str, version: str = "") -> str:
    return json.dumps([kind, str(resource_id), str(version or "")], ensure_ascii=False, separators=(",", ":"))


def matches_graph_text(terms: list[str], *values: str) -> bool:
    if not terms:
        return True
    text = " ".join(values).casefold()
    return all(term in text for term in terms)


@dataclass(frozen=True)
class Node:
    kind: str
    id: str
    version: str
    label: str
    href: str | None = None
    owner: str = ""
    search_terms: tuple[str, ...] = ()
    margin_sources: tuple[tuple[str, str], ...] = ()

    @property
    def key(self) -> str:
        return node_key(self.kind, self.id, self.version)

    def as_dict(self) -> dict:
        return {
            "key": self.key, "kind": self.kind, "id": str(self.id),
            "version": str(self.version or ""), "label": self.label, "href": self.href,
            **({"owner": self.owner} if self.owner else {}),
            **({"margin_sources": [{"name": name, "version": version} for name, version in self.margin_sources]}
               if self.margin_sources else {}),
        }


@dataclass(frozen=True)
class Edge:
    source: Node
    target: Node
    relation: str
    label: str
    evidence_text: str
    evidence_href: str | None = None

    @property
    def key(self) -> str:
        return json.dumps([self.source.key, self.relation, self.target.key], ensure_ascii=False, separators=(",", ":"))

    def as_dict(self) -> dict:
        return {
            "key": self.key, "source": self.source.key, "target": self.target.key,
            "relation": self.relation, "label": self.label,
            "evidence": {"text": self.evidence_text, "href": self.evidence_href},
        }
