"""Supplement the isolated Chengchuan demo. Dry run by default; --apply only on the named local site."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import mimetypes
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import requests
from enterprise_demo_data import DEPARTMENTS, PROJECTS, csv_bytes, operating_tables

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "output/role-ux/knowledge-expansion"
KEYS = OUT.parent / "chengchuan-rebuilt/.venv/var"
BASE = "http://127.0.0.1:18682/api/v1"
ADMIN = "preview-lab-admin"
P = "冬季联检"
DEPTS = list(DEPARTMENTS)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(name, obj):
    path = OUT / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def who(key):
    return ADMIN if key == "admin" else "qa-chengchuan-" + key


@lru_cache(None)
def session(key):
    user = who(key)
    passwords = {
        **read(KEYS / "chengchuan-demo-logins.json"),
        **read(KEYS / "original-recovered-logins.json"),
        ADMIN: read(KEYS / "operator.json")["admin"],
    }
    s = requests.Session()
    s.trust_env = False
    r = s.post(
        BASE + "/login",
        json={"username": user, "password": passwords[user]},
        timeout=12,
        allow_redirects=False,
    )
    r.raise_for_status()
    a = r.json()
    if a["username"] != user or a["must_change_password"]:
        raise ValueError(key)
    s.headers.update(Authorization="Bearer " + a["token"])
    return s


def api(key, path, method="GET", **kw):
    r = session(key).request(
        method, BASE + path, timeout=130, allow_redirects=False, **kw
    )
    if r.status_code != 200:
        raise RuntimeError((key, path, r.status_code, r.text[:210]))
    return r.json()


def catalog(key="admin"):
    return {r["filename"]: r for r in api(key, "/documents/catalog")["documents"]}


def upload(doc, existing):
    name, actor, level, share, editions = doc
    path = "/documents/" + quote(name, safe="")
    progress = read(OUT / "receipts.json") if (OUT / "receipts.json").exists() else {}
    prior = progress.get(name, {})
    done = prior.get("version", 0)
    if existing:
        if (
            not done
            or done != existing["version"]
            or int(existing["classification"]) != level
        ):
            raise ValueError(("同名或版本变化，保留现有文件", name))
        if (
            existing["owner_id"] != who(actor)
            or existing.get("index_status") != "indexed"
        ):
            raise ValueError(("归属或索引异常，保留现有文件", name))
        if prior["signature"] != signature(doc):
            raise ValueError(("内容变化，禁止覆盖", name))
        if done == len(editions) and (not share or prior.get("shared")):
            return
    elif done:
        raise ValueError(("上次存在，当前已移除，跳过", name))
    for i, data in enumerate(editions[done:], done + 1):
        is_table = name.endswith((".csv", ".xlsx"))
        fields = {"classification": str(level)}
        if not is_table:
            fields["expected_version"] = str(i - 1)
        payload = render(name, data)
        result = api(
            actor,
            "/upload-excel" if is_table else "/upload",
            "POST",
            data=fields,
            files={
                "file": (
                    name,
                    payload,
                    mimetypes.guess_type(name)[0] or "application/octet-stream",
                )
            },
        )
        if not is_table and result.get("index_status") != "indexed":
            raise RuntimeError(
                (name, result.get("index_status"), result.get("index_reason"))
            )
        progress[name] = {
            "version": i,
            "signature": signature(doc),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        save("receipts.json", progress)
        print(name, i, flush=True)
    if share and not prior.get("shared"):
        api(
            "admin",
            path + "/visibility",
            "PUT",
            json={"visibility": "enterprise_shared"},
        )
        progress[name]["shared"] = True
        save("receipts.json", progress)


def signature(doc):
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False).encode()).hexdigest()


def render(name, body):
    if name.endswith(".csv"):
        return csv_bytes(body)
    buf = io.BytesIO()
    if name.endswith(".xlsx"):
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        sheet = wb.active
        sheet.title = "联检记录"
        sheet.freeze_panes = "B2"
        sheet.append(list(body[0]))
        for row in body:
            sheet.append(list(row.values()))
        for i in range(len(body[0])):
            sheet.column_dimensions[get_column_letter(i + 1)].width = 23
        sheet.auto_filter.ref = sheet.dimensions
        wb.save(buf)
    elif name.endswith(".docx"):
        from docx import Document

        d = Document()
        d.core_properties.author = "澄川工业服务"
        d.add_heading(Path(name).stem, 0)
        for line in body.splitlines():
            if line.startswith("## "):
                d.add_heading(line[3:], 2)
            else:
                d.add_paragraph(line)
        d.save(buf)
    elif name.endswith(".pdf"):
        from app.tools.export import _render_pdf_report

        sections = [{"type": "summary", "period": "2026 年冬季联检"}]
        for line in body.splitlines():
            sections.append(
                {"type": "heading", "level": 2, "content": line[3:]}
                if line.startswith("## ")
                else {"type": "text", "content": line}
            )
        return bytes(_render_pdf_report(Path(name).stem, sections, None).output())
    else:
        return body.encode("utf-8")
    return buf.getvalue()


def run():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--apply", action="store_true")
    args.add_argument(
        "--group", choices=["shared", "teams", "board", "tables", "cases", "rows"]
    )
    args = args.parse_args()
    logging.disable(logging.WARNING)
    OUT.mkdir(parents=True, exist_ok=True)
    records = list(fixtures())
    if len({d[0] for _, d in records}) != len(records):
        raise ValueError("重名")
    save(
        "plan.json",
        [
            {
                "group": g,
                "name": n,
                "actor": a,
                "level": l,
                "shared": s,
                "versions": len(e),
            }
            for g, (n, a, l, s, e) in records
        ],
    )
    print(Counter((g, d[2]) for g, d in records), flush=True)
    if not args.apply:
        return
    existing = catalog()
    if (
        not {
            "【澄川验收】差旅费用管理办法.txt",
            "【澄川演练】CC-304 现场复测证据交接.md",
        }
        <= existing.keys()
    ):
        raise ValueError("站点不符")
    if not (OUT / "before.json").exists():
        save("before.json", existing)
    originals = read(OUT / "before.json")
    if not originals.keys() <= existing.keys():
        raise ValueError("原演练资料缺失，请核对演练站与备份。")
    receipts = read(OUT / "receipts.json") if (OUT / "receipts.json").exists() else {}
    tables = {r["filename"] for r in api("admin", "/data-files")["files"]}
    for group, doc in records:
        if args.group and args.group != group:
            continue
        name = doc[0]
        if group in ("tables", "rows") and (name in tables) != (name in existing):
            raise ValueError(("经营表已注册，须核对知识库", name))
        if name in receipts and name not in existing:
            print("已移除，不自动恢复", name)
            continue
        upload(doc, existing.get(name))
    print("本组完成")


def fixtures():
    batches = [
        "北仓手持机",
        "动力房电表",
        "西库周转箱",
        "三号线巡检仪",
        "喷涂批次码",
        "返厂工单",
    ]
    checks = [
        "离线补传后同一出库单不重复扣减",
        "断电恢复后分时电量不重复累加",
        "退货复入库后货位数量与实物一致",
        "异常复测后保留原始照片及设备序列号",
        "补印标签后可回溯到原生产批次",
        "换机返厂后客户可查看整条维修记录",
    ]
    for j, (code, project, city, customer) in enumerate(PROJECTS):
        topic = batches[j]
        test = checks[j]
        ref = f"WL-{301 + j}"
        intro = f"{code} {project} · {customer}（{city}） · {ref}。本次仅涉及{topic}，不替代原合同验收。"
        part = f"{P} {code} {project}"
        formal = f"本轮联合检查定在 2026 年 12 月 {21 + j} 日，地点为{city}客户现场。首轮抽查 {18 + j * 3} 件，留存 {3 + j} 份带编号的对照记录。"
        yield (
            "shared",
            (
                part + " 联合检查通知.docx",
                "delivery-lead",
                1,
                True,
                [
                    f"""{intro}
