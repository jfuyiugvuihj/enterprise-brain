"""Clickable regions in a registered chart or PDF, derived only from verified data."""
from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

from PIL import Image

from app.agents.number_sources import _require, calculation_frames, number_choices


def _number(run, kind, shown, field="", dimension="", label=""):
    return dict(id=run["calculation_run_id"], turn=run["request_id"],
                session=run["parameters"]["session_id"].split(":")[0],
                kind=kind, shown=shown, field=field, dimension=dimension, label=str(label))


def _metrics(run, facts):
    columns = {c["column"]: c for c in number_choices(run)["columns"]}
    for metric in facts["metrics"]:
        col = columns.get(metric["column"])
        if (col and not metric.get("blocked") and metric.get("sum") is not None
                and col["total"] == f"{metric['sum']:,.2f}" and col["mean"] == f"{metric['mean']:,.2f}"):
            yield metric


def _rgb(image):
    return image.size, hashlib.sha256(image.convert("RGB").tobytes()).digest()


def chart_numbers(image, run, facts):
    from app.tools.chart import capture_chart, line_chart, bar_chart, pie_chart, series_key
    from app.agents.tools import _chart_face_labels

    fingerprint = _rgb(image)
    metadata = json.loads(image.info.get("NumberMap", "{}"))
    candidates = []
    for m in _metrics(run, facts):
        for kind, key in (("total", "groups"), ("mean", "group_means")):
            pairs = [(k, v) for k, v in m.get(key, []) if v is not None]
            if not 1 <= len(pairs) <= 100 or len(dict(pairs)) != len(pairs):
                continue
            orderings = [pairs, sorted(pairs, key=lambda row: row[1], reverse=True)]
            for s in run["result"].get("chart_series", []):
                if s.get("dimension") == m["dimension"] and s.get("column") == m["column"]:
                    order = list(zip(map(str, s.get("labels", [])), s.get("values", [])))
                    if len(order) == len(pairs) and dict(order) == dict(pairs):
                        orderings.insert(0, order)
            for order in dict.fromkeys(tuple(order) for order in orderings):
                labels, values = map(list, zip(*order))
                identity = series_key(labels, values)
                if not metadata:
                    # Old PNGs have no geometry. A title or a list of values on its
                    # own is insufficient: accept a replay only on exact pixel identity.
                    if len(candidates) > 0 or len(labels) > 50 or max(map(len, labels)) > 128:
                        continue
                    q = run["parameters"]["query"]
                    title, x, y = _chart_face_labels("", m)
                    draw = line_chart if m.get("weekly") or "折线" in q else pie_chart if "饼图" in q else bar_chart
                    kw = {} if draw is pie_chart else dict(xlabel=x, ylabel=y)
                    series = {m["column"]: values} if draw is line_chart else values
                    with Image.open(capture_chart(draw, labels, series, title=title, **kw)) as replay:
                        if _rgb(replay) != fingerprint:
                            continue
                        metadata = json.loads(replay.info["NumberMap"])
                if identity != metadata.get("key") or len(metadata["points"]) != len(labels):
                    continue
                points = []
                for (label, amount), region in zip(order, metadata["points"]):
                    target = _number(run, kind, f"{amount:,.2f}", m["column"], m["dimension"], label)
                    if (metadata["kind"] == "pie" and kind == "total" and m["sum"] > 0
                            and not m["negative"] and not m["missing"]):
                        share = f"{100 * amount / m['sum']:.2f}".rstrip("0").rstrip(".") + "%"
                        target.update(kind="share", shown=share)
                    points.append(dict(shape=metadata["kind"], region=region, target=target))
                candidates.append(points)
    return candidates[0] if len(candidates) == 1 else []


def _plain(value):
    return "".join(str(value).split())


