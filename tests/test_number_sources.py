"""Authorized lines behind a clicked figure, using real sheets and exported workbooks."""
from io import BytesIO
from types import SimpleNamespace

import pytest
from openpyxl import Workbook, load_workbook

from app.agents.contracts import Principal
from app.agents.number_sources import detail_workbook, source_rows
from app.agents.tools import _calculation_scope
from app.common.rbac import filter_dataframe_rows
from app.tools.excel import filter_explicit_categories, load_excel, profile_dataframe


def original(path, question, owner):
    record = SimpleNamespace(filename=path.name, version_id="stock:v1", storage_path=path)
    frame = load_excel(str(path), query=question)
    frame = filter_dataframe_rows(frame, owner.role, owner.department, department_ids=owner.department_ids)
    profile = profile_dataframe(frame)
    run = dict(calculation_run_id="calc", request_id="req", dataset_version_id=record.version_id,
               parameters=dict(operation="analyze_data", filename=path.name, query=question),
               result=dict(rows=len(frame), analysis_scope=_calculation_scope(frame, question),
                           numeric_statistics=profile["columns"]))
    return record, None, owner, run


def test_receipt_ids_line_breaks_and_unauthorized_rows(tmp_path):
    path = tmp_path / "明细.csv"
    path.write_text('单据号,密级,费用金额,用途\n001,1,120,"上行\n下行"\n\n002,3,880,保密\n003,1,0,=1+2\n',
                    encoding="utf-8-sig")
    manager = Principal.from_user(dict(username="leader", role="manager", department="研发"))
    admin = Principal.from_user(dict(username="admin", role="admin"))
    args = original(path, "请统计费用金额合计", manager)
    data = source_rows(*args, "total", "费用金额", "120.00")
    assert data["restricted"] and [r["line"] for r in data["rows"]] == [1, 2]
    assert "保密" not in str(data)
    sheet = load_workbook(BytesIO(detail_workbook(data)))["原始记录"]
    assert sheet.max_row == 3 and sheet["B2"].value == "001" and sheet["D3"].value == 0
    assert sheet["E3"].data_type == "s" and sheet["E3"].value == "=1+2"
    admin_args = original(path, "请统计费用金额合计", admin)
    full = source_rows(*admin_args, "total", "费用金额", "1,000.00")
    assert [r["line"] for r in full["rows"]] == [2, 5, 6]
    with pytest.raises(ValueError):
        source_rows(*admin_args[:2], manager, admin_args[3], "total", "费用金额", "1,000.00")


def test_sheet_and_version_are_part_of_the_answer(tmp_path):
    path = tmp_path / "费用.xlsx"
    book = Workbook()
    book.active.append(["费用金额"])
    book.active.append([999])
    sheet = book.create_sheet("报销明细")
    sheet.append(["单据号", "费用金额"])
    sheet.append(["007", 42])
    sheet.append([])
    sheet.append(["008", 44])
    book.save(path)
    args = original(path, "请在工作表「报销明细」统计费用金额平均值",
                    Principal.from_user(dict(username="admin", role="admin")))
    data = source_rows(*args, "mean", "费用金额", "43.00")
    assert data["sheet"] == "报销明细" and [r["line"] for r in data["rows"]] == [2, 4]
    with pytest.raises(ValueError):
        source_rows(*args, "mean", "费用金额", "999.00")
    args[0].version_id = "stock:v2"
    with pytest.raises(ValueError):
        source_rows(*args, "mean", "费用金额", "43.00")


def test_equal_record_values_still_open_the_clicked_line(tmp_path):
    path = tmp_path / "明细.csv"
    path.write_text("单据号,费用金额\n001,42\n002,42\n003,91\n", encoding="utf-8-sig")
    args = original(path, "请统计费用金额合计", Principal.from_user(dict(username="admin", role="admin")))
    data = source_rows(*args, "record", "费用金额", "42", label="2")
    assert [r["line"] for r in data["rows"] if r["matched"]] == [3]
    for label in ("0", "3", "4", "-1"):
        with pytest.raises(ValueError):
            source_rows(*args, "record", "费用金额", "42", label=label)


def test_short_table_name_does_not_override_a_real_filter(tmp_path):
    path = tmp_path / "冬季联检 CC-308 复测费用核算.csv"
    path.write_text("用途,费用金额\n印刷,42\n耗材,44\n", encoding="utf-8-sig")
    data = load_excel(str(path))
    question = "请统计复测费用表的费用金额合计，只看工作表「差旅明细」。"
    assert len(filter_explicit_categories(data, question, source_filename=path.name)) == 2
    with pytest.raises(ValueError):
        filter_explicit_categories(data, question, source_filename="其他明细.csv")
    data.loc[0, "用途"] = "复测费用表"
    assert filter_explicit_categories(data, question, source_filename=path.name)["费用金额"].tolist() == [42]

