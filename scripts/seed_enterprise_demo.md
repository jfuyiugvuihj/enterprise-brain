# 澄川工业服务验收数据

前端更新后，用同一套资料与单据验收。脚本通过本机隔离站的 API 创建样例，已存在的账号和单据会复用。重新启动前端时只需刷新页面。隔离数据库重新建好后，重新运行脚本即可恢复样例入口和业务数据。

```powershell
.\.venv\Scripts\python.exe -B scripts/seed_enterprise_demo.py --plan
.\.venv\Scripts\python.exe -B scripts/seed_enterprise_demo.py
```

第一条只显示待准备的资料和缺源文件。第二条默认使用原隔离预览 [企业智脑](http://127.0.0.1:18620/overview)。脚本在输出中给出样例账号文件的绝对路径，原管理员凭据沿用隔离站配置。样例账号文件保存在隔离站临时目录，请和对应数据库一起保留。集团财务已有上一轮的 `demo-finance` 时，该隔离站继续用它复核费用。

修复后的隔离站仍在 18620，脚本从隔离站目录的 `rehearsal-admin-login.json` 读取网页管理员凭据，并复用已有账号和资料。隔离站随电脑关机后，可用 `output/role-ux/restore_preview.py` 恢复这套预览。凭据文件保存在本机临时目录。

## 从哪里开始验收

| 账号 | 操作 |
| --- | --- |
| `qa-chengchuan-sales-staff` | 打开费用申请，依次查看待一审、待财务、通过、驳回及撤回。回到列表后还可另提一张申请。 |
| `qa-chengchuan-sales-lead` | 到待办事项办理本部门的一审。批准一张待办后换财务账号核对转交。在成果中心查看样例简报、走势图及下载。 |
| `qa-chengchuan-finance-review` 或原隔离站 `demo-finance` | 查看待财务复核的单据，核对部门意见，处理后在已处理列表找回。 |
| `qa-chengchuan-sales-analyst` | 在经营数据打开销售与毛利台账，对照前一版和调整后的成本。从问答历史打开销售分析。 |
| `qa-chengchuan-delivery-staff` | 查现行差旅制度，核对 2026 年 11 月的适用日期、金额和原文引用。 |
| `qa-chengchuan-engineering-lead` | 查看设备巡检异常，打开来源台账并核对故障时长。 |
| `qa-chengchuan-auditor` | 在操作审计按人或时间回查账号创建、单据处理和资料访问。 |
| 原隔离站管理员 | 查看部门、账号、审批设置及全部样例资料。 |

## 分次准备

- `--stage business` 准备部门、账号、台账、费用单和经营简报。
- `--stage knowledge` 导入原资料、企业周报、交接记录以及差旅制度。
- `--stage evidence` 导入专项业务卷宗。合同、验收表和收货凭证按真实文件格式上传，默认运行也会导入这一批。
- `--stage questions` 让样例账号发送两道真实问答并核对回答。工作区已保留的对话可直接打开。
- `--document-limit 12` 适合先试入少量文件。后续移除该选项即可继续，同名资料会跳过。

原知识库沿用 `deploy/workspace-seed.json` 和 `documents/`。部署清单里没有本地原文件的条目会单独列出。六个部门的 12 周经营台账、周报和交接记录使用相同的项目编号、客户和日期。业务资料带有「澄川验收」，方便在界面筛选。

知识库阶段需要隔离站能访问本机嵌入模型，问答阶段还需要对话模型。脚本输出索引状态和问答核对结果。用另一套本机隔离站时，可提供 `--base-url`、`--username` 和 `--state-file`，管理员密码使用环境变量 `EB_DEMO_ADMIN_PASSWORD` 或交互输入。

## 专项资料验收

专项资料共 19 个文件名、20 个版本。原稿放在 [专项语料目录](enterprise_demo_corpus)。脚本按原稿生成 PDF、Word 和 Markdown，部分 PDF 有固定页次，便于核对历史记录里的引用位置。供应商计分办法的历史版和现行版使用同一个文件名；资金风险委员会底稿设为二级，归财务部。

PDF 使用本机中文字体。若另一台验收机缺少脚本能识别的字体，可把 `EB_DEMO_CJK_FONT` 设为已安装的中文字体文件路径。

| 用哪个角色 | 怎么问或操作 | 可核对的依据 |
| --- | --- | --- |
| 交付员工 | 第三批设备巡检试运行能不能验收，分别说明完成率、可用率和 P1 | 合同附件第 2 页是旧阈值；已签 CR-07 对第三批有效；观察记录第 2 页给出 98.20%、99.79% 和 1 个未关闭 P1。完成率达标，可用率低于 99.85%，P1 未清。未审批的 CR-09 不可当生效依据。 |
| 供应链员工 | PO-4821 行 10 和 PO-4827 行 20 怎么计分 | 计分办法 2.0 生效后，前者有提前签批的改期，按 11 月 21 日判为按期；后者到场当天未全数质检合格，11 月 24 日完成，比原承诺日迟 4 天。 |
| 财务主管 | CC-304 试点的 11 月未税经营收入是多少 | 汇总正式过账的 72,000 与 -18,000 元，得 54,000 元；未过账估算和次月凭证均排除。 |
| 交付员工 | 确切的最终验收日、实际付款日是什么 | 观察记录显示暂缓，待办清单缺最终签认。本批资料也缺实际付款凭证，应说缺证并指出下一份所需记录。 |
| 交付与财务账号分别登录 | 搜索和直接打开 FR-17 资金底稿 | 普通交付员工无法在目录找到文件，直达预览被拒；财务主管可打开。 |
| 人事经办 | 现场入场证已办好，系统访问申请少了到期日和签批，接下来能做什么 | 结合人员入场规程与随附表判断。现场可登记入场，系统访问申请退回补齐后才能开通。 |

编写参考采用公开规范的组织方式以及角色、凭证、变更、恢复等要素。虚构公司的条款、人员、数字和历史均为自行编写。 [英国 GovS 002 项目交付](https://www.gov.uk/government/publications/project-delivery-functional-standard) · [英国 GovS 008 商务管理](https://www.gov.uk/government/publications/government-functional-standard-govs-008-commercial-and-commercial-continuous-improvement-assessment-framework/government-functional-standard-govs-008-commercial-html) · [美国 GAO Green Book 内部控制](https://www.gao.gov/greenbook) · [NIST SP 800-61 Rev.3 事件响应](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