def _anchors(run, facts):
    """Each claim is coupled to a labelled sentence or an entire row and its header."""
    from app.agents.tools import _column_with_unit
    from app.agents.weekly_change import _show

    metrics = list(_metrics(run, facts))
    if not metrics:
        return
    first = metrics[0]
    count = str(facts["rows"])
    for m in metrics:
        field, dim = m["column"], m["dimension"]
        total, mean = f"{m['sum']:,.2f}", f"{m['mean']:,.2f}"
        group = _plain(_column_with_unit(field, m["unit"]))
        whole = _number(run, "total", total, field)
        average = _number(run, "mean", mean, field)
        records = _number(run, "count", count)
        if m is first:
            yield "计算范围内的记录数", [("", None), (total, whole), (count, records), (mean, average)], True
        yield "", [(field+"合计", None), (total, whole), ("（"+m["unit"]+"）。每条非空记录均值", None),
                   (mean, average), ("（"+m["unit"]+"）。", None)], False
        unit = "（" + m["unit"] + "）"
        missing = f"只计已填写的数值，另有{m['missing']}条缺失；" if m["missing"] else ""
        yield "", [(field+"合计：", None), (total, whole), (unit+"；"+missing+"非空记录均值：", None),
                   (mean, average), ("。", None)], False
        yield "", [(field+"平均值：", None), (mean, average), (unit+"；同一范围合计：", None),
                   (total, whole), (unit+"。", None)], False
        for name, shown, target in (("合计", total, whole), ("平均值", mean, average)):
            yield "", [(field+name+"：", None), (shown, target), ("（"+m["unit"]+"）", None)], False
        yield "", [("当前授权范围内纳入", None), (count, records), ("条记录", None)], False
        if not dim:
            continue
        for kind, groups, title in (("total", m["groups"], "合计"), ("mean", m.get("group_means", []), "平均值")):
            header = str(dim) + group + title
            for label, value in groups:
                if value is None:
                    continue
                shown = f"{value:,.2f}"
                target = _number(run, kind, shown, field, dim, label)
                row = [(label, None), (shown, target)]
                yield header, row, True
                if kind != "total":
                    continue
                if m["sum"] > 0 and not m["negative"] and not m["missing"]:
                    share = f"{100*value/m['sum']:.2f}".rstrip("0").rstrip(".")+"%"
                    ratio = _number(run, "share", share, field, dim, label)
                    yield str(dim)+group+"占筛选合计", row+[(f"{value/m['sum']:.2%}", ratio)], True
                    yield header+"占比", row+[(share, ratio)], True
                    yield "", [(str(label)+"指标值最高，占当前筛选合计的", None),
                               (f"{value/m['sum']:.2%}", ratio), ("。", None)], False
                else:
                    yield str(dim)+group+"占筛选合计", row+[("不适用", None)], True
        if m["sum"] > 0 and not m["negative"]:
            yield str(dim)+group+"占筛选合计", [("合计", None), (total, whole), ("100.00%", None)], True
        weekly = m.get("weekly")
        if not weekly or not weekly.get("groups"):
            continue
        (left, a), (right, b) = weekly["groups"][0], weekly["groups"][-1]
        a, b = Decimal(str(a)), Decimal(str(b))
        change = b-a
        row = [("首周（"+left+"起）", None), (_show(a), _number(run, "first", f"{a:,.2f}", field)),
               ("，末周（"+right+"起）", None), (_show(b), _number(run, "last", f"{b:,.2f}", field))]
        if change:
            row += [("，增加" if change > 0 else "，减少", None),
                    (_show(abs(change)), _number(run, "delta", f"{change:,.2f}", field))]
            if a > 0:
                ratio = f"{abs(change)/a:.2%}"
                row += [("（", None), (ratio, _number(run, "change", ratio, field)), ("）", None)]
        yield "", row, False
        for label, *values in weekly.get("changes", []):
            cells = [(label, None)]
            for kind, value in zip(("first", "last", "delta"), values):
                cells.append((value, _number(run, kind, f"{Decimal(value.replace(',', '')):,.2f}",
                                              field, weekly["group"], label)))
            yield weekly["group"]+"首周末周变化", cells, True