## 什么时候到场
{formal}由交付负责人登记到场人员，客户班长确认现场编号。遇到停线，保留已完成的记录，另约时间补齐，不要把未检查项填成通过。
## 各部门分工
现场检查目标为{test}。供应链核对批次，研发记录复测前后的系统表现，销售负责向客户回传已确认的结论。财务只接收双方签字的结算清单。
## 应交材料
每组至少提供原始记录、复测记录和客户签认页。缺少签字时标记为待补签。现场异常按 {ref} 关联，跨项目不得合并记录。此通知没有批准额外费用，也没有给出最终付款日期。"""
                ],
            ),
        )
        versions = []
        for revision, amount in enumerate((22 + j, 27 + 2 * j, 34 + 3 * j), 1):
            versions.append(f"""{intro}
## 执行日期
第 {revision} 版自 2026 年 12 月 {1 + (revision - 1) * 7} 日起执行，替代本单之前的安排。值班员收到现场异常后，应在 {amount} 分钟内完成首次回电。该时限仅用于{topic}，与故障修复承诺无关。
## 如何计时
以值班台登记的接收时间为起点。先记录设备号、班次、当前状态和现场联系人，回电后写入拨出时间及接听结果。无人接听时再次联系项目经理，保留未接通记录，不可直接关闭工单。
## 复核与关闭
复核要点为{test}。当班交付员将原始工单与复测结果合并交给客户班长。签字后由下一班抽查时间记录，遗漏时交还原值班员补写。客户临时口头要求只记入沟通栏，不改变本单时限。""")
        yield (
            "shared",
            (part + " 现场回电规则.md", "engineering-lead", 1, True, versions),
        )
        yield from details(j, part, code, intro, test, topic, ref)
    for team in ("delivery", "finance"):
        rows = []
        for j, (code, project, city, customer) in enumerate(PROJECTS):
            for level, stage in enumerate(("登记", "复核", "稽核"), 1):
                rows.append(
                    {
                        "项目编号": code,
                        "项目": project,
                        "城市": city,
                        "客户": customer,
                        "核查环节": stage,
                        "密级": level,
                        "复查编号": f"{team[:3].upper()}-{301 + j}-{stage}",
                        "抽样件数": j + level * 7,
                        "说明": ["现场登记样本", "主管追加复核样本", "独立稽核样本"][
                            level - 1
                        ],
                    }
                )
        ext = ".xlsx" if team == "finance" else ".csv"
        yield (
            "rows",
            (
                P + " " + DEPARTMENTS[team][0] + " 分级抽查记录" + ext,
                team + "-lead",
                1,
                False,
                [rows],
            ),
        )


def details(j, part, code, intro, test, topic, ref):
    yield from team_docs(j, part, code, intro, test, topic, ref)
    yield from more(j, part, code, intro, test, topic, ref)


# Distinct evidence, units, control limits and escalation paths for the same six projects.
RULES = {
    "delivery": (
        "现场交班记录",
        "验收偏差复核",
        "交付工时",
        "小时",
        "逾期任务",
        "项",
        "把每次到场工时拆成安装、等待和返工三段。客户停线期间要注明等待起止时间，不能把多人并行工时当作设备停机时长。",
        "交付经理先查是否有未签认工单，再查等待是否重复登记。抽验照片要保留采集时间和工单号，签字页必须能与同一次复测对应。",
        "追加现场工时",
        12,
        2,
        "小时",
        "复测负责人",
        "改派备用班组前核对现场通行证，超出安排的部分须先取得变更单。",
    ),
    "sales": (
        "客户回访纪要",
        "续约报价复核",
        "销售额",
        "元",
        "毛利",
        "元",
        "销售助理按客户确认的交付范围整理回访单。客户提出扩项时另列预计工作量，不要把尚未签字的意向金额混入销售台账。",
        "先核对合同内原有范围和新提需求，再查是否把赠送的培训当成收费项目。对照客户盖章页、交付签收单和财务入账日期，分别记录三者的差异。",
        "续约让利上限",
        3600,
        450,
        "元",
        "大客户经理",
        "按含税报价核对总让利，超过授权额度需另行报批，不能拆成多张报价单。",
    ),
    "purchasing": (
        "到货交接单",
        "供应商履约复核",
        "采购额",
        "元",
        "实际到货天数",
        "天",
        "仓管先核对运单、采购批次和封签照片。到货日按实际收货日期登记，质检通过日期另填。代用件应单独贴签，不能直接进入可用库存。",
        "从下单确认日计算到货间隔，区分拆单发货与整批延误。对有异议的运单，调取承运签收、入库时间和退换货记录，先判断是否同一批次。",
        "应急调拨件数",
        17,
        3,
        "件",
        "采购经理",
        "只从已完成质检的库存调拨，替代规格必须经技术确认，返修件不得计入可用数。",
    ),
    "finance": (
        "费用交接清单",
        "费用差异复核",
        "费用预算",
        "元",
        "实际支出",
        "元",
        "按费用发生日归集项目费用，登记发票号、经办人和付款状态。红字发票关联原票，已冲销项目不能再次申请。同一张票跨项目分摊时保留分摊依据。",
        "先按发生日与预算期间配对，复核跨月补票和已撤销申请。超支需关联部门说明，已核销金额和暂估支出分别列出；确认实际付款须另见银行回单。",
        "差异复查金额",
        520,
        90,
        "元",
        "财务复核人",
        "单次差异达到复查金额时，先暂停该笔结转。补充票据与部门意见后再做决定，不能据此直接认定违规。",
    ),
    "people": (
        "培训点名安排",
        "补训名额复核",
        "应到人数",
        "人次",
        "实到人数",
        "人次",
        "培训签到按场次和人员编号去重。临时换班需注明原班次，远程签到须有课程完成记录。项目培训出勤不等于劳动考勤，不能直接据此扣减工资。",
        "核对缺席人员是否已在另一个班次完成相同课程。重修只记录学习情况，不重复计入首次完成。未完成安全课程的人员不得独立上岗。",
        "补训预留名额",
        3,
        1,
        "人",
        "培训主管",
        "人员名单只发给排班负责人，项目群仅发布课程安排和剩余名额。",
    ),
    "engineering": (
        "当班巡检日志",
        "故障处置复核",
        "变更次数",
        "次",
        "故障分钟",
        "分钟",
        "值班员记录首个异常、恢复时刻和受影响范围。维护窗口与业务中断分开记；同一事件的多条告警合并，不能把告警条数直接当成事故次数。",
        "用发布时间、客户端报错和回退时间三份记录核对先后。存在时间重合只能说明需要关联排查，不能直接归因于最近一次变更。恢复后抽取原异常请求复测。",
        "回退观察时长",
        45,
        5,
        "分钟",
        "当班技术负责人",
        "观察期间如再次出现同一异常，停止扩大范围并保留原始记录。连续稳定后再由值班负责人决定是否恢复。",
    ),
}


def team_comparison(team, r, a, b):
    if team == "finance":
        return f"当月实际支出减预算为 {sum(t[b] - t[a] for t in r)} 元。逐笔核查时不能用其他日期的结余抵消异常。"
    if team == "sales":
        return f"当月累计销售额 {sum(t[a] for t in r)} 元，毛利 {sum(t[b] for t in r)} 元。毛利率应以当月合计相除，不能直接平均各行毛利率。"
    if team == "purchasing":
        return f"其中 {sum(t[b] > t['预计到货天数'] for t in r)} 批晚于预计到货日。天数按批次记录，不能累加为项目连续延期天数。"
    if team == "people":
        return f"缺席合计 {sum(t[a] - t[b] for t in r)} 人次，尚不能确认涉及多少位不同员工。"
    if team == "delivery":
        return f"合计交付 {sum(t[a] for t in r)} 小时。各次记录可能重复包含一项逾期任务，不能直接相加得出独立工单数。"
    if team == "engineering":
        return f"当月变更 {sum(t[a] for t in r)} 次。台账中有 {sum(t['发布状态'] != '正常' for t in r)} 条发布状态异常的记录。"
    raise ValueError(team)


def team_docs(j, part, code, intro, test, topic, ref):
    for team, source, all_rows in operating_tables():
        r = [
            x
            for x in all_rows
            if x["项目编号"] == code and x["日期"].startswith("2026-11")
        ]
        (
            title,
            review,
            a,
            u,
            b,
            v,
            work,
            check,
            field,
            start,
            step,
            unit,
            owner,
            stop,
        ) = RULES[team]
        dept = DEPARTMENTS[team][0]
        first, last = r[0], r[-1]
        high = max(r, key=lambda t: t[b])
        lines = "\n".join(f"{x['日期']}  {a} {x[a]} {u}，{b} {x[b]} {v}。" for x in r)
        label = f"{part} {dept}"
        ticket = f"{ref}-{team[:3].upper()}"
        body = f"""{intro}
