"""Derive business links only from explicitly identified rows visible to the caller."""

import asyncio
import re
from collections import defaultdict
from urllib.parse import urlencode

from app.knowledge_graph.project_types import Edge, Node

KINDS = {"project": "项目", "customer": "客户"}
IDENTIFIERS = tuple(title + suffix for title in KINDS.values() for suffix in ("编号", "编码", "代码", "ID"))
CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def may_contain_identifiers(path):
    """Only rule out plain CSVs with an unambiguous header. Never read values here."""
    if path.suffix.lower() != ".csv":
        return True
    try:
        with path.open("rb") as handle:
            header = handle.readline(65536).decode("utf-8-sig")
    except (OSError, UnicodeError):
        return True
    if not header.strip() or not header.endswith("\n") or '"' in header or "\x00" in header:
        return True
    return any(word in header for word in KINDS.values())


def identifier_column(frame, title):
    keys = [col for col in (title + "编号", title + "编码", title + "代码", title + "ID") if col in frame]
    if not keys and title in frame:
        return title
    return keys[0] if len(keys) == 1 else None


def project_rows(frame, code, query=""):
    """Match only an explicit project identifier, after department scoping."""
    column = identifier_column(frame, "项目")
    if (column is None or not CODE.fullmatch(code) or not any(ch.isdigit() for ch in code)
            or (column == "项目" and not re.fullmatch(r"[A-Za-z]{1,12}-[0-9]{1,12}", code))):
        return frame.iloc[:0]
    rows = frame.loc[frame[column].map(lambda value: isinstance(value, str) and value.strip() == code)]
    for word in dict.fromkeys(query.split()):
        if rows.empty:
            break
        hits = rows.apply(lambda col: col.astype("string[python]").str.contains(
            word, case=False, regex=False, na=False))
        rows = rows.loc[hits.any(axis=1)]
    return rows


def identified_rows(frame):
    """Return distinct project/customer pairs. Free text and names are not identifiers."""
    columns = {}
    for kind, title in KINDS.items():
        key = identifier_column(frame, title)
        if key is None:
            continue
        name = next((col for col in (title + "名称", title) if col != key and col in frame), None)
        columns[kind] = (key, name)
    if not columns:
        return set()
    selected = list(dict.fromkeys(col for pair in columns.values() for col in pair if col))
    rows = set()
    for values in frame[selected].drop_duplicates().astype(object).fillna("").itertuples(index=False, name=None):
        fields = dict(zip(selected, values))
        pair = []
        for kind, (key, name) in columns.items():
            raw = fields[key]
            # A generic column (e.g. 项目) may contain a name. Accept only code-shaped
            # strings there. Never coerce parsed numbers that may have lost leading zeros.
            code = raw.strip() if isinstance(raw, str) else ""
            if not CODE.fullmatch(code) or not any(ch.isdigit() for ch in code):
                continue
            if key == KINDS[kind] and not re.fullmatch(r"[A-Za-z]{1,12}-[0-9]{1,12}", code):
                continue
            label = str(fields[name]).strip() if name else ""
            pair.append((kind, code, label if label != code else "", key))
        if pair:
            rows.add(tuple(pair))
    return rows


def business_objects(tables):
    """Keep conflicting names apart and never join two rows just because names match."""
    names = defaultdict(set)
    for _, rows in tables:
        for row in rows:
            for kind, code, name, _ in row:
                if name:
                    names[kind, code].add(name)
    objects = {}
    edges = {}
    for dataset, rows in tables:
        for row in sorted(rows):
            pair = {}
            conflict = False
            for kind, code, _, column in row:
                labels = names[kind, code]
                if len(labels) > 1:
                    label = f"{code} · 名称不一致，待核对"
                    entity = Node(kind, code, "", label)
                    conflict = True
                    objects[entity.key] = pair[kind] = entity
                    link = Edge(entity, dataset, "conflicting_id", "需核对编号",
                                f"「{column}」列有相同编号，但名称不同。请先核对原表，不自动关联客户与项目。", dataset.href)
                    edges[link.key] = link
                    continue
                label = next(iter(labels), "")
                entity = Node(kind, code, "", f"{label} · {code}" if label else code)
                objects[entity.key] = pair[kind] = entity
                link = Edge(entity, dataset, "listed_in", "记录在", f"「{column}」列登记了 {code}", dataset.href)
                edges[link.key] = link
            if "project" in pair and "customer" in pair:
                if conflict:
                    link = Edge(pair["customer"], pair["project"], "needs_review", "编号冲突，待核对",
                                f"《{dataset.label}》在同一行登记了这两个编号，但其他行的名称不同。请核对原表，暂不确认归属。",
                                dataset.href)
                else:
                    link = Edge(pair["customer"], pair["project"], "customer_project", "关联项目",
                                f"《{dataset.label}》在同一行登记了客户编号和项目编号", dataset.href)
                edges.setdefault(link.key, link)
    return list(objects.values()), list(edges.values())


async def collect_business(request, *, version=None):
    from fastapi import HTTPException
    from app.api.v1.data import _scoped_data_read, _list_data_files

    async def read(row):
        try:
            rows = await _scoped_data_read(row["filename"], request, row["version_id"], business=True)
        except HTTPException as exc:
            if exc.status in {403, 404, 415, 422}:
                return None
            raise
        if rows:
            href = "/data?" + urlencode({"filename": row["filename"], "version": row["version_id"]})
            return Node("dataset", row["dataset_id"], row["version_id"], row["filename"], href), rows
        return None

    catalog = (await asyncio.to_thread(_list_data_files, request, header_filter=may_contain_identifiers))["files"]
    records = [row for row in catalog if row.get("version_id") and (not version or row["version_id"] == version)]
    tables = []
    for start in range(0, len(records), 3):
        if await request.is_disconnected():
            return [], []
        batch = await asyncio.gather(*(read(row) for row in records[start:start + 3]))
        tables.extend(result for result in batch if result)
    return await asyncio.to_thread(business_objects, tables)