def _appendix_numbers(page, run, facts):
    """Wrapped labels may span lines. Require the header and every cell of a unique row."""
    checks = facts.get("amount_checks")
    if checks:
        # A report may contain the same missing amount in two tables. Identify
        # the amount table by all headers and the record by all three cells.
        headers = ["单号或行号", checks[0][2], "核对原因"]
        records = [(key, shown, reason) for _, key, _, shown, reason in checks]
        columns = {0: headers[1]}
    else:
        headers = facts["record_columns"]
        records = facts["records"]
        columns = {headers.index(m["column"]): m["column"] for m in _metrics(run, facts)
                   if m["column"] in headers}
    if not columns or not records or not page.lines:
        return
    rows = {}
    for i, values in enumerate(records):
        key = tuple(map(_plain, values))
        rows[key] = None if key in rows else i
    for table in page.find_tables():
        if len(table.columns) != len(headers):
            continue
        data = table.extract()
        if list(map(_plain, data[0])) != list(map(_plain, headers)):
            continue
        for cells, values in zip(table.rows[1:], data[1:]):
            index = rows.get(tuple(map(_plain, values)))
            if index is None:
                continue
            for j, field in columns.items():
                value = records[index][j]
                if not cells.cells[j] or (not checks and not re.fullmatch(r"-?\d+(?:\.\d+)?", value)):
                    continue
                chars = page.within_bbox(cells.cells[j]).chars
                if not chars or _plain("".join(c["text"] for c in chars)) != _plain(value):
                    continue
                if checks and _plain(value) != value:
                    continue
                region = [min(c["x0"] for c in chars)/page.width, min(c["top"] for c in chars)/page.height,
                          max(c["x1"] for c in chars)/page.width, max(c["bottom"] for c in chars)/page.height]
                yield dict(page=page.page_number, region=region, shape="number",
                           target=(_number(run, "amount_check", records[index][1], field, label=value)
                                   if checks else _number(run, "record", value, field, label=index+1)))


def _report_numbers(path, run, facts, charts):
    import pdfplumber

    anchors = list(_anchors(run, facts))
    headers = {_plain(h) for h, _, _ in anchors if h}
    marks = []
    with pdfplumber.open(path) as report:
        for n, page in enumerate(report.pages, 1):
            if n > 100:
                break
            active = set()
            for line in page.extract_text_lines():
                glyphs = [c for c in line["chars"] if c["text"].strip()]
                text = "".join(c["text"] for c in glyphs)
                if len(text) != len(glyphs):
                    continue
                found = {h for h in headers if h in text}
                if found:
                    active = found
                    continue
                matched_row = False
                for header, parts, exact in anchors:
                    if header and _plain(header) not in active:
                        continue
                    expected = "".join(_plain(v) for v, _ in parts)
                    if not expected or (text != expected if exact else text.count(expected) != 1):
                        continue
                    pos = text.index(expected)
                    matched_row |= exact
                    for value, target in parts:
                        end = pos + len(_plain(value))
                        if target:
                            chars = glyphs[pos:end]
                            region = [chars[0]["x0"]/page.width, min(c["top"] for c in chars)/page.height,
                                      chars[-1]["x1"]/page.width, max(c["bottom"] for c in chars)/page.height]
                            marks.append(dict(page=n, region=region, shape="number", target=target))
                        pos = end
                if not matched_row:
                    active = set()
            marks.extend(_appendix_numbers(page, run, facts))
            for embedded in page.images:
                if not charts or tuple(embedded["srcsize"]) not in {key[0] for key in charts}:
                    continue
                key = (tuple(embedded["srcsize"]), hashlib.sha256(embedded["stream"].get_data()).digest())
                box = [embedded["x0"]/page.width, embedded["top"]/page.height,
                       embedded["width"]/page.width, embedded["height"]/page.height]
                for point in charts.get(key, []):
                    marks.append(dict(**point, page=n, box=box))
            page.close()
    # Repeated numbers may have more than one interpretation. Hide ambiguous hits.
    unique = {}
    for mark in marks:
        key = (mark["page"], mark["shape"], str(mark["region"]), str(mark.get("box")))
        if unique.setdefault(key, mark) != mark:
            unique[key] = None
    return [m for m in unique.values() if m]


def artifact_numbers(artifact, original, mapping, owner, run, parents):
    spec = number_choices(run)
    if not spec or not spec["version"] or not spec["request"]:
        return []
    path = Path(artifact.storage_path)
    with path.open("rb") as stream:
        _require(hashlib.file_digest(stream, "sha256").hexdigest() == artifact.content_sha256)
    _, _, _, _, facts = calculation_frames(original, mapping, owner, run)
    if artifact.artifact_type == "chart":
        with Image.open(path) as chart:
            return chart_numbers(chart, run, facts)
    charts = {}
    for parent in parents:
        with Path(parent.storage_path).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != parent.content_sha256:
                continue
            stream.seek(0)
            with Image.open(stream) as chart:
                charts[_rgb(chart)] = chart_numbers(chart, run, facts)
    return _report_numbers(path, run, facts, charts)