## {dept} · 交接单 {ticket}
本次交接给{owner}，依据《{source}》中 2026 年 11 月的 {len(r)} 条记录。以下日期为台账登记日，不代表客户付款日。
{lines}
## 当班操作
{work}
针对{topic}，本次交接需与项目组核对这项要求：{test}。经办人把已核实项和仍缺材料的项分开登记。不同日期的凭证不要互相替用。
## 交接时确认
请将 {first["日期"]} 与 {last["日期"]} 两次原始记录一并附在交接单后。若发现项目编号或客户名称不符，先由登记人更正，再转交{owner}。本单不含管理审批额度。"""
        yield (
            "teams",
            (
                label + " " + title + (".docx" if j % 2 else ".md"),
                team + "-staff",
                1,
                False,
                [body],
            ),
        )
        limit = start + j * step
        delta = last[b] - first[b]
        calc = team_comparison(team, r, a, b)
        summary = f"""{intro}
## {dept}负责人复核决定
{ticket} 的{field}为 {limit} {unit}，仅适用于 2026 年 12 月本次冬季联检，由{owner}执行。{stop}
## 为什么需要复核
11 月《{source}》内，{b}的最高记录之一出现在 {high["日期"]}，为 {high[b]} {v}。最后一次比第一次变化 {delta:+} {v}。{calc}
{lines}
## 如何判断
{check}
重点抽看{topic}。业务验收条件为{test}。若材料无法证明已满足这一条件，应在 {ticket} 标明资料缺口，保留原始结果和后续处理意见。
## 决定边界
联检的内部授权不改变已签合同。客户提出的追加事项另立变更单，未经书面确认不得计入结算。本单不作为对外报价或付款证明。"""
        ext = (".pdf", ".md", ".docx")[(j + DEPTS.index(team)) % 3]
        yield "teams", (label + " " + review + ext, team + "-lead", 2, False, [summary])


def more(j, part, code, intro, test, topic, ref):
    yield from private_files(j, part, code, intro, test, topic, ref)
    yield from tables(j, part, code, ref)


def private_files(j, part, code, intro, test, topic, ref):
    sales = [
        r
        for r in operating_tables()[0][2]
        if r["项目编号"] == code and r["日期"].startswith("2026-11")
    ]
    total = sum(r["销售额"] for r in sales)
    profit = sum(r["毛利"] for r in sales)
    pending = 7100 + 1750 * j
    hold = 2400 + 370 * j
    reserve = hold + 1350 + 100 * j
    board = [
        (
            "例外结算决议",
            "签发",
            f"本轮暂缓结算 {hold} 元。争议清单合计 {pending} 元，其余 {pending - hold} 元仅进入待核对队列，未批准付款。",
            "首先复查客户签章和已结算批次。只有补齐缺失附件并取得双方盖章的争议处理单，才能申请解除暂缓。执行时将暂缓部分与正常结算分开，不得用其他项目的余额抵扣。",
            "签发人已否决按全部争议金额冻结的初案。项目经理只能收到需补齐的材料清单，不能把暂缓直接写为已扣款。",
        ),
        (
            "风险准备测算",
            "测算",
            f"风险准备测算值为 {reserve} 元，包含暂缓结算金额 {hold} 元和预计补检成本 {reserve - hold} 元。该数仅供压力分析，不能抵减实际销售收入。",
            f"十一月销售台账的销售额为 {total} 元，毛利为 {profit} 元。若全部补检成本在同月发生，其他条件不变，毛利会变成 {profit - (reserve - hold)} 元。暂缓结算只改变收款安排，此处不重复扣减。",
            "没有付款回单，也没有实际补检发票。收到工单后改用实际发生额重新评估，保留测算版，禁止将假设金额录为实际支出。",
        ),
        (
            "内部稽核抽样底稿",
            "调查中",
            f"稽核编号为 {ref}-R{71 + j}。从 {24 + 3 * j} 组模拟签收记录中抽查 {7 + j} 组，有 {1 + j % 3} 组编号不连续。编号不连续属于待核实事项，不代表虚报。",
            "取样先按运输批次分层，每批包含首件和末件，再补取退换货记录。逐份核对设备编号、原始照片、复测工单及签字日期。补录文件要单独列明创建和签署时间。",
            "先确认缺号是否来自作废重开，再核对签字日是否跨月。没有原始凭证不能认定损失或责任人。调查记录不作为对外回复。",
        ),
    ]
    for k, (name, state, result, method, limit) in enumerate(board):
        text = f"""{intro}
