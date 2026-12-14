"""Business fixtures for the fictional Chengchuan Industrial Services company."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta

NAME = "澄川"
LABEL = "【澄川验收】"
NAMESPACE = "qa-chengchuan"
START = date(2026, 9, 14)

# Each department has its own uploader, first reviewer and staff member.
DEPARTMENTS = {
    "sales": ("市场销售部", "客户续约和新客户签约", "销售台账、商机记录与合同"),
    "delivery": ("项目交付部", "交付验收和现场服务", "项目周报、验收清单与现场工单"),
    "purchasing": ("供应链部", "供应商履约和采购到货", "采购台账、合同及到货凭证"),
    "finance": ("财务部", "费用审核和月度经营分析", "预算、报销明细与经营台账"),
    "people": ("人事行政部", "员工入职、培训和日常保障", "培训记录、考勤和行政登记"),
    "engineering": ("研发运维部", "产品迭代和故障跟进", "变更单、测试记录与运行日志"),
}

PROJECTS = (
    ("CC-301", "华东备件云", "宁波", "蓝沚精密"),
    ("CC-302", "园区能耗试点", "杭州", "越微智造"),
    ("CC-303", "仓储补货优化", "苏州", "顺汀轻工"),
    ("CC-304", "设备巡检升级", "上海", "东序设备"),
    ("CC-305", "质量追溯二期", "嘉兴", "禾澈新材"),
    ("CC-306", "售后服务平台", "合肥", "北陌仪器"),
)

TOPICS = {
    "sales": ("客户跟进", "报价复盘", "合同交接", "续约走访"),
    "delivery": ("现场勘查", "交付验收", "风险跟踪", "使用培训"),
    "purchasing": ("供应商评审", "采购跟单", "到货质检", "备件调拨"),
    "finance": ("月结核对", "费用回顾", "预算预警", "经营复盘"),
    "people": ("入职培训", "岗位交接", "出行保障", "内部演练"),
    "engineering": ("缺陷处置", "运行巡检", "版本验证", "变更评审"),
}


def artifact_name(title):
    return f"{LABEL}{title}"


def sales_rows():
    rows = []
    for week in range(12):
        for index, (key, project, city, customer) in enumerate(PROJECTS):
            start = START + timedelta(weeks=week, days=index % 5)
            revenue = (
                26000
                + 1500 * index
                + 700 * week
                + (11000 if week == 8 and index == 3 else 0)
            )
            cost = (
                15200
                + 820 * index
                + 310 * week
                + (12000 if week == 8 and index == 3 else 0)
            )
            rows.append(
                {
                    "日期": start.isoformat(),
                    "项目编号": key,
                    "项目": project,
                    "城市": city,
                    "客户": customer,
                    "负责部门": DEPARTMENTS["sales"][0],
                    "销售额": revenue,
                    "成本": cost,
                    "毛利": revenue - cost,
                }
            )
    return rows


def operating_tables():
    sales = sales_rows()
    by_team = {key: [] for key in DEPARTMENTS if key != "sales"}
    for week in range(12):
        for index, (key, project, city, customer) in enumerate(PROJECTS):
            common = {
                "日期": (START + timedelta(weeks=week, days=index % 5)).isoformat(),
                "项目编号": key,
                "项目": project,
                "城市": city,
                "客户": customer,
            }
            spike = week == 8 and index == 3
            by_team["delivery"].append(
                {
                    **common,
                    "交付工时": 26 + index * 2 + week,
                    "逾期任务": 4 if spike else (week + index) % 2,
                    "验收状态": "待整改"
                    if spike
                    else ("通过" if week > 8 else "进行中"),
                }
            )
            by_team["purchasing"].append(
                {
                    **common,
                    "采购额": 4800 + week * 215 + index * 310,
                    "预计到货天数": 5 + index % 3,
                    "实际到货天数": 12 if spike else 5 + index % 3,
                    "到货状态": "延期" if spike else "已到货",
                }
            )
            budget = 1800 + index * 140
            by_team["finance"].append(
                {
                    **common,
                    "费用预算": budget,
                    "实际支出": budget + 680 if spike else budget - 120 + week * 10,
                }
            )
            by_team["people"].append(
                {
                    **common,
                    "培训类型": ("新员工", "产品操作", "安全")[index % 3],
                    "应到人数": 6 + index,
                    "实到人数": 5 + index,
                    "办结": "是" if week > 3 else "否",
                }
            )
            by_team["engineering"].append(
                {
                    **common,
                    "变更次数": 1 + index % 3,
                    "故障分钟": 160 if spike else 5 + (week * index) % 19,
                    "发布状态": "回退待复盘" if spike else "正常",
                }
            )
    return [
        ("sales", "销售与毛利台账", sales),
        ("delivery", "交付工时与验收台账", by_team["delivery"]),
        ("purchasing", "采购与到货台账", by_team["purchasing"]),
        ("finance", "预算与支出对照表", by_team["finance"]),
        ("people", "培训与出勤台账", by_team["people"]),
        ("engineering", "变更与故障登记表", by_team["engineering"]),
    ]


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def month_totals(rows):
    result = {}
    for row in rows:
        month = row["日期"][:7]
        sales, cost = result.get(month, (0, 0))
        result[month] = (sales + row["销售额"], cost + row["成本"])
    return result


def policy_editions():
    for threshold, effective, label, suffix in (
        (420, "2026-09-01 至 2026-10-31", "历史版", "2026 年 10 月 31 日停止适用。"),
        (
            480,
            "2026-11-01 起",
            "现行版",
            "按费用发生日期选用制度，从 11 月 1 日起用本版。",
        ),
    ):
        body = (
            f"澄川工业服务差旅费用管理办法（{label}）\n"
            f"适用日期：{effective}。{suffix}\n\n"
            "出差前先取得任务指派，报销时填写项目编号、客户地点、行程及业务用途。附交通票据和住宿发票。"
            f"杭州、宁波和苏州的住宿费每人每晚最高 {threshold} 元，上海每晚最高 {threshold + 150} 元。"
            "市内交通每天最高 80 元。部门一审核对必要性、期间及项目归属，财务复核核对金额、合规票据和适用版本。"
            "缺少发票或超标准的项目应注明原因，仍须按部门一审和财务复核办理。"
            "用于项目费用复盘时，由财务按项目编号核对支出和预算，区分已报销、审批中及已撤回的单据。\n"
        )
        yield body


def company_documents():
    tables = {key: rows for key, _, rows in operating_tables()}
    for team, (department, responsibility, references) in DEPARTMENTS.items():
        for week in range(12):
            start = START + timedelta(weeks=week)
            end = start + timedelta(days=6)
            for variant in range(2):
                project_index = (week + variant) % len(PROJECTS)
                project_id, project, city, customer = PROJECTS[project_index]
                topic = TOPICS[team][(week + variant) % 4]
                row = tables[team][week * len(PROJECTS) + project_index]
                fields = "，".join(
                    f"{key}为{value}"
                    for key, value in row.items()
                    if key
                    not in {"日期", "项目编号", "项目", "城市", "客户", "负责部门"}
                )
                situation = (
                    "本周出现需要跟进的异常，负责人先核对原始凭证，不能把计划值填成实绩。"
                    if week == 8
                    else "本周按既定目标推进，有待核对事项需保留实际状态。"
                )
                doc_type = "周报" if variant == 0 else "工作交接"
                title = f"{department}｜{start:%m-%d}｜{project}｜{topic}{doc_type}".replace(
                    "｜", " - "
                )
                text = (
                    f"澄川工业服务｜{title}\n"
                    f"文件编号：CC-{team.upper()}-{week + 1:02d}-{variant + 1}。记录期间：{start} 至 {end}。\n\n"
                    f"项目 {project_id}「{project}」在{city}推进，客户为{customer}（虚构）。{department}负责{responsibility}。"
                    f"本周主题为{topic}，核对依据包括{references}。部门台账记录：{fields}。{situation}\n\n"
                    f"后续操作：在「{project}」工作记录中核对本条日期和项目编号，周报期间保持为 {start} 到 {end}。"
                    + (
                        "下周一追加实际结果，涉及费用变更走费用申请，旧记录保留用于比较。"
                        if variant == 0
                        else "交接给下一个经办人前须标明未完成事项、影响范围和核对人，避免重复安排或重复入账。"
                    )
                )
                yield team, artifact_name(title + ".txt"), text.encode("utf-8")