## 经营委员会 · {state}
2026 年 12 月 18 日内部复核，事项编号 {ref}-B{1 + k}。{result}
## 复核过程
{method}
本次复查以{topic}为对象，现场需证明{test}。验收组只负责确认现场状态，金额核定交由结算组另行办理。
## 暂不能确定的事项
{limit}
## 后续留档
按原项目号封存签字文件和台账快照，保留复核日期及交接记录。向客户出具说明前另行生成不含内部测算和稽核意见的版本。"""
        yield (
            "board",
            (
                part + " " + name + (".pdf", ".docx", ".md")[k],
                "admin",
                3,
                False,
                [text],
            ),
        )
    # Independent signed vs proposed amendments, deliberately sharing project and topic.
    for draft, days in [(True, 4 + j), (False, 8 + j)]:
        stage = "征求意见稿" if draft else "签署件"
        decision = (
            "尚未签署，不产生合同义务。拟"
            if draft
            else "双方于 2026 年 12 月 16 日签署，自当日起执行。约定"
        )
        body = f"""{intro}
## 冬季补检交付安排 · {stage}
{decision}在收到完整复测资料后 {days} 个工作日内交付补检说明。该期限是向客户提交说明的期限，与电话响应时限、实际修复工期无关。
## 何时起算
在客户代表确认已收到完整原始资料的下一个工作日起计，缺件期间暂停。资料必须包含{topic}的原始记录、复测记录和签字页。单方发送邮件不能认定已收齐。材料到齐日期尚未提供，因此无法确认具体到期日。
## 如何签认
联检重点为{test}。出现异议时，交付经理应在原复测单下追加说明，留存双方不同意见，不得用讨论稿替换签署件。涉及新增费用的部分另行约定。"""
        yield (
            "cases",
            (part + " 补检期限" + stage + ".docx", "delivery-lead", 2, False, [body]),
        )
    lines = [
        intro,
        "## 复盘范围",
        "仅对照原研发运维台账的十二次登记。登记日期不代表中断发生的精确时刻。下列复核动作是处理建议，不能当作已执行记录。",
    ]
    timeline = [r for r in operating_tables()[-1][-1] if r["项目编号"] == code]
    for i, r in enumerate(timeline):
        action = [
            "核实同一设备是否重复上报，核对首次出现与最后恢复的时间。",
            "比对发布前后的采集频率和丢包数，向现场索取断点前后的完整记录。",
            "抽查重试队列和补传日志，确认一次操作只形成一条正式结果。",
            "检查交接班记录和告警确认人，补齐未注明处置人的事项。",
        ][i % 4]
        lines.extend(
            [
                f"## 第 {i + 1} 周 · {r['日期']}",
                f"{ref}-T{i + 1:02d} 登记变更 {r['变更次数']} 次，故障时长 {r['故障分钟']} 分钟，发布状态为{r['发布状态']}。{action}",
            ]
        )
    lines.extend(
        [
            "## 末页复核结论",
            f"累计登记故障 {sum(x['故障分钟'] for x in timeline)} 分钟。最长一次记录为 {max(x['故障分钟'] for x in timeline)} 分钟。结案前需验证{test}。本次留档编号为 {ref}-END-{80 + j}。",
        ]
    )
    yield (
        "cases",
        (
            part + " 十二周运行复盘.pdf",
            "engineering-lead",
            2,
            False,
            ["\n".join(lines)],
        ),
    )


def tables(j, part, code, ref):
    team = DEPTS[j]
    source = operating_tables()[j][2]
    a, _u, b, _v = RULES[team][2:6]
    rows = []
    for i, r in enumerate(source):
        status = "待复核" if i % 11 == 0 else "已核实"
        if r["项目编号"] == "CC-304" and r["日期"] == "2026-11-12":
            status = "重点复查"
        rows.append(
            {k: r[k] for k in ["日期", "项目编号", "项目", "城市", "客户"]}
            | {
                "复核单号": f"WL-{team[:3].upper()}-{i + 1:03d}",
                a: r[a],
                b: r[b],
                "核对结果": status,
                "资料来源": "九至十二月台账",
                "责任组": DEPARTMENTS[team][0],
            }
        )
    name = P + " " + DEPARTMENTS[team][0]
    yield "tables", (name + " 主管核对明细.xlsx", team + "-lead", 2, False, [rows])
    cases = []
    for i in range(1, 25):
        correction = i == 19
        amount = 320 + 20 * j
        if i == 12:
            amount = None
        elif i == 7:
            amount = 0
        elif correction:
            amount = -amount
        elif i != 9:
            amount += i * 11
        cases.append(
            {
                "日期": f"2026-{11 if i <= 15 else 12}-{i + 13 if i <= 15 else i - 15:02d}",
                "项目编号": code,
                "事项编号": f"{ref}-{i:03d}",
                "单据号": f"{j + 1:02d}{i:04d}",
                "事项": "冲销"
                if correction
                else "赠送"
                if i == 7
                else "待补票"
                if i == 12
                else "领用",
                "费用金额": amount,
                "原事项编号": f"{ref}-009" if correction else "",
                "说明": "冲回上月同额领用"
                if correction
                else "尚未确认金额"
                if i == 12
                else "随设备赠送"
                if i == 7
                else "联检耗材",
            }
        )
    yield (
        "tables",
        (name + " " + code + " 耗材领用与冲销.csv", team + "-staff", 1, False, [cases]),
    )
    if j == 0:
        board = []
        for idx, (c, p, city, client) in enumerate(PROJECTS):
            hold = 2400 + 370 * idx
            board.append(
                {
                    "复核日期": "2026-12-18",
                    "项目编号": c,
                    "项目": p,
                    "客户": client,
                    "争议金额": 7100 + 1750 * idx,
                    "暂缓结算": hold,
                    "预计补检成本": 1350 + 100 * idx,
                    "风险准备测算": hold + 1350 + 100 * idx,
                    "付款状态": "尚未确认",
                }
            )
        yield "tables", (P + " 经营委员会争议结算清单.xlsx", "admin", 3, False, [board])


if __name__ == "__main__":
    run()
