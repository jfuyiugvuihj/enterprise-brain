# V1／V2 待办（唯一工作队列·2026-10-06 改章起）

## 2026-12-14 当前批次 · 14 项验收反馈合并整改

**12 月 18 日演练版。** A–F 共 19 个交付项，E2 离岗改派包含在 E2。员工、部门负责人、财务、管理员和审计员使用同一套入口，按账号权限查看。演练站 http://127.0.0.1:18676/ 。[执行约定](../项目.md) · [计划与验收范围](superpowers/plans/2026-12-14-product-redesign.md)。本机 output/role-ux/a1-redesign 下的 收尾验收索引.html 对照 14 条反馈、17 项助手能力和 24 个原场景，记录在 record.md。原生站及隔离副本分项取证，容器只验证指定流程。窄屏均用 Chrome 模拟。本次未做整版回归、实机和生产发布。

12 月 15 日按同状态补看 C1 订单核对、B3 搜索、B1 岗位，见 c1-visual-collapsed、c1-mobile-open、b3-final-selected、b3-final-short、b1-revised、b1-revised-list 与 record.md。D–F 先按实际外框确认目标图的内容宽度、字号、间距、滚动区与固定按钮，再按同角色、同尺寸、同状态比对。

12 月 15 日追加全站快速查找，贯穿 A–F。按完整修改计划的「跨页面查找」追踪。操作记录、任务、异常、岗位、审批设置、自查和评测已有分项浏览器记录。已走查订单、毛利、部门映射草稿、资料跨页选择、问答选表、关系变化与已加载的关联对象。已核对最近查看与关注返回、关系复核换条件和草稿、指标发布选表与取消、助手待确认单条及编号联想。12 月 17 日已查 16 项人员直接关系中的第二页及第 6 个待确认操作。已补查从费用单据展开员工的两页关系，在第二页按单号定位原件并返回，见 deep-found、deep-returned、deep-collapsed。主管从审批进 CC-304 的 11 条派工明细，第 2 页输入 WO-70 从联想选到第 1 页 WO-701，查看全部匹配后搜索交付回访仅见 WO-710。清空回第 1 页，返回原单意见仍在，见 multirow-*。证据见本机 record.md 和 search-*.png，不计作整批验收。

下表是本轮唯一进度入口。每项更新状态和证据路径，遇阻写明首个偏差及允许复测的变化。下方旧批次的环境、历史结论及分项需求留作查证，不重新排队。原 24 个浏览器场景只按改动范围核对，不重复初始化演练数据。

| 顺序 | 反馈号 | 本项交付与验收终点 | 状态与证据 |
|---|---|---|---|
| A1 | 04、08、13 | 助手切换模板不串提示，确认或拒绝有反馈，返回可查同一任务并核对 PDF | 部分实测。1440-*、390-*、export-*、refusal-*、report-view-*。六模板草稿、确认、拒绝、返回下载及七页报告已走查。全站主导航、历史栏和导出卡已在演练副本复核，见 shell-final-before、shell-final-phone、shell-live-history、shell-admin-menu、shell-staff-menu。12 月 17 日实测删除最后一份草稿、按草稿开头查找、双窗迟到回执与趋势分析提示互不覆盖。报告提交前断网、已提交但丢失回执、另一窗口旧卡、重登找回同一 PDF 见 a1-dual-*、a1-phone-*、a1-final-*、a1-after-other、a1-restored-fit。执行中断网后原卡找回、重登和重下同一文件见 a1-executing-*、a1-stream-history、a1-download-*。误选分析时可保留问题改为生成报告，11 月期间、版本、拒绝见 a1-lane-compact、a1-date-*。临时隔离队列完成 9–11 月报告，a1q2-*、a1q3-*。先画图再导出分两次确认，批准后定位唯一文件，驳回后回到搜索，见 a1chart-*、a1linked-*、a1fixed-*、a1staff-*。主动中断后不可导出见 a1stopfinal-*。容器三独立登录驳回后待办 3→2，原对话同步未导出。同名问题来回切换后只拒绝所选卡，见 ccv-switch-*。18676 从通知搜索 3206937e 打开、离开和重开，未执行原单，见 demo-confirm-*。容器另验自然过期、设置收起和新建对话，见 ccv-dataset-*。 |
| A2 | 05、06、07 | 从联想和已读筛选找到跨页记录，办理后回到原位置，新通知和待办数量准确 | 按样例实测。inbox-*、review-*、a3-after-notices。跨页搜索、已读找回、手机加载及同单两条通知已走查。12 月 17 日费用列表改为按权限在服务端搜索分页。副本 42 单，第二页处理后补齐 20 条，末页清空回第二页，手机加载 42 个不同编号。见 a2-after-41、a2-after-40、a2-phone-more。副本 6 条待确认按 5 条一批加载，按尾号从联想打开第 6 条，驳回并返回原搜索，清空后改为最早在前，另验同名任务切换和断网恢复。见 many-first、many-sixth、many-focus、many-back、many-reordered、many-check-*。同一浏览器双窗口驳回后旧待办自动移除，列表 4→3，原有编号和顺序不变。另验对话中新建，已打开的待办自动接收，窄屏核对原问驳回，原对话切换未导出回执。见 updated-*、cross-current-*。容器同一账号独立登录，未读 92→91，按单号尾号切到已读，打开意见再返回仍保留筛选。不同账号财务驳回后申请人已打开的通知与今日简报同步，见 ccv-inbox-*、ccv-live-*、ccv-brief-*。通知与待办确认期限同为北京时间，见 ccv-deadline-*。未验大并发与物理跨设备，独立登录限同机。 补验中文选字无查询、选定交通费 4 条建议，按尾号及日期从 0 条切回 2 条，重置恢复首屏 20 条。断网标为已读保留原列表，联网只重查不补写。见 ccv-ime-*、ccv-offline-*。容器 ccv-event-*、ccv-brief-task/report 验撤回、改派、共享撤回、报告及图表结果。无可访问的原对话时说明原因。有文件但后续失败可查看原成果。 |
| A3 | 01、02、03、07 | 申请人查标准、传原件，一审及财务核对同一单据，申请人分步收到意见 | 部分实测。副本单号 2d017cb45b3f401c8577bedf77dc2d84，a3-*。上海与北京自查、两份附件、两级批准及独立未读通知已走查。另验两级驳回、补件重提保留原单、撤回后旧窗口失效。手机模拟上传失败排版已修。lost-* 核对服务已收单但页面断线后找回唯一原单。reassign-* 核对换人、撤权、取原件、通过到财务。补验容器 101 元与 122 元单据，从财务核对意见、驳回到员工查看两级意见并返回。只读详情首屏区分待财务、通过、驳回。见 ccv-opinion-final-*、ccv-live-*、ccv-brief-*。实机未验。 上传图片后第二件 PDF 断网，恢复时只重试 PDF。继续填写时附件均在，取消后起草不沿用已清除草稿。草稿限当前登录，最长 24 小时，退出清除。见 ccv-attachment-*、ccv-draft-*。 |
| B1 | 12 | 管理员分页面查部门、岗位、人员和权限，从成员返回原岗位，审批资格独立 | 原生副本。b1-target、b1-directory、b1-saved、b1-moved、b1-restored、b1-nav/help/direct-*、b1-admin-review。五类账号、兼任、调岗与调回、空岗和改名已走查。0044 只应用于副本。未做容器和实机验收 |
| B2 | 13 | 企业定义及别名用于回答，换版后旧报告依据可查 | 原生副本 b2-target、b2-published-1、b2-answer-first/alias/new，净销售额和别名 6700，换版 6600。b2-after 和 b2-phone-read 下载均与 b2-old.pdf 一致。b2-conflict、b2-answer-conflict 验证同名先选规则。b3-alt-conflict-phone、b3-alt-answer-other 手机可切换为实际到账 6200。 |
| B3 | 13 | 跨资料搜索，选错表可替换，打开原文返回后原问题仍在 | 原生副本 b3-mixed、b3-mobile-list、b3-doc-view、b3-expense、b3-session、b3-report-open，CC-304 分五类，报告仅说明使用同表。b3-single、b3-empty、b3-replaced、b3-undo、b3-cards、b3-picked-answer。财务撤权 b3-withdrawn-final、b3-finance-hidden/draft。副本同名文档与表格分列，表格第 2 版换第 3 版后重新选择，提示消失，问题保留。撤销部门授权后取消原选择并查无结果，见 b3-clean、b3-scope 18676 断网重试保留关键词，只重读所选分类，选用时断线清除未核实材料。手机宽度长文件名与取消选择同排，恢复后带资料返回原草稿。见 retry-all-desktop、retry-all-phone、retry-verify-lost、retry-selected-fixed、retry-ask、retry-home、retry-back-draft。 |
| C1 | 02、13 | 多表分析不重复计算，按发生日核查制度，下载结果逐行一致 | 原生副本 c1-target、c1-checked、c1-mobile、c1-return、c1-result.xlsx，订单 1000、回款 600、未收 400。c1-ambiguous、c1-issues.xlsx、c1-no-match，歧义及五类异常未误算。c1-fees-target、c1-finance、c1-finance-mobile、c1-finance-source、c1-finance.xlsx，财务核对 10/31、11/1 的上海和北京待确认项，按逐笔来源检查。双窗口 c1-outdated 旧结果清空，c1-rechecked、c1-version.xlsx 回款第 2 版 650、未收 350。c1-permitted、c1-permission-removed、c1-unshared，交付部仅计 230，撤权后清空，搜索无结果。c1-missing、c1-units、c1-corrected 手机误选列拦截后可更换。容器另验商品毛利。销售 10000 行、成本 1000 行，1000 项各 320 元共 320000 元，末项 DC-0999 可键盘选中，见 ccv-large-*。实机未验。 |
| C2 | 14 | 上传识别关联，疑似关系可核实纠错，换版前能看影响 | 原生副本 c2-target、c2-author、c2-original、c2-reject、c2-verified、c2-revoked、c2-both、c2-pending、c2-return2、c2-final2。两版引用分别复核、驳回更正、撤权、查原文再返回已走查。c2-table、c2-registered、c2-customer、c2-link-after，同名客户分列、编号冲突提醒、第 2 版修正后可回查台账。c2-links-phone、c2-stale-tab、c2-stale-reopened 两个入口分开，旧窗口不能改写新复核。副本 impact-live、impact-fixed、impact-old 已核对巡检换版，跟随新表的 51 不再命中，固定第 1 版的 50 仍能打开原记录。人员关联本人费用及审批指派，第二页单号查找、键盘选中、原件返回和筛选保留见 personkey、reviewergraph。12 月 17 日 deep-* 从单据 14dd3128 展开员工两页，按单号 16dda4db 打开 127 元原单，手机返回重查权限后保留单号、筛选和展开依据，重置筛选 16 项、收起后 9 项。恢复上限为前 100 项直接关系及 12 次分支展开。另验上传含“相关资料”和否定句的索引，只产生目标文件第 2 版的一条候选。管理员查看原文再返回，核实后员工能查图和清单，见 hint-created、hint-review、hint-confirmed、hint-graph、hint-result-phone。仅识别带书名号的完整提示句，不作为自动引用依据。换版已提示本人周报、手动模板及当前表版本的待确认项。负责人从换版页查看项目到货周报，原报告第 2 版 2 条合计 6，更新为第 3 版后停用每周生成；断网重试和取消见 week-impact-*、week-after-*、week-retry-*。驳回 851c7fb7 后原换版页 3 项变 2 项，见 decision-fixed-*。18676 保留原卡 3206937e，见 db-live-*。双表毛利按销售和成本各自的版本查历史，副本换版撤下旧结果，重新确认核算后毛利 414,640→414,540，见 pair-stale、pair-recalculated。18676 原记录 18bec468 可按表名和尾号查找，打开两份来源再返回保留筛选，取消更新不换版，见 pair-demo-*。订单回款核对和商品毛利直接计算，不产生助手待确认卡。双表样例见 C1。未验超出展开上限的分支、无明确标注的自由文本推断、多表助手待办和并发性能。补验普通句“请参照”与指定版，排除否定句。同名两项由另一人看原文，分别驳回北仓、核实南仓，见 ccv-plain-*、ccv-choice-*。 |
| C3 | 14 | 业务页直接看依据，切换列表和关系图再回原单，意见不丢 | c2-linked-table、c2-link-back、c2-zoom-kept 核对手机版本预览返回、筛选与缩放保留。c3-full、c3-panned、c3-groups、c3-inline-phone、c3-group-phone 验证全屏进退、缩放拖动、排序分组、展开与收起。c3-policy-mobile、c3-history-fixed、c3-row-2、c3-retained-desk 已走查部门一审查制度、查本人同类申请、按项目看任务明细并返回续写。c3-contract-focus、c3-contract-phone、c3-contract-escaped 查合同所在项目客户和收款，c3-calc-fixed-phone 查旧报告计算，c3-alert-recorded-phone 核对异常来源。c3-home-* 已核对最近、关注、变化、时间线、手机断网重试。c3-impact-linked-phone、target、backref、origin 已从提醒 2 生成报告，按同一报告返回原异常。容器与手机实机未验。 |
| C4 | 13 | 员工看变化和分组贡献，问答、追问、趋势图和下载报告能按原表核对 | 原生演练副本 c4-pinned、c4-follow-phone、c4-staff-result、c4-staff-receipt、c4-staff.pdf。历史追问已锁定原表第 1 版。员工从回执下载 6 页，首页图文和原始 72 行核对一致。历史追问可恢复明确的原筛选，实测 11 月 26 条、合计 1,032，改问 10 月先提示取消旧条件，周不完整时标明图未生成。见 c4-old-noweek、c4-scope。整月范围可写“2026年9月到11月”。第 1 版台账筛出 68 条，合计 2,460，对照 9–10 月与 10–11 月的原表逐行复算一致，见 many-pending-3 至 5。未点击导出。12 月 17 日副本按 9–11 月、上海杭州、工时不低于 35 查询及手机宽度追问均为第 1 版 12 条合计 454，原表复算一致，见 combo-source、combo-selection、combo-finished。上述组合在原生副本实测，未验实机。容器新验缺失、基期为零、混合单位不累加、重复不报合计，见 ccv-week-*。分区到货按原记录核对 180、150、85，共 415，下载 ccv-area.pdf 共 2 页，柱状图在汇总表前，6 条明细完整。 |
| D1 | 13 | 员工从助手修改并提交费用单，能跟进同一单据 | 副本 d1-laptop、d1-mobile-final、d1-work-staff/lead、d1-saved-reload、d1-policy、d1-progress。610 元原单被驳回，重填 620 元新单 67c16778788d42aa86f9776e48733396，部门和财务批准，申请人从助手查看两级意见，见 d1-reason、d1-final-notes、d1-complete。副本移除员工部门，旧窗口首次提交被拒，重登不显示过期提示和错误待核对项。另验收单后断线找回唯一原单，见 moveresult、retrylost。实机及容器待核。 |
| D2 | 10 | 管理员从系统运行概览查到慢任务及原因，返回保留时段 | 演练副本 18676 实测不同时段、同一任务、确认与导出分时、断网恢复。临时目录连续异常 40、恢复后复发 41，通知与待办复核关闭。见 d2-comparison、d2-linked、d2-confirmation-phone、d2-todo-recovered、d2-closed-final。12 月 17 日隔离库拒绝新连接，间隔缩至 6 秒，连续两次异常，恢复后补记 57，待办和通知复核关闭。修正通知正文和办结回执矛盾，另用目录恢复 58 验证，见 db-watch-*、service-finished-*。隔离 PostgreSQL 18678 停机，按原 5 分钟间隔连续两次检查，重启后新巡检进程保留首次时间。管理员从待办和通知进入同一条 55，核实关闭后待办移除，重读残留记录未重复提醒。见 d2-interval、db-restart-*。长期运行未验。中断后漏记结束状态已修。副本员工取消后管理员看到同一条已取消、2.44 秒，返回列表一致，无成果。见 cancel-both-*。上午 3 条旧记录未补写，抽查一条管理页显示未见结果。ccv-hardware-wide、phone 实测设备采集时间、处理器、内存、存储空间读数，显存未采集与队列为零分开。 |
| D3 | 11 | 管理员能查变更前后及风险处置，审计员按权限核对导出 | 演练站已验详情、按部门和业务查找、自动筛选、费用审批经过、失败任务追查和返回、审计员只读及本页 CSV。见 d3-event、d3-phone-auditor、d3-finance、d3-task-linked。同单 8 条操作分两页，财务账号 2 条，任务详情按同一任务筛选，见 search-chain 系列。已从共享范围变动转待办，旧窗口被拦下，手机经通知完成处理，补充更正可查，原审计保留。已核实际删除、审批授权变动、短时间多次获准下载、审计员只读和普通员工入口，见 risk 系列。副本按同一确认号、文档和费用单追查已读、清除、文档引用与拒绝，见 history-refusal、history-policy、history-review 和手机图。演练站 67c16778… 原单仍仅有三条实际操作，不补造旧通知。按最早在前翻到第 2 页后返回、核对本页条数见 finish-archive-*、finish-legacy-*。 |
| E1 | 09 | 巡检按单笔或分组给出明细及依据，核实定时执行和暂停 | 演练站任务 34–39 已走查逐笔、分组、分组增减额、合计、缺列与过期。隔离调度只限任务 36，首轮提前触发，暂停后未新增记录。手机通知进入异常 44 与执行明细对应同一笔订单。见 e1-target、e1-final-tasks、e1-change-phone、e1-clock.log、e1-paused.log、e1-notification-open。任务 41 手机上纠正表头并保存，数据健康显示暂无执行记录。第 2 页明细、键盘选中、手机定时筛选返回及清空已走查，见 e1-next-detail、e1-filtered-back。副本指定第二位管理员，手机从通知进入异常 55，核对任务 50 三笔仅 X23 逾期 11 天，见 e1-duty。临时账号已停用。 |
| E2 | 07、09、13 | 异常可认领、转交、退回和复核关闭，旧待办失效 | 演练副本任务 42 产生异常 45，两人抢领仅一人成功，管理员转交，部门负责人提交，退回补交后复核关闭。原待办消失，通知和 6 条办理意见可查。复发另建 47，能回看 45。任务 43 换版后异常 46 从 8 天降到 4 天，已恢复。见 e2-journal、e2-review-ready、e2-original、e2-recovered-phone、e2-cross-detail。普通员工、其他部门无权查看。仅适用于有来源的数据巡检，系统故障与无来源旧记录沿用原流程。 |
| E2 补查 | 07、09 | 分清没有复核人和复核人中途失权，处理被搁置的单据 | 无合格人时提示联系管理员。演练副本 47 已核对负责人停用后管理员重新指派、旧窗口冲突后重新查看、复核人停用后负责人从通知进入改选、保留原意见并复核关闭，返回待办已移除。见 e2r-assign、e2r-stale、e2r-review-phone、e2r-complete。 |
| E3 | 09、13、14 | 从问题创建巡检，追查原因和关联事项，简报能打开原任务 | 演练站已核对单表单指标合计带入、草稿取消返回、模板替换、修改后启用、检查及暂停。任务 44–47 对应异常 48–51，环比、同比、无同期、上期为零、明细分页和搜索见 e3-*.png 和 record.md。任务 48、49 已核对 12 周变化、订单回款及下载文件。项目 CC-304 跟进至关闭，原表仍为待复测。三角色从通知查看简报，已核实返回保留筛选、撤回后旧待办失效。仅站内按需查看。 |
| F1 | 13 | 错答经人工核实后发布，同义问法和换版可复核 | 演练站用一份 TXT 制度验证员工反馈、管理员发布、第 1 版失效和第 2 版复核。原问和登记的另一种问法均从五个工作日改为三个工作日，历史保留原答。见 f1-stale、f1-recovered、f1-detail2、f1-synonym2。找回历史对话含断网重试和草稿保留，手机看计算到继续提问见 f1-jump-fixed、f1-jump-next。临时问题带核对前缀时曾只答将搜索，未给结论，见 f3-temporary。明确指定差旅办法时答出上海每晚 630 元，见 a1-dual-temporary。修复后原问直接给出 630 元，已打开第 2 版核对并返回，见 f1-lookup。12 月 17 日副本同一 DOCX 第 1 版两位同事分别反馈，一次核实发布，各自原对话只读本人结果，登记的同义问法返回同一版本。见 group-detail-0、group-detail-1、group-status-new、group-receipt-staff、group-receipt-lead、group-alias，去除无关项目编号误引见 quote-answer-staff。两窗口核实中新增反馈时旧发布被拒绝，重新核对 3 条后发布，员工刷新见结果，见 new-conflict、new-recheck、new-resolved、new-refreshed。副本 PDF、Markdown 分别反馈、核对原文、发布并回看原对话，见 formats-source-*、formats-result-*、formats-receipt-*。18676 员工选定 CC-304 文字 PDF 第 1 版，直接答出合格工单 982 次，不再要求上传表格，重新登录窄屏核对第 1、2 页引用，见 filecount-answer、filecount-return。容器上传单页纯扫描 PDF，原文第 1 版第 1 页，答出 347 箱、交库管员，重登窄屏仍可看，见 ccv-scan-*。多页混合扫描件及实机未验。 |
| F2 | 13 | 报告复用模板并按需更新，已有编辑保留，实际下载逐页核对 | 演练站从问答带入和成果中心建模板，核对两窗口冲突、分段更新、说明保留、跨期旧文件、筛选及取消删除。见 f2-chat-final、f2-reuse、f2-periods、f2-conflict、f2-money-return。下载的 4 份 PDF 已逐页看，早期样本分页有问题，新周报及销售报告已修正。单独提前触发一次周报任务，停用账号未生成。范围为单表、日期和单个合计项，最多 1500 条、731 天跨度，未验实机、容器及自然到点。12 月 17 日 a1chart-real.pdf、a1q2-real.pdf 曾出现第 3 页来源段后留白，已调整附录分页。新下载 f2close.pdf 四页逐页核对，第 3、4 页分别 15 和 11 行。 副本修正重复建连和复用文件名称。12 份同名报告按生成时间逐条核对，按 10 月筛到 1 份，清除回 20 项。按表名找到 5 张图表，窄屏预览返回保持原筛选。见 reads-*、chart-copy-*。 |
| F3 | 13 | 本人可管理和停用偏好，核清遗漏及受影响场景，更新走查手册 | 演练站已走查保存、停用、修改、删除、重登、换人、调离部门及两窗口冲突，更新个人设置帮助。28 个文件的 85 处原生按钮已接入统一控件，未调高上限。岗位、查找、任务返回及费用详情已定点核对。关系图节点与连线、PDF 缩放、周报计算依据及旧版分段核对见 f3-graph-edge、f3-pdf-fit、f3-basis-phone、f3-retained-summary、f3-retained-detail、f3-shared。副本员工登记依据，管理员核实发布，助手按海宁第 3 版表及第 1 版规则计算 510，已查规则编号，见 metric-bound。本机 Documents 中六页走查手册已更新，含演练凭据，不入库。12 月 18 日补齐本机截图及下载索引，旧截图保留当时页面，费用意见和确认期限以 ccv-opinion-final-*、ccv-brief-* 和 ccv-deadline-* 为准。 |

## 2026-12-12 全站按实际使用流程重新验收

**本轮从未验开始。** 负责人审查每条业务结果和实际画面，Sol 操作真实浏览器、复现并修复，Luna 清点入口、准备隔离样例、归档截图和下载文件。旧记录只用来挑复测题。隔离站为 http://127.0.0.1:18620，主站、虚拟机、打包和全量回归留在原发布计划。

### 先验一条完整路径

用给用户的隔离管理员登录，点工作台的「查计算规则」。打「住」或「住宿」，输入框下出现有意义的相关选项。鼠标点「住宿费标准」或用方向键、回车选中。直接输入完整名称点查询也要得到相同结果。

| 在哪一步 | 首次使用的人应看到什么 | 怎样发现做错了 |
| --- | --- | --- |
| 输入与选择 | 区分规则、制度原文和可继续问的问题，能改词、清空、收起 | 输「住」后立刻换「预算」，旧建议不得重新盖上来。中文输入法选字时不提交 |
| 看结果 | 展示本人能看的制度、具体条款、日期和条件，可直接打开对应原文 | 澄川样例现行版从 2026 年 11 月 1 日起，杭州、宁波、苏州每人每晚 480 元，上海 630 元。市内交通 80 元不能混成住宿标准。金额从文档读取 |
| 有条件的查询 | 未给城市时保留多地标准，给出日期时检查适用期，必要时让人补条件 | 10 月旧版是 420 和 570。找不到适用版、多个版本冲突、文件不可读时，说明缺什么，不把现行数字套给历史日期 |
| 核实与继续 | 查看原文后能回到原问题。去提问时带上问题和选中的依据，可编辑、可撤回选择，发送由用户决定 | 不丢原对话草稿，不能把机器搜到的文字说成人工核实过。具体问题「12 月 8 日上海住宿能报多少」要看到 630 和对应出处 |
| 换一种查询 | 另试「差旅费」、已登记的指标、未登记的「毛利率」、不存在的词及限制查看的文件 | 有公式给出算法、适用表和单位。找不到给出改词或提问入口。换词后旧结果消失。无权文件的名称、摘要、数量不得泄露 |

### 每一页都用下面这些操作检查

1. 从登录后的菜单、快捷入口、通知、原始链接进来。核对标题、当前对象、归属、角色、首个可点动作和退路。直接打开地址只补验旧链接，常用路径要从界面点起。
2. 看第一次使用、已有数据、零条、很多条、长名称、重名、缺字段、真实零值和没有权限。能分清还在加载、无匹配、加载失败、数据已过期。空页面提供本人能做的下一步。
3. 输入、粘贴、改错、清空、切选项、取消、切页再回、刷新、浏览器前进后退。核对草稿、已选范围、滚动位置、键盘焦点。主动清空的内容不能复活，未保存且将丢失的修改要提示。
4. 对提交类动作试双击、回车连按、两个窗口同时处理、慢响应、断线、丢回执、重新登录。先核对原任务，避免一笔业务生成两份。完成、撤回、失败、已由别人处理要各有明确结果。回到列表、再登录、换下一角色核实。
5. 对上传、报表和问答，从排队、执行、确认到产生结果逐步看。中途离开、停止、重连、资料换版、权限变化后再打开。查清产物是否存在、能否继续、由谁处理。不能以按钮变灰或转圈消失判成功。
6. 逐屏检查桌面 1440、手机宽度 390；密集表格、弹窗、菜单和输入再看 320、平板 768、文字放大、横屏和软键盘遮挡。核对长字换行、单位、日期、操作可点击、焦点顺序、弹层关闭、底部固定栏、颜色以外的状态提示。模拟尺寸和实机分别记。
7. 状态文案说清「谁做了什么、现在怎样、我能干什么」。如「未登录 · 查看部门列表」。用户正文不露接口地址、程序错误堆栈、内部状态名或大段英文。等待有反馈，失败能重试或返回，成功后能查到刚才处理的对象。

### 哪些人分别验

| 身份与变化 | 需要亲自完成的任务 | 必须反向验证 |
| --- | --- | --- |
| 首次使用、登录过期、换账号 | 改初始密码、进原入口、退出再登录 | 浏览器后退、旧标签页、搜索建议和预览都不显示上个人的信息 |
| 员工、现场人员、资料维护人、分析人员 | 查标准、传资料、选表分析、申请、看自己的结果 | 同部门、跨部门、共享、限阅、历史版本各试一次，不能操作他人待办 |
| 普通经理、指定一审、财务复核 | 处理告警、核对用途和票据、在各自轮次办理 | 有管理身份但没获指派、自己报销、审批资格被撤、流程已变化 |
| 多部门员工、调岗人员、停用与恢复账号 | 分辨主部门和兼任部门，核对正式申请按主部门流转，调岗前后核对数据范围和审批人 | 旧链接、通知、已打开弹窗、旧下载地址及新搜索结果均重新校验 |
| 审计员、管理员 | 按人和事项核查记录；管理员另做配置和恢复 | 审计员只能操作获准功能。管理账号的权限不能直接代替业务审批授权 |

### 全站功能与二级页面逐项清单

各行初始状态为未验。每行中的独立操作分别留结果，任一适用分支未验，整行保持未验或不通过。先修影响业务判断、权限、丢数据和无路返回的问题。

| 批次与入口 | 要亲手操作的过程 | 最终核对 |
| --- | --- | --- |
| 一 · 登录与导航 | 正误密码、首次改密、过期续登、退出换人、旧地址、移动端更多、侧栏收合 | 菜单、页面与角色一致，返回有路，旧内容清空 |
| 一 · 工作台 | 每张统计卡、最新文档、我的异常、继续上次对话、计算规则、切趋势期间 | 卡片数和列表范围相符，点击落到对应记录；查询按上表验 |
| 一 · 我的账号与帮助 | 查权限、改偏好、取消、保存重登；从业务页进帮助目录、文章内链、失效链接再返回 | 偏好真实生效，手册菜单名称和当前页面一致，表单草稿保留 |
| 一 · 搜索与选择 | 逐一执行下方搜词清单，兼测无结果、取消、旧结果迟到、账号切换 | 建议能点，选中后看到对应内容；缩窄屏幕不被裁切 |
| 二 · 文档 | 上传单份、多份、重复和损坏文件，等待处理，改共享，换版，打开旧版，定位页码，下载 | 文件名、版本、权限、原文及问答引用一致；失败可重试，撤销共享即时生效 |
| 二 · 经营数据 | 上传表、选列、部门映射、预览、修正版本、筛选、打开分析、下载，取消删除 | 只能看获准行；空金额与零、重复、合并单元格、日期边界逐项核算 |
| 二 · 关系探索 | 搜资料、规则、告警、报告、费用单；看来源和去向，缩放、拖动、展开、复位、列表切换，开原页返回 | 线条能说清两端含义和依据；孤立节点、无权节点、同名不同版均可分辨 |
| 二 · 资料关系维护 | 先从资料或关系探索找维护入口，另验旧地址 /graph。新文档建立候选关系、修订、拒绝或核实、发布计算规则、停用，更新原文 | 只能靠地址进入时记入口缺失。待核实关系与已发布规则分清，切版本和撤权后再查，核对旧报告采用的版本 |
| 三 · 助手与会话 | 新建、追问、切换历史、删除取消、清空、重试、停止、打开来源再回对话 | 发出的内容、原问题和引用一致，重进能查到最终回答，缺资料明确说缺什么 |
| 三 · 六个分析模板 | 经营概览、分组对比、趋势分析、费用与预算、异常核查、数据质量逐个选表、换模板、清空、返回、再进入并发送 | 各模板草稿独立。分别核算占比、两组差额、变化期间、预算差、异常依据、缺失与重复数量 |
| 三 · 分析设置与周报 | 选错资料再改、取消多选、切计算规则、切期间、无预算、单类别、规则过期、沿用旧条件再算 | 展示实际使用的表、期间、筛选、单位和版本；规则变化提醒确认 |
| 三 · 问答确认与任务 | 触发确需确认的导出，拒绝、超时、旧卡、双窗口、断线重开、切账号、取消 | 同一次确认只执行一次，旧卡不能批准新任务，新任务与新通知可辨认 |
| 三 · 图表与成果中心 | 生成图表、含图报告、多题独立或合并导出，按名称日期查找，预览、缩放、下载、回原分析、取消删除 | 浏览器实下载，逐页看图和表，核对数字、页码、标题、中文、期间与来源；旧成果可追溯 |
| 四 · 费用制度自查 | 从申请和助手找入口，按制度自动查。换日期、改金额、缺票、无标准、回看历史，另试管理员代查部门 | 旧演练手填 630 不能证明自动查对。上海 650 应超 20，杭州 650 应超 170。缺城市或每晚信息先提示补全，不能任取一个数。退出不提交申请，回原表不丢内容 |
| 四 · 我的费用申请 | 新建、提交前认清所属主部门、校验金额、取消、提交、查进度、撤回、被驳回后再办 | 列表与详情状态一致，员工知道下一步找谁、为何驳回。兼任部门不能自动改变本人单据的审核路径 |
| 四 · 待办与费用审批 | 从待办和通知进入，一审通过或驳回、财务复核、已处理回看、本人和未授权人尝试 | 同一单号、金额、两级意见及审计一致，部门通过后仍待财务 |
| 四 · 审批设置 | 授予资格、按部门选人、统一财务、换人、撤销、暂停单据重新指派 | 仅保留部门一审到财务复核；候选有资格、有归属、不能自批；旧窗口不可继续操作 |
| 四 · 通知中心 | 来源、未读、分页、单条和批量已读与清除、打开目标、返回、刷新、旧通知失效 | 数量、对象、已读状态正确。旧待办处理后新待办仍出现。跨用户状态独立 |
| 四 · 异常提醒 | 创建和取消规则、选择数据版本、巡检、筛选、看计算依据、转派、接手、继续分析、关闭 | 负责人真实收到，阈值和观测值可核对，数据恢复与人工关闭分清，返回原筛选 |
| 五 · 账号与角色 | 新建账号、重名、部门增改、岗位、跨部门、调岗、改角色、停用恢复、改密、取消 | 重新登录验证菜单、搜索、操作权；只改演练账号，保护最后一个可用管理员 |
| 五 · 任务排查 | 从一条真实失败任务找时间、发起人、出错步骤和后续结果，查关联资料 | 能解释发生了什么，区分任务失败、无记录、超出可查时间和服务不可用 |
| 五 · 响应速度 | 切换任务类型，查看已有记录、数量不足、尚未测量和明显缓慢的情况 | 缺测量不能显示为零或正常，清楚说明影响和处理办法 |
| 五 · 回答评测与配置 | 查看一次评测的题目、预期、实际、失败原因；检查模型状态、配置对照和回退入口 | 区分运行中、部分失败和结束。需要独占环境的实测单列，未执行不得记通过 |
| 五 · 操作审计 | 按人、时间、对象、结果查，清空筛选，查看未登录、失败、拒绝和成功操作 | 对照真实动作与单号，正确区分未登录、身份未记录、缺少操作详情 |

### 搜索框输入几字后，下面出现什么

| 输入位置 | 选项和点击结果 |
| --- | --- |
| 工作台查规则 | 输入「住宿」看到住宿费标准、本人可看的相关制度和问题建议。点规则看说明与条件，点文件查原文，点问题进入可编辑草稿 |
| 资料中心、经营数据、助手选资料 | 按文件名、项目编号查。区分同名文件、类型、版本和可用状态。选择器内直接显示可选行，多选需确认，取消恢复原选项 |
| 关系探索 | 输入资料名、项目编号或规则名，可选中有权限的对象。同名资料显示版本，点选后打开该版本的关系图 |
| 成果中心 | 输入「经营」出现有权限的报告或图表，显示日期和类型，保留日期筛选，选中可打开 |
| 账号、部门、岗位、审批人、告警负责人 | 只给当前操作允许查看或选择的人，重名用部门与账号区分。选中只填值，授权、保存或转派要再次明确点击 |
| 审计、排查 | 仅从有权看到的记录里提示账号或业务对象。用户仍可输完整编号查找，不能只查当前页却说全库没有 |
| 智能助手、费用类型和帮助 | 助手提供可编辑示例，费用类型提供可选常用名，帮助按文章标题到具体操作。金额、密码、审批意见、自由描述等保留正常输入 |

下拉优先完整匹配、开头匹配、同义词和包含词，去重并标类型，先显示少量，再提供查看全部。选中前保留原字，支持上下键、回车、退出键、鼠标、触屏、点外部收起。中文组词结束再查询。空白、无结果、暂时查不到、超时分别提示，允许原词直接查。新输入覆盖旧请求，清空或退出后迟到的结果不得重开下拉。输入过程中不发起问答、计算、授权或审批。候选范围跟随当前用户、部门、日期、资料权限变化。

### 2026-12-13 全站逐项交付状态

截至 2026 年 12 月 14 日，24 项操作清单均已在隔离预览验收，逐项有操作记录或截图。窄屏使用浏览器模拟。主站、虚拟机、交付包和手机实机属于各自的交付验收范围。

| 入口 | 本轮已有浏览器证据 | 仍需补验的动作 |
| --- | --- | --- |
| 登录与导航 | **通过。** 新隔离站实测登录与错误提示、首次改密、到期续登、退出换人、旧标签清理、迟到审计响应、匿名访问与历史往返、旧地址、窄屏菜单和键盘焦点。具体版本及实图见下方 | 桌面侧栏常驻，收合操作适用于窄屏。过期验证以实际登录并快进浏览器时钟触发，手机实机单独验 |
| 工作台 | **通过。** 实测统计卡、提醒原对象、续看原会话、空态、断连重试、趋势期间、住宿规则与原文。下拉遮挡和资料预览返回已修复并复验 | 浏览器桌面与窄屏通过。规则搜索的通用异常和权限变化列在第 4 项 |
| 我的账号与帮助 | **通过。** 保存、撤销、重新登录、断连保留输入、帮助返回原草稿均已实测。新回答采用指定格式，改成简洁后同题重新生成，另一员工未继承设置 | 验收覆盖文档问答页面列出的格式偏好，桌面及浏览器窄屏 |
| 搜索与选择 | **通过。** 实测资料、表格、关系、成果、帮助、部门、岗位与选人建议，补过权限变化、换账号、迟到响应、断线重试和无匹配 | 助手模板打开可编辑示例。浏览器模拟了窄屏与输入法组词，手机实机输入另记 |
| 文档 | **通过。** 已验单件与多件上传、重复、空白和损坏文件补传、回执丢失、共享撤回、PDF 证据页及换版前后的预览下载。重开原问答，旧引用仍显示并下载第 1 版 | 已核桌面及浏览器窄屏，截图和文件比对见下方 |
| 经营数据 | **通过。** 实测上传与换版、部门映射、预览、取消删除、限行下载、撤权、旧版下载保护，以及从经营数据进分析后的金额和期间核对 | 将空值、零值、合并金额和重复行逐项与原表对照，明确去重后去掉 1 行，合计 78.75 元。桌面与浏览器窄屏证据见下方 |
| 关系探索 | **通过。** 已验文档、表格、规则、提醒、费用与报告的原页往返，指标打开对应版本原文，无关系空态，两版全局与局部图，桌面和窄屏的展图操作 | 已验同名版本往返的下载原件与截图，及撤销共享后回到旧标签、旧地址和搜索均不再显示对象 |
| 资料关系维护 | **通过。** 已验维护入口、候选提取、修订、核实、驳回、发布、来源换版、权限收回及停用 | 新版原文上传后仍可追溯旧规则的已核实来源。停用后不能继续套用旧规则，原 162 小时结果和历史 PDF 保持可追溯。新版 PDF 文案复验列入第 13 项 |
| 助手与会话 | **通过。** 已验新问题、草稿返回、历史、来源往返、缺证提示、同一会话追问、取消删除、切换会话、其他账号打不开旧链接、断线保留问题、重发、停止和等待中重进 | 已核等待中另开标签后读取失败，再重试打开唯一原问题与原回答。历史日期制度匹配的独立缺陷列第 14 项 |
| 六个分析模板 | **通过。** 六个模板均从选表发送到结果，结果已与原表核对。保留原有清空、切换、返回和趋势确认下载证据 | 已补错表、缺预算、无匹配日期和单一类别，截图见下方 |
| 分析设置与周报 | **通过。** 已验编辑、期间冲突与恢复、选表、跨月周、确认、下载两页周报和返回分析。停用规则后无法复用 | 第 2 版沿原条件算得 320，第 1 版的原 PDF 仍为 300 且内容未变。生成新 PDF 的版本文案留第 13 项复验 |
| 问答确认与任务 | **通过。** 已验同一操作的双窗口确认、拒绝、过期、旧卡、跨账号隔离、断线重开、排队取消、执行恢复及实际图表下载 | 旧确认关闭后，新待办仍产生未读通知，点击打开当前操作。有效期以隔离站缩短后的实际到期验证 |
| 图表与成果中心 | **通过。** 实下销售图、含图 PDF、独立、合并和混合报告，核对金额、版本及依据。同名报告可分辨来源版本，能返回原分析。取消删除保留原报告，停用后旧窗口的下载被拒 | 无匹配数据时没有待确认事项，也没有新增成果。原账号已恢复 |
| 费用制度自查 | **通过。** 实测现行上海和杭州标准、陌生城市、改金额、缺票、每人每晚金额、回看与返回草稿、管理员代查及查看旧版原文 | 第 1 版只供有权账号读取。撤回共享时，同一份旧回执保留费用记录并隐藏制度依据；恢复共享后可再次核对 |
| 我的费用申请 | **通过。** 实测兼任员工按主部门提交、校验金额、收起后继续填写、回执丢失后找回原单、部门驳回、改填重提、撤回和查看终态 | 原驳回单与撤回的新单分别保留。临时兼任已恢复 |
| 待办与费用审批 | **通过。** 实测未获指派的员工、经理、管理员和提前进入的财务账号无法办理。部门一审、财务复核、已处理、撤回后的旧链接和审计均可核对 | 财务只收到转交给自己的待办。丢失回执后刷新找回已处理结果，另一旧窗口提交被拒。两级意见与原单一致 |
| 审批设置 | **通过。** 实测授权、撤权、暂停后改派、跨部门候选限制、无合格接手人，以及部门一审和财务复核的取消修改 | 财务办理中撤权使单据暂停，撤权前的旧窗口提交被拒。恢复资格后，同一单回到该财务待办 |
| 通知中心 | **通过。** 实测费用与告警通知、打开原事项、旧通知失效、两种管理角色分页、单条与批量已读清除、断线、取消及重进 | 交付经理的 21 条通知按实际回执变为 20 条，再清至 0 条。管理员的另一份收件箱不受影响 |
| 异常提醒 | **通过。** 实测取消草稿、按固定或最新版本巡检、查计算依据、指派与通知、继续分析并返回该提醒 | 36 触发、9 恢复、42 再次触发。固定版仍核对 36，人工关闭另记理由 |
| 账号与角色 | **通过。** 演练员工新建、重名拒绝、部门改名和调岗、岗位与角色、兼任、改密、停用和恢复均有实测 | 最后一名管理员的停用请求被系统拒绝，仍可登录。旧会话退出和旧成果下载保护已实测 |
| 任务排查 | **通过。** 实测按编号找任务、查看失败与用时、排队取消、超时、断线后重试和返回原对话 | 排队取消显示「已取消」，到时限显示失败原因，记录按原会话核对。员工和审计员无法打开任务列表 |
| 响应速度 | **通过。** 管理员真实切换问答、分析和报告，核对未开始记录与样本不足，并从速度页找到耗时 53.178 秒的已完成分析，对照 45 秒目标 | 已复验刷新、说明和从任务记录返回。样本不足时，页面提示缺多少条 |
| 回答评测与配置 | **通过。** 实际完成内置 30 题，页面能回看题目、参考答案、实际回答、引用与未通过原因。资料搜索范围已试改并恢复原值 | 本次 30 题全部有回答，24 题达到评分要求，6 题未达到。评测结果和页面验收分别记录 |
| 操作审计 | **通过。** 以实际动作核对未登录、操作失败、访问被拒绝与审批成功。按账号、对象和本机时间筛选，实测分页、清除、断线及恢复 | 未登录部门查询显示「未登录 · 查看部门列表」。已读取记录支持逐页查看 |

可查的实际画面在[操作截图对照](../output/role-ux/luna/changes.html)，具体版本和文件见下方复验记录。续验先做当前版的登录换人、搜索权限、文档换版及问答退出或断线，再做其余后台和窄屏场景。

**第 1 项正在验收。** Sol 用实际浏览器从审计和工作台入口分别验证匿名跳转，查空表单、密码焦点、错误登录、帮助和前进后退。原隔离站页面仍可打开，其数据库目录缺失必要启动文件和本机演练凭据。保留现有站的记录，另在独立数据库和账号上验证需要登录的步骤。 [桌面操作记录](../output/role-ux/sol/guest-dec13-1440-results.json) · [窄屏操作记录](../output/role-ux/sol/guest-dec13-390-results.json) · [异常画面](../output/role-ux/sol/guest-dec13-390-04-error.png) · [弹窗焦点画面](../output/role-ux/sol/guest-dec13-390-06-tab.png)

改后候选的静态浏览器验证，打开弹窗后焦点在关闭按钮，Tab、Shift+Tab 在弹窗内移动，Esc、关闭和返回都回到触发按钮。两宽无整页横向溢出。登录口对数据库不可用返回账号暂时无法验证的提示，支持稍后重试。已跑过相关定点测试，等待新隔离实例的页面验证后再判定整项。 [改后窄屏焦点实图](../output/role-ux/sol/guest-focus-static-390-02-tab.png) · [改后键盘记录](../output/role-ux/sol/guest-focus-static-390-results.json)

此后的浏览器续验使用 [新隔离站](http://127.0.0.1:18640/login)。该站使用独立数据库、缓存和本机模型端口，合成数据与验收账号单独存放。启用时的前端版本为 `index-BNvT5Hmd.js`。原站 18620 的链接继续用于辨别历史实图和记录。

新站第 1 项已核实，桌面和窄屏的登录、错误账号提示、匿名旧地址、帮助往返、弹窗键盘均通过。390 宽度首次改密，未改前尝试直达助手仍要求改密，二次输入不一致留在原页，保存后用新密码登录。两宽用真实账号登录后快进浏览器时钟，按到期提示续登能回原助手页面。**整项仍不通过。** 管理员在一个标签退出再登录为员工，另一标签在刷新前仍显示管理员菜单和旧草稿。 [首次改密与登录](../output/role-ux/sol/login-18640-20261213143313-G4GyJV/results.json) · [两宽续登和切换](../output/role-ux/sol/login-18640-20261213143338-OZtfHG/results.json) · [换人后旧标签仍显示草稿](../output/role-ux/sol/login-18640-20261213143338-OZtfHG/switch-390-07-other-after-switch.png)

18640 的 `index-BiH30-VW.js` 复验了退出再换人、另一登录页直接换人、换人后才到达的原管理员审计响应以及正常过期续登。两宽度均清空旧标签草稿和管理员菜单，新登录的员工刷新后仍在。窄屏首次改密回执显示为成功提示。旧文档和数据地址分别落在正确页签。手机宽度「更多」点击能收起，点菜单能关闭，Esc 未能关闭。第 1 项该分支仍不通过。 [续验记录](../output/role-ux/sol/login-18640-20261213144804-Yd0lIR/results.json) · [窄屏旧标签修后](../output/role-ux/sol/login-18640-20261213144804-Yd0lIR/switch-390-07-other-after-switch.png)

第 1 项最后复验，18640 的 `index-IgwnuFM5.js`。390 宽度登录后，打开「更多」或「我的」，按 Esc 都会关菜单并把焦点还给原按钮。结合本项前面的浏览器证据，链路、角色与会话、反馈内容、桌面与窄屏呈现通过。登录相关旧自动检查仍有 10 条失败，菜单按钮计数和登录用例的旧预期已另行留档。 [键盘复验结果](../output/role-ux/sol/login-18640-20261213145136-HMXXAs/results.json) · [关闭后焦点](../output/role-ux/sol/login-18640-20261213145136-HMXXAs/escape-390-mobile-menu-toggle-escape.png) · [自动检查日志](../output/role-ux/sol/guest-session-b-tests.log)

第 2 项原版复现，18640 的 `index-IgwnuFM5.js`。交付负责人在 390 宽度打开统计卡、文档和本人负责的提醒，管理员在桌面核对通知点到具体告警并切换按月、按周。点击「统计范围」后表头遮住「近 6 期」，鼠标无法选中。从工作台打开最新文档后关闭预览，仍停在资料中心，键盘焦点落到页面主体。两条路径待修复后复验。 [真实浏览器记录](../output/role-ux/sol/home-18640-20261213145428-FVBWaz/results.json) · [下拉项被遮住](../output/role-ux/sol/home-18640-20261213145428-FVBWaz/admin-1440-trend-failure.png) · [关闭后留在资料中心](../output/role-ux/sol/home-18640-20261213145428-FVBWaz/lead-390-05-doc-closed.png)

第 2 项改后用 `index-DnjgNg5G.js` 复验。1440 管理员和 390 交付负责人可选择统计范围，12 和 6 期按月、按周逐格对上。关闭、Esc、浏览器返回、预览断连后关闭，均落回工作台原卡并恢复焦点。资料中心直接打开的预览可以就地关闭。390 员工的趋势没有告警列，浏览器也未发出告警请求。此前同站从「继续上次对话」找到了原会话和 630 元的回答，无会话员工获得明确提示。用浏览器单次断连检验概况和趋势的失败反馈，点击重新加载后读取真实数据。 [改后记录](../output/role-ux/sol/home-18640-20261213145915-SvVla7/results.json) · [范围选项](../output/role-ux/sol/home-18640-20261213145915-SvVla7/admin-1440-14-week6-dropdown.png) · [返回原资料](../output/role-ux/sol/home-18640-20261213145915-SvVla7/lead-390-20-return-close-done.png) · [回看原会话](../output/role-ux/sol/home-18640-20261213145428-FVBWaz/lead-390-11-resume.png) · [断连恢复记录](../output/role-ux/sol/home-18640-20261213145704-UuuYZn/results.json)

第 2 项最后复验，同一版本的 390 交付负责人和 1440 员工查询 2026 年 12 月 8 日的住宿规则。上海每晚限额 630 元、杭州 480 元，页面和原文内容一致，制度为第 2 版，自 2026 年 11 月 1 日起适用。看完原文返回仍保留日期、问题与结果。结合此前可继续提问并保留原草稿的实测，本项链路、数据、内容、呈现通过。定点自动检查仍有一条全仓按钮数量核对失败。 [规则复验](../output/role-ux/sol/home-18640-20261213151422-VAcg73/results.json) · [窄屏实图](../output/role-ux/sol/home-18640-20261213151422-VAcg73/lead-390-21-rule.png) · [桌面原文](../output/role-ux/sol/home-18640-20261213151422-VAcg73/staff-1440-22-original.png) · [自动检查日志](../output/role-ux/sol/home-preview-a-tests2.log)

第 3 项原版浏览器验证，桌面输入职位和两条偏好，保存回读，撤销一次改动，退出后用同账号登录仍可读到已保存的值。窄屏单次断连时保留输入，也可在恢复连接后重新读取。保存断连提示成了账号信息未加载，需补明下一步。 [操作记录](../output/role-ux/sol/profile-18640-20261213151554-Y0USes/results.json) · [重登恢复保存值](../output/role-ux/sol/profile-18640-20261213151554-Y0USes/save-1440-07-reopened.png) · [保存断连提示](../output/role-ux/sol/profile-18640-20261213151554-Y0USes/fault-390-08-save-failure.png)

同一账号重登后实际发问，12 月 8 日上海住宿限额回答为 630 元，但没有按已保存的偏好先列「结论」再列「依据」。回答还在右栏列出三段无关的交付工时表，该缺陷归第 9 项。桌面、窄屏的帮助目录、内链和失效链接页可打开，点页面返回却在帮助标签打开另一份工作台，原问答草稿还留在原标签。正式验收需通过页面按钮回到原操作。 [真实回答](../output/role-ux/sol/profile-18640-20261213151622-7K6aRM/ask-1440-12-answer.png) · [帮助往返记录](../output/role-ux/sol/profile-18640-20261213151747-x2g29v/results.json) · [点返回后的画面](../output/role-ux/sol/profile-18640-20261213151747-x2g29v/help-390-21-top-actual.png)

第 3 项前端改后用 `index-BvDGpNPE.js` 复验。两种宽度下从业务打开帮助，经文章内链或失效页，点击页首或页尾返回均回到原页和原草稿。直接打开手册仍可返回产品。窄屏保存请求断连显示「暂时无法确认是否保存」并保留原输入。恢复连接后可重新读取并核对已保存的设置。 [复验记录](../output/role-ux/sol/profile-18640-20261213152154-XYOX8R/results.json) · [回到原草稿](../output/role-ux/sol/profile-18640-20261213152154-XYOX8R/links-390-21-top-source.png) · [保存断连反馈](../output/role-ux/sol/profile-18640-20261213152154-XYOX8R/fault-390-08-save-failure.png)

第 4 项已有的浏览器证据来自候选站 18624。员工在 320、390 宽度验证资料、表格和帮助，管理员在 390、1440 宽度验证关系和成果。记录含候选点选、零命中反馈及返回，合成输入法事件只说明组词期间建议可收起。Luna 已对照九组入口，标明各入口的缺项。 [员工操作](../output/role-ux/luna/suggestions-staff-20261213T074558-8b23/index.json) · [管理员操作](../output/role-ux/luna/suggestions-admin-20261213T074540-ae55/index.json) · [搜索证据目录](../output/role-ux/luna/search-04.json)

第 5 和第 6 项的测试文件已备齐。文档组含同名不同版、重复上传、损坏后修正、空文件和有第二页证据的 PDF。表格组含跨部门明细及两版本、未映射部门、有金额空值和真零、重复行、金额合并与拆分后的对照。文件及人工算数用于浏览器验收时核对。 [资料文件说明](../output/role-ux/luna/documents-05/files.json) · [表格验收与期望值](../output/role-ux/luna/tables-06/README.md)

### 2026-12-14 隔离站续验

第 3 项，交付分析员在新浏览器重登，读到职位和两条偏好。用原题询问上海住宿上限，真实回答先给结论 630 元，再给依据和生效日期。页面显示用时 90 秒，仍把三段工时表列为引用，第 9 项需要修复。 [回答实图](../output/role-ux/sol/profile-18640-20261214003024-5cdXW5/ask-1440-12-answer.png) · [操作记录](../output/role-ux/sol/profile-18640-20261214003024-5cdXW5/results.json)

第 7、8 项的同名换版、孤立资料与工时计算示例已备齐。第 10 项六个模板的进出操作可查，趋势分析另有发送、图表下载和返回原分析的证据。 [关系核对材料](../output/role-ux/luna/relations-07-08/README.md) · [六个模板操作](../output/role-ux/luna/templates-live-20261212T122627-2df79/index.json) · [趋势分析记录](../output/role-ux/luna/sales-period-20261213T084724-fba9/index.json)

第 3 项同题对照。窄屏重复提问保留原排版。另一员工无偏好，回答仍为 630 元，未套用前一员工的标题。把原账号改为简洁回答后，同一题没有复用旧答案，但这次只出现「我将尝试」和关键词，没有金额与依据，页面仍提供生成报告按钮。该分支不通过。 [重复提问](../output/role-ux/sol/profile-18640-20261214003230-F689nv/results.json) · [切换账号](../output/role-ux/sol/profile-18640-20261214003319-v89jOP/ask-other-390-12-reply.png) · [改偏好后回答未完成](../output/role-ux/sol/profile-18640-20261214003234-7FaooN/ask-changed-1440-12-answer.png)

第 3、9 项旧记录复验，重新打开失败当次的历史记录，页面已显示「本轮未完成」，不再提供生成报告按钮。保留原消息以便核查。 [重开失败问答](../output/role-ux/sol/profile-18640-20261214004148-apMH9J/history-1440-15-stopped.png)

第 4 项，窄屏员工查无权资料和数据，清空搜索，再试助手选文档及选表无结果后取消、费用类型无匹配与清空。管理员在桌面试账号、审计账号和对象、任务编号零命中及清空。首次操作规则重试和费用申请时等待超时，补验了二者的实际结果。 [首次操作](../output/role-ux/sol/search-18640-20261214004034-JlrXqh/results.json) · [补验记录](../output/role-ux/sol/search-18640-20261214004152-96mpOR/results.json) · [规则重试](../output/role-ux/sol/search-18640-20261214004152-96mpOR/staff-390-05-rule-recovered.png)

第 3 项最后复验，12 月 14 日。首次回答按结论、依据分段，重开历史后核对原文，上海 630 元、杭州 480 元，只引用差旅制度第 2 版。窄屏同题复问保留格式。改为简洁回答后，同题重新生成，给出 630 元并注明来源。恢复原设置后用另一个账号提问，确认没有继承原账号偏好。结合保存、重登和帮助往返记录，本项链路、数据、内容和呈现通过。 [首次与重开](../output/role-ux/sol/profile-18640-20261214005458-wcCqWU/results.json) · [窄屏复问](../output/role-ux/sol/profile-18640-20261214005635-M4mAfW/results.json) · [简洁回答实图](../output/role-ux/sol/profile-18640-20261214005639-XdsnlH/ask-changed-1440-12-reply.png) · [恢复和换账号](../output/role-ux/sol/profile-18640-20261214005725-qsFf8M/results.json)

第 5 项浏览器上传同名 Word，甲版、完全相同的副本、乙版再回甲版。四次下载与对应原件逐字节相同。重复上传仍提示已添加，页面缺少当前版本，整项未通过。 [操作记录](../output/role-ux/luna/files-doc-versions-20261214010056-oWcHRV/results.json) · [重复上传](../output/role-ux/luna/files-doc-versions-20261214010056-oWcHRV/doc-versions-2-receipt.png) · [换版后打开旧版](../output/role-ux/luna/files-doc-versions-20261214010056-oWcHRV/pinned-first-preview.png)

第 4 项，交付员工的表格候选在换人后清空，另一账号搜索不到原表。关系探索的旧查询含四条真实结果，换词后放行旧响应未覆盖当前结果。成果中心同轮旧响应为空，需改用有成果的账号再验。 [换人对照](../output/role-ux/sol/search-18640-20261214010150-bVmzMM/results.json) · [延时与重试](../output/role-ux/sol/search-18640-20261214010249-8ECVXL/results.json)

第 5 项确认重复文件实际多存一版。另有损坏 Word 入库后状态表述不准确，空白文件未能说清可用性。 [坏文件回执](../output/role-ux/luna/files-doc-broken-20261214010309-rRCxNM/doc-broken-1-receipt.png) · [空白文件记录](../output/role-ux/luna/files-doc-empty-20261214010313-6RvKZB/results.json) · [多件上传](../output/role-ux/luna/files-doc-batch-20261214010320-IDfh2w/results.json) · [丢失回执](../output/role-ux/luna/files-doc-lost-20261214010316-KzUh5r/results.json)

第 4 项补验，换用能查到「秋季销售与毛利简报」的账号，延迟返回有一项结果的真实请求。换词后原简报没有重新出现，清空后建议收起，模拟断连后重新输入又能查到同一简报。 [延迟测试](../output/role-ux/sol/search-18640-20261214010508-pee0g8/results.json) · [恢复后的候选](../output/role-ux/sol/search-18640-20261214010508-pee0g8/remote-390-artifacts-retried.png)

第 5 项，18640 版 BZ8OWL_K。连续上传甲、甲、乙，显示第 1 版、保留第 1 版、第 2 版。下载前两次文件及旧链接所得文件三者一致，第 2 版内容有变。损坏 Word 在窄屏提示已收到但无法读取，首次脚本在提示后超时，不能据此判定重试通过。 [重复时的页面](../output/role-ux/luna/files-doc-versions-20261214011811-5rkB2R/doc-versions-2-receipt.png) · [新版本](../output/role-ux/luna/files-doc-versions-20261214011811-5rkB2R/doc-versions-3-0-preview.png) · [旧链接](../output/role-ux/luna/files-doc-versions-20261214011811-5rkB2R/pinned-first-preview.png) · [损坏提示](../output/role-ux/luna/files-doc-broken-20261214011823-LzBlDt/doc-broken-1-receipt.png)

第 5 项，空白文件保留且提示不能问答，补传后可打开和下载。模拟服务器已收件、浏览器丢失回执，页面提示先查列表，随后可打开原件。 [空白](../output/role-ux/luna/files-doc-empty-20261214011848-ygPekL/doc-empty-1-receipt.png) · [补传](../output/role-ux/luna/files-doc-empty-20261214011848-ygPekL/doc-empty-2-recovered.png) · [回执丢失](../output/role-ux/luna/files-doc-lost-20261214011854-8pgc3A/doc-lost-1-receipt.png) · [打开原件](../output/role-ux/luna/files-doc-lost-20261214011854-8pgc3A/doc-lost-1-0-preview.png)

第 6 项，管理员上传、取消删除、按归属组授权及更新版本。两版中交付和销售各看到本组四行，工程账号看不到该表。预览保留空白、零及重复记录，合并的 300 只出现一次，拆分后为 180 和 120。员工预览未见版本，下载与计算仍需核对。 [取消删除](../output/role-ux/luna/files-data-mapping-20261214011906-LbPsnj/delete-cancelled.png) · [两版核对](../output/role-ux/luna/files-data-mapping-20261214011906-LbPsnj/results.json) · [交付](../output/role-ux/luna/files-data-mapping-20261214011906-LbPsnj/rows-v2-qa-chengchuan-delivery-staff-preview.png) · [销售](../output/role-ux/luna/files-data-mapping-20261214011906-LbPsnj/rows-v2-qa-chengchuan-sales-analyst-preview.png) · [金额对照](../output/role-ux/luna/files-data-preview-20261214011938-Pi7t4R/results.json) · [拆分后](../output/role-ux/luna/files-data-preview-20261214011938-Pi7t4R/corrected-preview.png)

第 4、5 项未通过。管理员撤回共享后，其他部门员工切回旧窗口，仍能看见原文和下拉建议。旧下载请求被拒绝，弹窗却未说明原因。按这三个画面复验，避免重复上传样本。 [撤回后原文](../output/role-ux/sol/share-20261214012044-79wZXg/withdrawn-preview.png) · [旧建议](../output/role-ux/sol/share-20261214012044-79wZXg/withdrawn-search.png) · [点击下载](../output/role-ux/sol/share-20261214012044-79wZXg/withdrawn-download-click.png)

第 5 项，修正脚本定位后，损坏文件仍保留，不能单独或批量选作问答依据。补传正常文档后恢复提问入口，已预览并下载。 [禁用](../output/role-ux/luna/files-doc-broken-20261214012446-NYzfSM/doc-broken-1-multi-disabled.png) · [补传后](../output/role-ux/luna/files-doc-broken-20261214012446-NYzfSM/doc-broken-2-recovered.png) · [原文](../output/role-ux/luna/files-doc-broken-20261214012446-NYzfSM/doc-broken-2-0-preview.png)

第 4 至 6 项，aocKR00u 版。脚本触发窗口聚焦，文档撤回后旧建议消失、正文关闭，经营表撤权后原预览和旧链接失效。此轮不证明浏览器自然切页触发。限行员工下载整表被拒，管理员换版后，旧窗口下载被拦截，重开后实下载的文件与第 2 版一致。 [文档](../output/role-ux/sol/share-20261214012435-9Eh08C/withdrawn-preview.png) · [建议](../output/role-ux/sol/share-20261214012435-9Eh08C/withdrawn-search.png) · [限行](../output/role-ux/sol/data-access-20261214012453-VANV1R/employee-blocked.png) · [旧表链接](../output/role-ux/sol/data-access-20261214012453-VANV1R/deep-after.png) · [旧预览拦截](../output/role-ux/sol/data-stale-20261214012506-cZgE4h/stale-block.png) · [换版下载](../output/role-ux/sol/data-stale-20261214012506-cZgE4h/updated.xlsx)

第 4 至 6 项，DhudsLtM 版。浏览器切换没有产生窗口聚焦事件，已选项、列表和预览仍有旧数据，保留不通过。后续先用空白标签确认切换事件，避免反复改动业务数据。 [文档](../output/role-ux/sol/share-20261214012901-XSHQBV/withdrawn-search.png) · [数据](../output/role-ux/sol/data-access-20261214012915-iHKj2n/employee-after.png)

第 7、8 项，上传复核指引后自动提取三条候选关系。员工从文档可到关系探索，找不到维护入口。用旧地址能看到候选，但同时露出英文状态与长编号。 [自动提取](../output/role-ux/luna/relations-prepare-20261214012849-XpgpHE/source-02-first-local.png) · [关系探索](../output/role-ux/luna/relations-entry-20261214012905-cIMB52/entry-doc-global.png) · [旧地址](../output/role-ux/luna/relations-entry-20261214012905-cIMB52/legacy-maintenance.png)

第 4 至 6 项，DAmGABg3 版。先在两个登录标签核实浏览器原生聚焦，再切换真实用户窗口。撤回后旧建议消失、批量已选归零、预览关闭，文档旧链接拒绝访问。经营表限行下载被拒，撤权后列表和原链接均不可用，已恢复演练授权。 [文档记录](../output/role-ux/sol/share-20261214013638-fzHOaU/results.json) · [搜索](../output/role-ux/sol/share-20261214013638-fzHOaU/withdrawn-search.png) · [原文](../output/role-ux/sol/share-20261214013638-fzHOaU/withdrawn-preview.png) · [旧表](../output/role-ux/sol/data-access-20261214013659-WWSmbR/deep-after.png) · [恢复](../output/role-ux/sol/data-access-20261214013659-WWSmbR/restored.png)

第 7、8 项，已从关系探索进入维护页面，复核指引的三条关系已逐项确认，能打开原文并返回。图上三条线的标签有重叠，仍需修复。 [入口](../output/role-ux/luna/relations-entry-20261214013544-KjYXZg/entry-panel.png) · [核对原文](../output/role-ux/luna/relations-verify-first-20261214013551-4R7HER/verify-first-line-2-original.png) · [三条记录](../output/role-ux/luna/relations-verify-first-20261214013551-4R7HER/results.json) · [图上重叠](../output/role-ux/luna/relations-explore-20261214013608-rwijwo/guide-root.png)

第 4、8 项，BVEPyyM_ 版，390 像素宽。输入 CC-304 显示三条建议，方向键选择并回车只保留一条，改词显示空结果，清空后恢复列表，可返回关系探索。 [输入](../output/role-ux/review-search-vkprCC/suggest.png) · [选择](../output/role-ux/review-search-vkprCC/selected.png) · [无结果](../output/role-ux/review-search-vkprCC/empty.png) · [清空](../output/role-ux/review-search-vkprCC/clear.png) · [返回](../output/role-ux/review-search-vkprCC/back.png)

第 7 项，已看到无关系的独立文档。桌面三个关系按钮可分别点击，查看原文后回到原对象。390 像素浏览器触控模拟双指缩放到 167%，单指移动后复位检查失败，尚未走完纵向返回。 [空态](../output/role-ux/luna/relations-control-20261214013706-90N8QC/orphan-root.png) · [桌面记录](../output/role-ux/sol/graph-touch-1440-lAduxY/results.json) · [原文返回](../output/role-ux/luna/relations-explore-20261214014029-iQullJ/reopen-return.png) · [双指缩放](../output/role-ux/sol/graph-touch-390-zBmIgc/pinch.png) · [拖动](../output/role-ux/sol/graph-touch-390-zBmIgc/swipe.png)

第 7 项，文档、经营表、规则、提醒、费用和报告均能从原页回到同一对象。计算指标缺少原页入口，单列待查。 [各项记录](../output/role-ux/luna/relations-objects-20261214014001-TgwgKF/results.json) · [费用返回](../output/role-ux/luna/relations-objects-20261214014001-TgwgKF/object-expense-return.png) · [指标](../output/role-ux/luna/relations-objects-20261214014001-TgwgKF/object-metric-root.png)

第 8 项，员工登记两条关系，另一账号驳回未批的 CR-09，并核实工时依据、发布个人计算规则。全局查询复核指引两版分别有三条、四条关系。但同名文件上传成功后立即打开仍见旧版，文档内关系也混版，两处未通过。 [驳回](../output/role-ux/luna/relations-publish-20261214014322-JeHfE1/publish-bad-rejected.png) · [发布](../output/role-ux/luna/relations-publish-20261214014322-JeHfE1/publish-good-published.png) · [版本对照](../output/role-ux/luna/relations-history-20261214014255-Xj7aup/results.json) · [旧正文](../output/role-ux/luna/relations-revision-20261214014224-OZ7oSP/source-03-revision-interrupted.png) · [混版](../output/role-ux/luna/relations-history-20261214014255-Xj7aup/historical-revised-local.png)

第 4 项，来源文档输入部分文件名可见联想，触屏选中后填入文件名，换词无结果再清空。 [联想](../output/role-ux/review-search-Zk3ypk/files.png) · [选择](../output/role-ux/review-search-Zk3ypk/source.png)

第 5 项，岚谷演练文档已用第一版发问，已核实际回答与引用行，下载与第一版原件一致。后续从这一会话检查换版后的旧引用。 [回答](../output/role-ux/luna/doc-history-ask-1440-1797212848452-FSKbnj/question-answer.png) · [原文](../output/role-ux/luna/doc-history-ask-1440-1797212848452-FSKbnj/question-opened.png) · [记录](../output/role-ux/luna/doc-history-ask-1440-1797212848452-FSKbnj/results.json)

第 7 项，603Tw7qw 版在 320 和 390 像素宽度以浏览器触控模拟完成双指缩放、单指拖动、复位、回到纵向查看及逐条点线，页面无横向溢出。 [320 像素](../output/role-ux/sol/graph-touch-320-9kFaMv/results.json) · [390 像素](../output/role-ux/sol/graph-touch-390-MRGidF/results.json)

第 5 项通过，603Tw7qw 版。岚谷文档换成第 2 版后，立即打开看到乙版更新数据，目录中下载文件与第 2 版原件一致。390 像素宽窗口重开原问答，引用打开第 1 版的表格，显示应交 36、合格 30，下载的 Word 与第 1 版原件 SHA-256 一致。关闭原文后仍可继续原会话。 [换版后即开](../output/role-ux/luna/doc-history-revise-1440-1797213440953-cXWHNm/immediate-after-revision.png) · [旧引用原文](../output/role-ux/luna/doc-history-historical-390-1797213446917-7IFbv3/historical-opened.png) · [回到原问答](../output/role-ux/luna/doc-history-historical-390-1797213446917-7IFbv3/historical-returned.png) · [下载核对](../output/role-ux/luna/doc-history-historical-390-1797213446917-7IFbv3/results.json)

第 6 项，经营数据选表后实际发送。对照原表，空金额显示缺数据，核实为零的行算 0。合并金额要求先拆分，拆为 180、120 和 50 后合计 350。交付和销售的 11 月金额分别为 195.75 和 226，交付 11 月 30 日单日为 95.50。原样保留重复行时合计 116，明确要求去重时失败。窄屏明细把 180 拆成两行。 [空金额](../output/role-ux/luna/data-compute-blank-1440-1797213721007-iOKbfx/blank-end.png) · [零金额](../output/role-ux/luna/data-compute-zero-390-1797213765814-WLgdEZ/zero-end.png) · [合并提示](../output/role-ux/luna/data-compute-merged-1440-1797213751666-EAX8Vt/merged-end.png) · [拆分明细](../output/role-ux/luna/data-compute-split-390-1797213764324-6U6Yxz/split-end.png) · [交付期间](../output/role-ux/luna/data-compute-period-390-1797213834195-xVMUgc/results.json) · [销售期间](../output/role-ux/luna/data-compute-sales-1440-1797213850010-4v84RK/results.json) · [单日](../output/role-ux/luna/data-compute-day-1440-1797213862410-wOLTZb/results.json) · [去重失败](../output/role-ux/luna/data-compute-unique-390-1797213815090-Qg9w2v/unique-end.png)

第 8 项，初次点击下载时隔离代理缺少主站同样的附件转发规则，页面返回认证失败。修正代理后，沿用已经批准的工时报告，没有重新提问或审批。实际预览与下载的 PDF 字节一致，报告列出 11 月 4 行、162 小时。关闭后回到成果，随后返回原问答，仍能核对同一计算。PDF 正文仍展示内部编号，待首页复验一份按新文案生成的报告。 [一页报告](../output/role-ux/luna/hours-download-390-1797213920969-mBnqmH/artifact-1-page-1.png) · [下载文件](../output/role-ux/luna/hours-download-390-1797213920969-mBnqmH/received-1.pdf) · [返回原会话](../output/role-ux/luna/hours-download-390-1797213920969-mBnqmH/calculation.png) · [下载核对](../output/role-ux/luna/hours-download-390-1797213920969-mBnqmH/results.json)

第 6 项，ZX3CbRwk 版重开原来的拆分和失败回答。明细可以在表内横向滚动，180 保持在同一行，整页宽度无溢出。旧失败提示现在要求检查表格与条件，没有无关的文档提示。去重计算仍须用后端修正后的版复验。 [金额](../output/role-ux/luna/data-review-split-390-1797213966774-dyRLbB/amount.png) · [失败提示](../output/role-ux/luna/data-review-failure-390-1797213978262-vneVR0/failure.png)

第 6 项通过。隔离 API 加载去重修复后，从经营数据选表发问。原表 3 行中去掉 1 条所有字段都相同的记录，保留 37.25、41.50 两条，合计 78.75 元。与已通过的保留重复行结果 116 元分开显示。390 像素宽度下可横滑核对明细。 [从经营数据进入](../output/role-ux/luna/data-compute-unique-390-1797214370627-9EoAhI/from-data.png) · [计算结果](../output/role-ux/luna/data-compute-unique-390-1797214370627-9EoAhI/unique-top.png) · [实测记录](../output/role-ux/luna/data-compute-unique-390-1797214370627-9EoAhI/results.json)

第 7 项通过。两版局部图均沿「替代」关系点入相邻版本，再返回最初打开的版本，下载原件的指纹分别与对应样本一致。指标打开第 1 版规则原文，关闭后回到同一指标。撤销共享后切回其他部门的旧图标签，浏览器发起权限复查并移除节点与原页入口，再开旧地址和重新搜索均不可见。首次脚本使用的浏览器启动方式未触发真实标签聚焦，改用完整 Chromium 后观察到该事件及真实的 404 响应。 [两版截图与记录](../output/role-ux/luna/relations-local-versions-20261214021409-5sn3Y7/results.json) · [指标原文](../output/role-ux/luna/relations-metric-return-20261214021438-O7kiJB/rule-source.png) · [回到指标](../output/role-ux/luna/relations-metric-return-20261214021438-O7kiJB/rule-return.png) · [撤权后旧页](../output/role-ux/luna/graph-withdrawal-withdrawal-390-1797214611176-bIsaI7/withdrawn-tab.png) · [撤权后搜索](../output/role-ux/luna/graph-withdrawal-withdrawal-390-1797214611176-bIsaI7/withdrawn-search.png)

第 8 项通过。工时依据已上传第 2 版，原规则打开的仍是核实过的第 1 版。交付负责人停用该规则后，员工从经营数据新选规则时不再见到它。重开同一报告，预览的文件与停用前实下载的 PDF 字节一致，仍能返回原会话核对 162 小时。点「按这次条件再分析」时页面说明口径尚未核对或已停用，没有启动新分析。 [原文新版](../output/role-ux/luna/relations-revise-rule-20261214021756-bAU6LU/source-06-hours-revision-doc.png) · [原规则的依据](../output/role-ux/luna/relations-metric-return-20261214021816-dw4f2V/rule-source.png) · [停用](../output/role-ux/luna/relations-retire-20261214021939-psCfmO/retire-good-disabled.png) · [旧报告](../output/role-ux/luna/hours-after-retire-390-1797214803919-pwEr7e/artifact-1-page-1.png) · [不可复用](../output/role-ux/luna/hours-after-retire-390-1797214803919-pwEr7e/reuse-retired.png) · [核对记录](../output/role-ux/luna/hours-after-retire-390-1797214803919-pwEr7e/results.json)

第 9 项，隔离站模拟连接失败后，原版清空输入且露出英文错误。手填重发得到上海 630 元，沿同一会话追问杭州得到 480 元。DtriRiLQ 版只重查失败步骤，断线后原问题留在输入框，提示先从历史确认是否有结果。首次切出待删除会话后仍留着删除确认，已修待复验。 [断线草稿](../output/role-ux/luna/analysis-offline-draft-390-1797215336498-mChcYP/draft-preserved.png) · [重发记录](../output/role-ux/luna/analysis-retry-390-1797214902036-2qOzxA/results.json) · [同一对话追问](../output/role-ux/luna/chat-history-follow-390-1797215338227-pB2SYW/follow-up.png) · [删除确认残留](../output/role-ux/luna/chat-history-follow-390-1797215338227-pB2SYW/interrupted.png)

第 9 项，删除确认可取消，关闭历史或切换会话也会收起。原问答回看仍为上海 630 元、杭州 480 元，换账号尝试打开原链接看不到内容。新的停止测试先取消确认再确认停止，服务器回执为已取消，界面显示「本轮已停止」。等待中另开标签首次只显示空白回答，修后能提示重试，但还需确认重试后的旧制度答案。 [删除前取消](../output/role-ux/luna/chat-history-check-390-1797215578936-Sxi5ob/delete-cancelled.png) · [会话切回](../output/role-ux/luna/chat-history-check-390-1797215578936-Sxi5ob/original-returned.png) · [其他账号](../output/role-ux/luna/chat-history-check-390-1797215578936-Sxi5ob/other-account.png) · [停止](../output/role-ux/luna/analysis-interrupt-390-1797216024111-PtBmJR/interrupt-stopping.png) · [重连提示](../output/role-ux/luna/chat-reconnect-reconnect-390-1797216223339-QYFWmv/secondary-tab-disconnected.png)

历史制度问答待修，归第 14 项与第 9 项的历史制度用例一起核对。带空格的 2026 年 10 月 8 日起初未进入正确的日期范围。日期解析定点测试通过，但换上修复后的隔离 API，10 月上海问答仍提示暂时无法读取制度，没有给出旧版应有的 570 元。重连接收验证改用已核实的现行杭州用例，旧制度缺项保留。 [修复前引用错版](../output/role-ux/luna/chat-reconnect-reconnect-390-1797216223339-QYFWmv/pending-question-end.png) · [加载日期修复后](../output/role-ux/luna/chat-reconnect-reconnect-390-1797216542227-G1P7Or/pending-question-end.png)

第 9 项通过。浏览器发问并进入等待后，另开标签时模拟第一次会话读取断线。页面显示重试入口，连接恢复后只重取会话，原问题只出现一次，仍得到现行杭州住宿 480 元及制度来源。 [断线提示](../output/role-ux/luna/chat-reconnect-reconnect-390-1797216684065-Nccp9V/secondary-tab-disconnected.png) · [重连回答](../output/role-ux/luna/chat-reconnect-reconnect-390-1797216684065-Nccp9V/secondary-tab-reconnected.png) · [实测记录](../output/role-ux/luna/chat-reconnect-reconnect-390-1797216684065-Nccp9V/results.json)

第 10 项已准备五份演练表，已从资料界面核对文件。经营概览首轮按产品计算销售额和占比时，页面没有得到结果。已加按原表计算的路径，定点测试核对 220 元、180 元、合计 400 元、数量 20、占比 55% 和 45%，并覆盖含负数时不得给出占比。等隔离站浏览器复验。 [五份样本](../output/role-ux/luna/analysis-prepare-1440-1797216790595-LUqifW/results.json) · [失败画面](../output/role-ux/luna/analysis-overview-390-1797216804530-Sbuft0/overview-top.png)

第 10 项，经营概览已复验通过。隔离站加载修复后，用原表和原问题从模板送出，浏览器显示晨风 220、占 55%，星河 180、占 45%，总额 400、数量 20，期间为 11 月 16 日到 22 日。该样表未标注金额和数量的单位，页面按原表展示。 [结果](../output/role-ux/luna/analysis-overview-390-1797217364788-FJzWVN/overview-top.png) · [实测记录](../output/role-ux/luna/analysis-overview-390-1797217364788-FJzWVN/results.json)

第 10 项补验。分组对比修复后显示 220 与 180，相差 40。趋势从三个完整周得到 400、300、1000，相邻两周最大变化 700。预算显示支出 2210、预算 2000、超支 210；无预算表仅报告实际支出 820。异常核查显示 D02 达到 10 件限额、D03 领用 36 件并超出 26 件，说明原表没有原因。无匹配日期已确认不会替换成整表统计。 [分组](../output/role-ux/luna/analysis-breakdown-390-1797218006005-BxHMmL/results.json) · [趋势](../output/role-ux/luna/analysis-trend-390-1797218020883-SCK2DK/results.json) · [预算](../output/role-ux/luna/analysis-budget-390-1797218034231-33q7AM/results.json) · [无预算](../output/role-ux/luna/analysis-missing-390-1797217928981-toFdOP/missing-top.png) · [领用核查](../output/role-ux/luna/analysis-anomaly-390-1797218047033-tP6HJh/results.json) · [无匹配](../output/role-ux/luna/analysis-absent-390-1797217962637-3n7Asx/results.json)

第 10 项补验。数据质量从模板读到 6 行 4 列，分别指出 E02 真零、E03 缺金额、E04 多出 1 条完全重复记录、E05 缺项目。选领用表尝试预算分析时提示缺少项目和支出列，无错误数值或待确认。单一类别首轮只返回布尔值，修复后待隔离站复验。 [数据质量](../output/role-ux/luna/analysis-quality-390-1797218060459-KKNE0b/quality-top.png) · [错表](../output/role-ux/luna/analysis-wrong-table-390-1797218074720-ygDqA5/wrong-table-top.png) · [单类首轮](../output/role-ux/luna/analysis-single-390-1797217977685-Cx6dLP/single-top.png)

第 10 项通过。单一类别场景重新从分组对比进入，11 月 30 日至 12 月 6 日只有晨风 1000，页面说明无法比较两组，没有虚构排名。趋势确认和下载沿用原浏览器实测。各模板的数字依照前面各记录及对应原表判定。 [单类结果](../output/role-ux/luna/analysis-single-390-1797218286743-T4FeDW/single-top.png) · [趋势确认](../output/role-ux/luna/sales-period-20261213T084724-fba9/06-approved.png) · [下载图](../output/role-ux/luna/sales-period-20261213T084724-fba9/downloaded-chart.png)

第 11 项，从已有首周分析打开「做下一周周报」，没有重新发送首周。选到跨月期间后再改回下周，旧问题的日期与设置冲突时按钮禁用，恢复本周问题后得销售额 300。确认原待办后下载两页 PDF，预览和下载文件一致，都是 11 月 23 日至 29 日、第 1 版数据。已发现草稿和 PDF 露出长版本号，修正后等换版流程复验。 [日期冲突](../output/role-ux/luna/analysis-week-report-390-1797218385391-hbUjC5/period-conflict.png) · [原计算](../output/role-ux/luna/analysis-week-report-390-1797218385391-hbUjC5/next-top.png) · [PDF 预览](../output/role-ux/luna/weekly-output-download-only-390-1797218527732-VwpMqf/artifact-1-page-1.png) · [实际下载](../output/role-ux/luna/weekly-output-download-only-390-1797218527732-VwpMqf/received-1.pdf)

第 11 项通过。跨月周 11 月 30 日至 12 月 6 日的三笔合计 1000。上传第 2 版后从原设置复算 11 月 23 日至 29 日，草稿显示原来使用第 1 版、当前第 2 版，结果为晨风 150、星河 170、总额 320。再次从成果打开旧周报，文件指纹与换版前一致，仍显示 300，返回后能看见原计算。新版 PDF 中的版本文案将随下一份报告预览复验，旧报告保持原样。 [跨月结果](../output/role-ux/luna/analysis-week-cross-390-1797218698666-ZejDig/next-top.png) · [换版条件](../output/role-ux/luna/analysis-week-revised-390-1797218727710-Mic9Ck/next-week.png) · [复算结果](../output/role-ux/luna/analysis-week-revised-390-1797218727710-Mic9Ck/next-top.png) · [旧 PDF 对照](../output/role-ux/luna/weekly-output-read-back-390-1797218774727-ZpIl5f/results.json) · [回原分析](../output/role-ux/luna/weekly-output-read-back-390-1797218774727-ZpIl5f/weekly-original.png)

第 12 项，真实导出待办从两个窗口看到同一会话与操作。拒绝后页面显示「已拒绝，未执行」，成果中心没有这份报告。此前打开的另一窗口再点拒绝收到 409，重新打开待办没有已处理的操作。 [确认前](../output/role-ux/luna/reports-reject-stale-390-1797218882792-uA1LnI/confirm.png) · [拒绝回执](../output/role-ux/luna/reports-reject-stale-390-1797218882792-uA1LnI/decision-receipt.png) · [旧窗口](../output/role-ux/luna/reports-reject-stale-390-1797218882792-uA1LnI/stale-state.png) · [记录](../output/role-ux/luna/reports-reject-stale-390-1797218882792-uA1LnI/results.json)

第 12 项，沿用原来的图表待办。在新标签中阻断一次列表读取，重试后恢复同一会话的同一审批。另一账号的待办不可见。原账号确认后只生成一张图，下载与浏览器预览内容一致。首次脚本拦截未匹配带查询参数的请求，修正后沿用原审批，没有重发问题。 [断线](../output/role-ux/luna/reports-resume-pending-390-1797219134396-oxyW2X/offline-pending.png) · [重连](../output/role-ux/luna/reports-resume-pending-390-1797219134396-oxyW2X/after-pending-reconnect.png) · [其他账号](../output/role-ux/luna/reports-resume-pending-390-1797219134396-oxyW2X/other-account-no-pending.png) · [完成](../output/role-ux/luna/reports-resume-pending-390-1797219134396-oxyW2X/recovered-approval.png) · [下载比对](../output/role-ux/luna/reports-resume-pending-390-1797219134396-oxyW2X/results.json)

第 12 项补验。隔离站临时使用 45 秒的新确认有效期，已到期的原链接显示「这条确认已过期」，不能批准且无报告。启用隔离报告队列后，从页面取消第一条等待任务，回执和界面一致。第二条进入队列后暂停。恢复执行时发现隔离用旧版 Redis 不支持队列读取命令，已增加兼容处理。使用项目执行器恢复同一任务，浏览器看到同一请求进入待确认，未重复提问。 [到期卡片](../output/role-ux/luna/reports-expired-390-1797219599891-0HFtBx/expired-old-link.png) · [排队取消](../output/role-ux/luna/report-queue-queue-390-1797219602455-ErAJRZ/queue-cancelled.png) · [恢复到同一任务](../output/role-ux/luna/report-queue-recovered-390-1797219742183-rcwQeJ/worker-recovered.png)

第 12 项通过。此前拒绝的旧链接仍显示结束状态，无批准按钮。恢复了后台运行的另一条任务后，通知中心出现新的未读确认，点击打开的是新任务自身的待办。 [旧链接](../output/role-ux/luna/report-queue-notifications-390-1797219782445-6sxShm/previous-link-final.png) · [新通知](../output/role-ux/luna/report-queue-notifications-390-1797219782445-6sxShm/new-notice-unread.png) · [指向同一任务](../output/role-ux/luna/report-queue-notifications-390-1797219782445-6sxShm/new-notice-same-task.png) · [记录](../output/role-ux/luna/report-queue-notifications-390-1797219782445-6sxShm/results.json)

第 13 项补验。当前版合并报告下载后核对 CC-301 为 161500 元、CC-306 为 199000 元，两题分开列示。编制依据仍有内部编号，已修，随下一份分题 PDF 验。管理员点取消删除后同一报告仍在。停用合成账号后，从停用前的旧窗口点下载，申请被拒并返回登录页，未收到文件；随后恢复账号。 [合并 PDF](../output/role-ux/luna/reports-combined-390-1797219948121-9D7Bev/received-1.pdf) · [取消删除](../output/role-ux/luna/artifact-access-cancel-delete-390-1797220218469-DGWmbo/delete-cancelled.png) · [旧窗口下载结果](../output/role-ux/luna/artifact-access-withdraw-390-1797220168795-cOiTET/old-download-login.png) · [恢复账号](../output/role-ux/luna/artifact-access-withdraw-390-1797220168795-cOiTET/account-restored.png)

第 13 项通过。逐页核对两个分题 PDF，CC-301 为 161500 元，CC-306 为 199000 元，下载件与预览一致，来源处显示文件名和第 1 版。同名简报在成果页分清第 1、2 版，第 2 版下载件写明 11 月 23 日至 29 日、合计 320。返回会话后展开「查看前面的分析与追问」，能核对原计算。无匹配商品的问答未产生确认或成果。 [分题记录](../output/role-ux/luna/reports-separate-390-1797220389250-0x5r36/results.json) · [第 1 版同名简报](../output/role-ux/luna/weekly-output-new-version-390-1797220491113-8p6Q5l/same-title-first.png) · [第 2 版同名简报](../output/role-ux/luna/weekly-output-new-version-390-1797220491113-8p6Q5l/same-title-second.png) · [原计算](../output/role-ux/luna/report-return-weekly-390-1797220716787-FyQYXB/weekly-original.png) · [无匹配数据](../output/role-ux/luna/reports-negative-390-1797220448528-9xm0T1/negative-end.png) · [无新增成果记录](../output/role-ux/luna/reports-negative-390-1797220448528-9xm0T1/results.json)

第 14 项补验。员工填写总额时按钮禁用，页面提示按每人每晚核对。勾选发票后提交，上海现行标准 630 元、超出 20 元，发票从缺项去掉。管理员可选项目交付部代查并回看结果。员工将日期换为 10 月 8 日，新站显示暂无可用标准。隔离库的第 1 版原文存在，其中上海 570 元，日期解析也覆盖 10 月 8 日。待查制度读取权限及匹配，再复验旧回执撤权。 [按每人每晚核对](../output/role-ux/luna/expense-receipt-390-1797220519757-arMcJE/per-person-missing.png) · [发票已填的结果](../output/role-ux/luna/expense-receipt-390-1797220519757-arMcJE/decision.png) · [代查结果](../output/role-ux/luna/expense-delegated-390-1797220525526-hFlkch/decision.png) · [历史日期失败结果](../output/role-ux/luna/expense-historical-390-1797220603139-x6rtW2/decision.png)

第 14 项通过。制度第 1 版的共享范围为所属部门，第 2 版面向全员。管理员从费用申请进入自查，核对 10 月 8 日上海标准为 570 元，650 元超出 80 元，从结果打开第 1 版原文。项目交付员工无法引用无权限的第 1 版。撤回第 2 版的演练共享后，员工重开同一张旧回执，仍可核对本人金额，制度链接、限额和提交时限随权限隐去。恢复共享后，同一回执再次显示 630 元及其出处。 [旧版计算结果](../output/role-ux/luna/expense-historical-authorized-390-1797227880889-gjQh1e/decision.png) · [第 1 版原文](../output/role-ux/luna/expense-historical-authorized-390-1797227880889-gjQh1e/historical-source.png) · [撤回共享后](../output/role-ux/luna/expense-withdrawn-receipt-390-1797227893170-Xawvut/old-receipt-after-withdrawal.png) · [共享恢复后](../output/role-ux/luna/expense-withdrawn-receipt-390-1797227893170-Xawvut/same-receipt-restored.png)

第 15 项通过。项目交付部员工临时兼任市场销售部，填写时可看见主部门，实际单据交给项目交付部一审。阻断提交回执和一次查询后，重开页面找回同一张已提交单，未重提。部门一审以补充返程明细驳回，申请人从原单回填金额、日期及用途，修改后提交新单。撤回新单后，原驳回单与撤回单在已结束列表各自可见。 [提交前显示部门](../output/role-ux/luna/expense-application-cycle-390-1797228272407-NyMH7S/primary-department-before-submit.png) · [回执丢失](../output/role-ux/luna/expense-application-cycle-390-1797228272407-NyMH7S/receipt-unavailable.png) · [重开找回原单](../output/role-ux/luna/expense-application-cycle-390-1797228272407-NyMH7S/one-existing-submission-restored.png) · [改填重提](../output/role-ux/luna/expense-application-resume-rejected-390-1797228333214-zm6E3b/revised-draft.png) · [两张旧单](../output/role-ux/luna/expense-application-resume-rejected-390-1797228333214-zm6E3b/both-requests-in-history.png) · [兼任恢复](../output/role-ux/luna/expense-application-cycle-390-1797228272407-NyMH7S/membership-restored.png)

第 16 项通过。申请人、管理员、其他部门经理和未轮到的财务实开同一单据链接，页面不给审批按钮。部门一审与财务分别从实际未读通知进入金额 91.38 元的同一单。阻断两次已处理的回执，重新读取后仍可核对原处理意见。财务旧窗口重复操作收到 409，撤回后的旧链接也不可审批。申请人看到两级意见与已批准状态，审计按同一单号查到一次提交和两次审批。 [财务提前打开](../output/role-ux/luna/expense-review-cycle-390-1797228483161-Evg8Fh/finance-before-department.png) · [财务丢失回执](../output/role-ux/luna/expense-review-resume-finance-390-1797228699502-MnXhgI/review-receipt-unavailable.png) · [旧窗口被拒](../output/role-ux/luna/expense-review-resume-finance-390-1797228699502-MnXhgI/old-action-rejected.png) · [申请人回看](../output/role-ux/luna/expense-review-resume-finance-390-1797228699502-MnXhgI/applicant-both-opinions.png) · [审计对照](../output/role-ux/luna/expense-review-audit-390-1797228746915-WOsRZY/same-request-audit.png)

第 17 项通过。变更部门一审人或财务复核人时可取消，取消后回到已保存的人选。在项目交付部授权中搜索市场销售人员没有候选，不能提交。临时收回财务资格，将一张 1360 元的演练单暂停在财务复核；没有其他具备资格的人时禁止改派。财务旧窗口提交被拒，恢复原资格后，同一单据重新进入该财务待办。 [取消部门人选](../output/role-ux/luna/expense-settings-finance-withdrawal-390-1797228892681-huyWwJ/department-choice-cancelled.png) · [取消财务人选](../output/role-ux/luna/expense-settings-finance-withdrawal-390-1797228892681-huyWwJ/finance-choice-cancelled.png) · [跨部门候选](../output/role-ux/luna/expense-settings-resume-qualification-390-1797228935329-iFeYUz/out-of-department-candidate.png) · [暂停及候选为空](../output/role-ux/luna/expense-settings-resume-qualification-390-1797228935329-iFeYUz/same-request-paused.png) · [旧窗口被拒](../output/role-ux/luna/expense-settings-resume-qualification-390-1797228935329-iFeYUz/revoked-finance-action-denied.png) · [恢复财务待办](../output/role-ux/luna/expense-settings-resume-qualification-390-1797228935329-iFeYUz/same-review-restored.png)

第 18 项通过。管理员和交付经理从第一页到第二页再返回，同页顺序一致。阻断一次标已读，看到失败反馈且原通知仍未读；恢复后只标记当条。经理的 21 条通知清除一条后剩 20 条，其余批量标已读后未读筛选为空。取消批量清除保留剩余通知，再确认清除显示处理 20 条，刷新后仍为空。管理员收件箱的条数、未读数与当前页明细均保持原值。 [分页截图](../output/role-ux/luna/notification-lifecycle-manager-390-1797229044356-LI6EVo/second-page.png) · [断线反馈](../output/role-ux/luna/notification-lifecycle-manager-390-1797229044356-LI6EVo/offline-mark-read.png) · [取消批量清除](../output/role-ux/luna/notification-lifecycle-manager-390-1797229044356-LI6EVo/bulk-clear-cancelled.png) · [清除回执](../output/role-ux/luna/notification-lifecycle-manager-390-1797229044356-LI6EVo/all-dismissed-with-receipt.png) · [操作记录](../output/role-ux/luna/notification-lifecycle-manager-390-1797229044356-LI6EVo/results.json)

第 19 项通过。取消草稿未新增规则。跟随最新版的规则按 30 的阈值巡检，第 1 版的 36 触发，第 2 版的 9 自动恢复，第 3 版的 42 重新触发。固定规则仍使用第 1 版的 36。人工关闭单独显示原因。由第 3 版和固定第 1 版提醒分别发起分析，答出 42 和 36，各纳入 1 条，用页面按钮回到对应提醒。 [首次触发](../output/role-ux/luna/alerts-life-cycle-390-1797229271386-BrZ7qb/first-trigger-36.png) · [自动恢复](../output/role-ux/luna/alerts-life-cycle-390-1797229271386-BrZ7qb/recovery-9.png) · [人工关闭](../output/role-ux/luna/alerts-life-cycle-390-1797229271386-BrZ7qb/human-closed-with-reason.png) · [最新提醒分析](../output/role-ux/luna/alerts-life-linked-analysis-1440-1797229463726-ECMrfk/current-alert-analysis-answer.png) · [固定版分析](../output/role-ux/luna/alerts-life-linked-analysis-1440-1797229463726-ECMrfk/historical-alert-analysis-answer.png) · [返回提醒](../output/role-ux/luna/alerts-life-linked-analysis-1440-1797229463726-ECMrfk/historical-alert-analysis-back-to-alert.png)

第 4 项补验并通过。管理员用部分部门名筛出市场销售部，以键盘填入，再取消。岗位从零匹配换词到实际候选，选中后关闭。员工从分析模板进入并编辑示例，过程中没有发送问题。选人无匹配、跨部门限制与取消结果见第 17、19 项。 [部门无匹配](../output/role-ux/luna/search-remaining-continue-390-1797229785024-WuKJYk/department-no-match.png) · [键盘选中部门](../output/role-ux/luna/search-remaining-continue-390-1797229785024-WuKJYk/department-selected-with-keyboard.png) · [岗位无匹配](../output/role-ux/luna/search-remaining-job-example-390-1797229908936-ktwJzv/job-no-match.png) · [岗位选中](../output/role-ux/luna/search-remaining-job-example-390-1797229908936-ktwJzv/job-selected.png) · [编辑示例](../output/role-ux/luna/search-remaining-job-example-390-1797229908936-ktwJzv/example-is-editable.png)

第 20 项通过。新建独立演练部门和岗位，开通同一演练账号两次时第二次被拒。部门改名后，账号主页读取到新部门名和实际岗位。改为部门负责人后旧会话失效，以新密码登录可打开提醒管理。随后停用使浏览器退出，恢复后可重新登录。试停用最后一名管理员收到 409，名册仍显示启用，后续以该管理员重新登录复验审计。 [创建账号](../output/role-ux/luna/accounts-management-cycle-390-1797229887604-QiCHdU/account-created.png) · [重名拒绝](../output/role-ux/luna/accounts-management-cycle-390-1797229887604-QiCHdU/duplicate-account-refused.png) · [部门与岗位回读](../output/role-ux/luna/accounts-management-cycle-390-1797229887604-QiCHdU/renamed-department-and-job-on-profile.png) · [新角色登录](../output/role-ux/luna/accounts-management-cycle-390-1797229887604-QiCHdU/new-password-and-manager-menu.png) · [管理员保护](../output/role-ux/luna/last-admin-protected-390-1797230029192-AaUTHF/last-administrator-protected.png)

第 24 项通过。浏览器发出一次不带登录凭据的部门列表请求，审计页面显示「未登录 · 查看部门列表」。用原申请号查到财务批准和撤权后审批被拒，用管理员账号查到停用最后一名管理员失败。按北京时间缩小查询范围后，范围之外的动作不再显示。翻到第二页后可回到第一页，清空条件复位，阻断一次读取后可重试。 [未登录部门访问](../output/role-ux/luna/audit-flow-cycle-390-1797230190347-wsMFlj/department-access-without-session.png) · [同单审批成功](../output/role-ux/luna/audit-flow-cycle-390-1797230190347-wsMFlj/successful-operation-on-original-request.png) · [撤权拒绝](../output/role-ux/luna/audit-flow-cycle-390-1797230190347-wsMFlj/denied-operation-on-original-request.png) · [翻页](../output/role-ux/luna/audit-flow-cycle-390-1797230190347-wsMFlj/second-page-of-audit.png) · [时间筛选](../output/role-ux/luna/audit-flow-time-and-retry-390-1797230217728-9ABu4b/time-range-excludes-recent-operation.png) · [重试恢复](../output/role-ux/luna/audit-flow-time-and-retry-390-1797230217728-9ABu4b/audit-recovered.png)

第 22 项通过。分别切换知识问答、数据分析、生成报告，页面说明哪些时间还未开始记录、哪些已有记录但数量不足。数据分析页目标为 45 秒。从「查看每次任务的用时」找到一条真实已完成的 53.178 秒分析，页面完成状态与任务编号一致。返回后速度分类仍可操作。 [知识问答](../output/role-ux/luna/admin-speed-390-1797229297852-5vSf3f/speed-0.png) · [数据分析](../output/role-ux/luna/admin-speed-390-1797229297852-5vSf3f/speed-1.png) · [报告任务](../output/role-ux/luna/admin-speed-390-1797229297852-5vSf3f/speed-2.png) · [实际用时](../output/role-ux/luna/trace-roster-speed-and-roster-390-1797229523934-kDX0yt/real-slow-task.png)

第 23 项通过。管理员从页面发起 30 道内置合成题，由项目执行器和隔离站本机模型实际作答。30 题都有回答，24 题达到评分要求。打开其中一道未通过的题，页面同时显示参考答案、实际回答和评分提示。资料搜索范围从 100 试改为 101，再通过恢复操作回到 100，页面保留两次变更记录。 [发起评测](../output/role-ux/luna/evaluation-cycle-configure-and-queue-1440-1797229730443-Ej05p4/evaluation-queued.png) · [恢复搜索设置](../output/role-ux/luna/evaluation-cycle-configure-and-queue-1440-1797229730443-Ej05p4/retrieval-setting-restored.png) · [逐题结果](../output/role-ux/luna/evaluation-cycle-result-1440-1797230421512-AvFlyY/question-with-expected-and-actual-answer.png)

第 21 项通过。先在隔离站临时缩短时限，实际触发一次超时。任务列表重开原编号，显示失败和耗时过长的原因。恢复正常时限后，在一个分析仍运行时发起第二个任务，页面显示排队。取消第二个任务后，「已取消」筛选查到同一会话的记录。另用已完成的 53.178 秒分析核对任务与原回答往返，阻断一次任务列表请求后点重试仍能找回原记录。 [超时原因](../output/role-ux/luna/task-outcomes-read-timeout-390-1797230814971-dVVh2L/timeout-in-task-records.png) · [排队页面](../output/role-ux/luna/task-outcomes-stop-390-1797231013239-rg9RiO/waiting-in-real-execution-queue.png) · [取消后查记录](../output/role-ux/luna/task-outcomes-stop-390-1797231013239-rg9RiO/stop-in-task-records.png) · [连接失败](../output/role-ux/luna/task-outcomes-reconnect-390-1797230820338-XlmDXO/task-list-connection-failed.png) · [回原回答](../output/role-ux/luna/task-outcomes-reconnect-390-1797230820338-XlmDXO/from-completed-task-to-original-answer.png)

### 隔离站实测发现，修复后按原路径重查

本轮原版为 18620 的 index-DTX5YJXM.js。以下只记已看到的问题，不把打开页面当作办完业务。

| 实际路径 | 看到的问题 | 复验要求 |
| --- | --- | --- |
| 管理员及员工 → 工作台 → 查计算规则 → 住宿费标准 | 只显示规则名、内置来源及未核对，没有可用的报销标准 | 按本页首条逐步核实，保留前后对照 |
| 员工 → 费用申请 → 制度自查，2026-12-08 住宿 650 元 | 不填城市直接按 480 计算。填上海住宿费或杭州住宿费均显示没有标准 | 先确认城市和计费单位，按同一份文件和有效期识别一人一晚，金额由后端查。未指明城市且有多档、陌生城市、未说明是否单晚时，提示补充条件，不出错误的差额。历史记录保留当时结果并能重新自查，原申请不变 |
| 员工手机宽度 → 资料中心 → 知识文档，审计员 → 经营数据 → 选文件 | 部门显示为 dept- 开头的长编号 | 有权知道名称时显示名称，缺名称时说明按部门限制。不能猜测归属，也不能为了显示名称给员工开放管理目录 |
| 员工手机宽度 → 消息 → 全部来源 | 员工无权处理异常是正常分工，却提示暂时无法读取、请联系管理员 | 按角色显示通知来源。无异常权限时不提示此项故障，真实的通知读取失败、经理异常读取失败仍要可见 |
| 审计员 → 资料中心 → 经营数据 | 看得到 1 份表，又看到红框提示另有 9 份表不可见 | 搜索和建议只算本人可见数据，说明筛选的范围。列表额外统计的处理要核对原有部门隔离要求，不能混进搜索结果 |
| 管理员 → 操作审计 → 最近记录 | 费用审批、岗位、部门显示为 expense_workflow、job_roles、departments，审批还被归到查看资料或成果 | 从已记录的动作与对象推断准确的中文名称，区分获准访问和已办成，缺证不猜同意或驳回。筛选仍用原始值 |
| 管理员 → 工作台 → 最近告警 | 看到故障分钟=160 (gt 150)，阅读需要猜测符号 | 把比较方式和单位写清楚，保留原始名称，核对告警详情的实际数值 |
| 管理员 → 成果中心 → 打开第一张图 | 按钮变成收起，图在整个列表后面，屏幕内看不到 | 点击后直接看到对应的图和标题，能关闭回到原行，保留日期和名称筛选，报告预览仍能翻页和下载 |
| 管理员 → 经营数据 → 已选成本表 → 搜交付工时 | 搜索结果只剩交付工时，下面仍能删除旧成本表 | 被筛掉的旧表不显示详情、更新、下载或删除操作，选中建议打开相应表。关闭预览保留搜索词，收起建议 |
| 员工 → 工作台 → 查上海住宿 → 去提问 → 历史对话 | 首次回答正确，重复出现内部编号和评分。标题被文件前缀占满，无法靠原问题找到记录 | 先看到回答和制度依据，查原文。跨窗口重新登录从历史标题找到原问题，核对第 2 版和 630 元。保留完整问题与选中的资料 |
| 销售分析人员 → 趋势分析 → 十一月项目销售汇总 → 按商品编码汇总并绘图 | 原题「请只统计2026年11月的净销售额（元）合计，按商品编码分别汇总净销售额，并绘制柱状图。」被误判为分类条件，计算失败还出现出图确认。历史显示回答就绪 | 同一原题按 6 行明细核 942,700 元和每个商品，确认出图后按 11 月能找到，12 月排除，预览后保留筛选。另试确实不存在的分类，失败不再索要出图确认，历史不能显示可出报告 |
| 管理员 → 重启隔离站 → 任务排查 → 查询实际销售失败任务 | 1440 和 390 的最近任务为空、输入一部分编号没有建议，输入完整编号可以打开。详情只写处理步骤失败，无法看到具体原因 | 恢复有权读取的近期任务记录，重启前后都能找到。失败原因只显示授权范围内、经过整理的业务信息。此项截图在 output/role-ux/luna/roles-choices-20261213T082327-fbfc |
| 经理 → 异常提醒 → 选中一条提醒再指派 | 仍需手输完整登录名，无候选可选 | 候选只显示当前提醒允许指派且在职的人，选中只填值。确认转派后对照原提醒、接手者和通知 |
| CC-304 演练提醒 → 转派给主管 → 转回值班人 | 原版两次转派和回执成功，双方收件箱仍沿用旧的已读提醒 | 已在 18620 按原过程复验。两次新负责人均看到「有一条异常提醒派给你」且为未读，通知链接打开同一提醒，最终恢复原负责人。用定点测试验证旧通知不能改变新指派的未读状态。修前 output/role-ux/luna/alert-cycle-20261213T085327-47ac，修后 output/role-ux/luna/alert-cycle-20261213T090531-19fb |
| 管理员 → 账号与角色 → 设置兼任部门 | 部门较多时仍须逐项寻找，没有名称筛选 | 输入部门名称后缩小选择范围，保留已勾项，清空恢复完整列表。取消或仅点候选不保存。调岗、停用和恢复的实测见下方。 |

### 已复查的操作（只计所述步骤）

- 2026-12-13，18620 实际新建演练员工。由项目交付部调至市场销售部后，原窗口要求重登，重新登录显示销售部的可见资料与表格。停用后原手机宽度窗口退出，尝试登录被拒，恢复后仍须重新登录。调回后可见范围恢复，演练账号最终停用。链路、数据、呈现通过。截图与结果在 output/role-ux/luna/staff-cycle-20261213T091023-a6bc1b58。
- 2026-12-13，18620 提交三张演练费用申请，分别走两级批准、财务驳回、员工撤回。重复一审只有一次生效，未指派的经理、管理员、未来财务和申请人无法代批。申请人看得到终态和审批意见，审计记录和单号一致。此时审批人的待办已存在，消息铃没有对应消息，通知链路不通过。截图和结果在 output/role-ux/chengchuan-live-run/expense-closeout-dec13-a.json 及同目录 expense-dec13-a-*.png。
- 2026-12-13，18624 的 BEkzE-0D 复验费用通知。一审人收到未读消息，点击进入原单。财务提前访问无详情，不能改变一审消息的已读状态。一审通过后旧消息消失，旧链接显示原单已不在待审列表。财务收到新的未读消息，390 像素宽度点开同一单据可见一审意见。复核结束后财务通知消失，申请人到费用申请查看结果。该通知链路、数据、内容、呈现通过。证据在 output/role-ux/chengchuan-live-run/expense-closeout-dec13-notify-b.json 及同目录 expense-dec13-notify-b-*.png。
- 2026-12-13，管理员撤销专用一审资格，86.50 元演练单暂停，旧页提交被拒。管理员从受阻单据改派，接手人和财务依次收到通知，申请人回看到最终批准。原财务配置保留，三演练账号停用、临时审批授权撤销。记录在 output/role-ux/luna/approval-cycle-20261213T131512-26552f。该次还发现通知与单据的时间差 8 小时，手机批准后回执在屏外。修后 18624 的 BwUSZN8l 新单通知与一审意见均显示当地 21:19，390 宽度批准后回执可见且获得焦点。另由待办点通知开原单，再按浏览器后退，原列表恢复且详情关闭。修后证据在 output/role-ux/chengchuan-live-run/expense-closeout-dec13-notify-polish.json 及同目录 expense-dec13-notify-polish-*.png。
- 2026-12-13，390 像素宽度从智能助手确认 11 月销售报告并下载。实际两页 PDF 标明统计期间为 2026 年 11 月，6 个商品合计 942,700 元，第 2 页为与明细一致的柱状图，预览与下载文件一致。该单份含图报告的链路、数据、内容、呈现通过。证据在 output/role-ux/sol/dashboard-pdf1-sales-390-*。
- 2026-12-13，18624 的 BwUSZN8l 通过多题独立与合并导出。用 11 月原销售表各查一题，CC-301 为 161,500 元，CC-306 为 199,000 元，各筛出 11 月 30 日的一行。独立导出两份各一页，合并导出一份一页，两题依序且各保留本题明细与来源。桌面和手机宽度重新登录打开原会话，独立报告预览与下载一致。证据在 output/role-ux/sol/dashboard-separate2-sales-*、dashboard-combined2-sales-1440-*，原件对照图在 output/role-ux/luna/pdf-comparison。该候选前端已同步到隔离预览 18620 并核对页面、资源和健康探针为 200。
- 2026-12-13，资料与表格混合报告首次确认后丢失采用的制度版本，成果中心显示失败且无下载。修复在确认前记录实际采用的制度版本，导出仍以当前权限重新读取并核对版本。原题重新发送、确认后只生成一份两页 PDF。分别对照台账的 320 + 123 和 540 + 115，得到 443、655。两期均列出第 1 版制度的 7 个工作日条款，并说明已支付不足以证明按时提交。合成台账原列无单位，PDF 保留「单位未标注」。390 宽度在 18620 的 G5lKgu8k 重新登录，从成果返回同一分析会话并下载，和桌面下载逐字节相同。此样例链路、数据、内容、呈现通过。失败证据在 output/role-ux/sol/dashboard-mixed1-sales-1440-*，复验在同目录 dashboard-mixed2-sales-*。
- 2026-12-13，18620 在 390 宽度从上述成果点「查看计算依据」。修前展开制度关联点「查看依据原文」回到报告。修后从制度关联打开第 1 版原文，对照 7 个工作日条款，再从台账关联打开登记的原版本，看到 8 行。从两个依据页都能返回关系页，再回到原成果列表。截图和记录在 output/role-ux/sol/dashboard-mixed2-sales-390-source-check-*。
- 2026-12-13，隔离站新浏览器用原员工账号登录，打开历史对话，从「12 月 8 日上海住宿能报多少」找回原题，看到每人每晚 630 元，打开第 2 版制度出处。实际发送那次约 67 秒出完整结果，耗时保留为待查项。页面实图在 output/role-ux/sol/dashboard-live1213-*。
- 2026-12-13，隔离候选页 index-C2nS7Okn.js，销售分析人员用原题和原表核对 11 月。计算 6 行合计 942,700 元，6 个商品的汇总逐项对上。确认后生成 1 张柱状图，图中金额与分组一致。成果中心按 11 月命中，按 12 月排除，打开图表再返回保留筛选，清除后恢复列表。这条的链路、数据、内容、呈现通过。截图在 output/role-ux/luna/sales-period-20261213T081421-a902。成果名称和追溯信息的可读性另验。
- 18620 同版补验原成果，浏览器下载的 PNG 与预览文件一致，显示 6 个商品和对应金额。点「返回分析会话」能找回销售原题、942,700 元、11 月及图。PNG 独立打开缺少业务月份，需补到图内。另用 CC-999 做失败样例，明确显示字段中无该编码，不生成图、报告或待办，11 月成果仍只有 1 张。下载、返回和失败实图在 output/role-ux/luna/sales-period-20261213T081720-22fe 与 sales-period-20261213T081602-2e3f。失败画面另有误导性的「内容有不合规之处」及无文档提示，需去掉。
- 同版管理员和员工抽验文档、经营数据、关系探索、成果、帮助；管理员另验账号名册、任务排查、操作审计的候选与选择。选文档和数据打开对应原文或表，返回保留原词。用 CC-304 查关系后回到原结果。帮助按「审批」选中文章再回目录，原词仍在。经营数据未选到新表前，筛掉的旧表操作隐藏。审计搜索只对当前已读记录给建议，仍可填完整对象后查。实图在 output/role-ux/luna/changes.html。中文输入法只做了浏览器事件模拟，实机、切角色后的旧建议和中途撤权未验。
- 18624 候选页 Jcyz9JX8，员工在 320、390、1440 宽度从申请进入自查。选常用费用类型后下拉收起，允许填写其他费用，切换费用类型时更新需要填写的项目，金额修改后重新确认每人每晚，返回后申请草稿四项保持原值。实图 output/role-ux/luna/roles-choices-20261213T083054-996c。18620 更新为 Cp76TB0U 后，390 宽度抽验员工选费用、自查返回，以及管理员部门一审、财务和授权选人。仅填写表单，没有保存、授权或提交。复验实图 output/role-ux/sol/search-live2-*。
- 18620 同版用「项目销售」及 11 月期间查已有成果。列表显示表名、业务期间及当地生成时间 16:15，320 与 390 的长标题可换行，图表原始标识移入「来源与版本」。用同版重开 CC-999 的历史，正文只提示不存在的商品编码，仍无图、报告或出图确认。独立 PNG 的月份另补。
- 18620 同版只读复查账户和费用历史。试选主部门再取消、打开停用确认再取消，原配置保持。员工查看已结束列表，主管查看已处理列表，打开第一张单据再返回，分别保留原筛选。未执行调岗、停用或撤权。资料 output/role-ux/luna/roles-choices-20261213T083531-c121。
- 18620 的 BZl9Nxdo，持久任务列表重启后仍有记录，最近任务最多 60 条，按开始时间倒序。管理员用编号片段与「数据分析」找到销售旧失败，确认发起账号、16:16、用时约 8.95 秒及分析数据失败。旧记录仅存错误分类，未推断具体字段；不能访问的员工原对话没有入口。员工、审计角色无菜单，打开旧地址显示无权，接口返回 403。复验图 output/role-ux/sol/search-trace2-*。仅本地日志安装的回退和大规模历史库性能另验。
- 18624 候选 DdBdK3__ 的 320、390 宽度，选任务后自动滚到详情顶部，失败原因完整可见。经理搜索告警指派的人选后点选，候选收起。收起再展开保留同一条草稿，切换提醒不串值，仍可直接填账号。只读试选没有发指派请求。兼任搜索在 320、390、1440 测过两个部门依次勾选、零命中、恢复列表、取消重开，原归属保持。2026-12-13 已切同版至 18620，旧前端保留以便还原。实图 output/role-ux/sol/search-t4-*、search-alerts4-*、output/role-ux/luna/roles-choices-20261213T084530-2036。
- 18620 同版用原销售题重新生成一次，11 月合计 942,700 元，6 个商品逐一对上。浏览器下载的新 PNG 和预览逐字节一致，图片本身显示「统计期间 2026-11」，返回同一会话有原分析和图。旧 PNG 保持原样，可在列表按生成时间区分。原图 output/role-ux/luna/sales-period-20261213T084724-fba9/downloaded-chart.png。其他图种、跨月和混合来源的独立导出留待复测。
- 18620 的 DdBdK3__ 三宽复跑任务排查、兼任部门和告警。320 宽度失败说明首屏完整可见；兼任勾选、清空搜索、取消重开均符合预期；告警选中、手输、切换、收起再开及已结束详情返回可操作。只读复验无业务写入。实图 output/role-ux/luna/roles-choices-20261213T084815-b284。
- 2026-12-13 恢复本机隔离站，复用原库和账号。18620 的 index-BXgzoFvT.js，从费用申请进入自查。管理员 1440 查 10 月 8 日上海住宿 650，引用第 1 版 570，超 80。员工 390 查 12 月 8 日同价，第 2 版上海 630 超 20、杭州 480 超 170。南昌未给出金额，说明未找到该城市标准。改金额清除旧结果并重新确认每人每晚，能回看刚才的自查并返回申请。上述样例的链路、数据、内容、呈现通过，截图 output/role-ux/sol/lodging-live1213-*。本次留下自查历史，没有提交费用单。制度未给出提交期限，不推断日期。未覆盖所有文档格式、历史撤权、跨夜多人合计或正式审批。
- 隔离预览 18620 的 index-CfbJ4GKX.js，管理员 1440 和员工 390，工作台输入「住」看分类联想，选择住宿或直接查询、查原文、带入助手、清除参考文件、恢复原草稿。限定这组操作，链路、数据、内容、呈现通过。按 2026 年 12 月 8 日查到第 2 版 480 和 630。管理员能看 10 月的第 1 版 420 和 570，员工只能看到第 2 版，10 月没有给出数字。未发送问答。适用期不明的另一份文件保留提示。本次只验证了样例中可识别日期和住宿条款的文本，其他格式、已登记自定义规则、登录中撤权与中文输入法实机未验。
- 原始截图集位于 output/role-ux/luna/index.html，修复后截图位于 output/role-ux/sol/dashboard-live1-*。原始集只用于复现与比对，修复项以同一角色同一操作重跑为准。
- 原版四个账号的侧栏与角色一致。指定一审人可见费用审批标签，本次抽查的普通员工、审计员和未指定管理员没有该标签。未验证本轮撤权和双窗口处理。
- 员工在 1440 和 390 宽度逐个打开六种模板，换模板、清空、返回原问题、重进、主动清空原问题。能恢复未删除的草稿，清空的草稿保持空白。链路、草稿数据、文字及呈现通过。没有点发送，本项不涵盖计算结果或手机实机。
- 管理员从菜单进入关系探索，搜 CC-304 后看到 15 项。第一个对象的详情在约 4.45 秒时出现，返回保留搜索词。首次截图仍在加载，补查才看到详情。关系本身是否正确另验。

### 已知的反例和交付方式

每批保留一条正确对照与一条会出错的实际样例。跨文档题要对照 CC-304 合同、变更单、实测记录和缺陷，缺签认时不能断言已验收。采购题核对 PO-4821 与 PO-4827 的原承诺日、变更日及适用计分办法。财务题仅用已过账的 72,000 元和 -18,000 元得出 54,000 元。销售题核对 11 月 942,700 元销售额及 412,140 元毛利。缺失的付款日要明确说明查不到。实际问答、页面引用和下载文件各自核验。

每条记录用「版本和入口、角色与屏幕宽度、输入、做了什么、应看到、实际看到、前后截图或录屏、下载文件、复测结果」。链路、数据、内容、呈现四项分别标通过、不通过、未验，不适用写理由。真实页面没有走到的步骤一律未验，脚本成功、请求正常、截了首页和演示用假数据都不能替代。逐批交付可点击入口、实图和剩余问题。遇到问题先留失败画面，再按同一路径修复复测、检查相关入口，最后由负责人查看实际结果再判定。

## 2026-12-14 经营巡检与待办事项（验收反馈 09，待开发）

- [ ] 第一优先：业务负责人在经营巡检中按单条或分组设置时间范围、组合条件、执行频率和接收人，查阅执行记录与异常明细。数据过期、缺失或执行失败时，明确说明无法判断的原因。
- [ ] 第一优先：需要处理的异常进入责任人的「待办事项」，点击可查依据、认领或转交。持续异常更新同一项，改派后原负责人失去办理入口，恢复后由负责人复核关闭，已处理可回查。用多角色浏览器核对通知、计数、权限和旧链接。
- [ ] 第二优先：从问答结果或业务模板创建持续巡检，预览规则并确认，支持同比、环比和历史波动检查。
- [ ] 第三优先：从异常详情跨表核对，查看有数据依据的可能原因，并沿知识图谱查找相关资料。

## 2026-12-14 系统运行概览与任务排查（验收反馈 10，待开发）

- [ ] 管理员从「系统运行概览」查看模型、数据库、文件服务、后台任务、排队和服务器资源。按今天、近 7 天、近 30 天查看使用人数、各功能使用量、成功与失败次数和耗时趋势。记录少时展示实际次数和单次用时，缺少监测数据时标明未采集。
- [ ] 从变慢或失败的功能点进「任务运行记录」，保留时间范围和筛选条件。打开具体任务查看排队、查资料、模型回答、生成文件等实际阶段用时，区分等待用户确认和系统处理，返回后保留浏览位置。
- [ ] 持续异常通知有权限的管理员，需跟进时进入待办。实测同一故障持续、恢复和再次发生时的通知、待办、处理记录与权限，避免重复提醒。
- [ ] 管理入口统一为「系统运行概览」「任务运行记录」「AI回答质量」「操作记录与风险管理」。核对侧栏、页标题、帮助、旧链接和各角色可见范围，桌面及窄屏走完从概览到任务再返回的流程并截图。

## 2026-12-14 操作记录与风险管理（验收反馈 11，方案已确认，待开发）

- [ ] 风险提醒：管理员优先看到待核实的批量下载、重要资料删除、共享范围和权限变更。展示触发依据与影响范围，支持核实、记录正常业务原因或转交待办，同一事项避免重复提醒。
- [ ] 操作记录：按人员、部门、日期、业务对象和动作跨页查找。展开显示具体对象、操作和结果，失败时说明已知原因。历史记录缺少详情时明确说明，收起或返回保留筛选和位置。
- [ ] 变更追踪：对照账号、部门、权限、文件和制度版本的变更前后内容。授权管理员可进入对应业务页面核对当前状态，确认后调整权限或恢复可用版本。纠正操作另记一条并关联原记录。
- [ ] 事件调查：按人、文件、问答或单据还原经过，串联资料引用版本、审批流转、通知发送结果。缺失环节标明未记录。审计员按授权只读查询和导出，查看问答原文、附件和办理事项分别校验权限。
- [ ] 浏览器验收：用管理员、审计员和无关员工核对从提醒到详情、处理、回查和导出的完整路径。覆盖误报、权限变化、旧链接、失败重试、刷新和待办计数，留存桌面与窄屏截图并核对导出内容。

## 2026-12-14 智能助手升级（验收反馈 13，调研后方案已确认，待统一开发）

保留统一对话入口，提供「查找资料」「分析数据」「生成报告」「办理业务」四个快捷操作。企业可按岗位配置常用任务和关注事项，实际可见内容以当前账号权限为准。复杂操作用侧栏或二级页面，返回时保留原问题、草稿、资料选择和浏览位置。实施前先出页面效果图。以下六批覆盖 17 项能力，第一批共用已有整改任务。

### 第一批　先修好操作过程

- [ ] 复用反馈 01–08、12 的申请、附件、权限、搜索、通知、待办和操作反馈。用真实浏览器核对发起、确认、拒绝、取消、重试、切换、返回、断线重连及权限变化。特别复验要求 PDF 却确认生成图表、执行中仍提示待确认、旧错误串到新模板三个场景。

### 第二批　理解企业用语，找对资料

- [ ] 01 企业业务知识配置。授权人员维护术语、同义词、指标算法、适用范围和生效版本。不同企业对同名指标采用各自定义，回答可查依据。
- [ ] 02 智能搜索。按权限联查文档、数据、历史对话、报告和业务记录，点开原文后能回到搜索结果。
- [ ] 03 自动选择资料和数据表。显示选用的来源和版本，允许替换。多份相似数据无法判断时先询问，找不到依据时说明缺什么。

### 第三批　核准数据关系和计算结果

- [ ] 04 数据关系管理。识别关联字段、唯一性、空值、单位及一对多关系，歧义交由管理员确认。数据换版后重新检查。
- [ ] 05 多文件联合分析。按确认的关系合并销售、成本和回款等数据。用一笔订单分三次回款验证销售额只算一次，能核对各表明细和期间。
- [ ] 06 制度与业务联合核查。按业务发生日期对照有效制度和多笔业务记录，列明差额、缺件、依据及无法判断的项目。

### 第四批　按岗位协助办理业务

- [ ] 07 个人工作助手。按岗位和授权展示本人待办、常用任务及关注项目，调岗或撤权后同步更新。
- [ ] 08 对话办理业务。复用正式业务流程，先以费用申请走通草稿、提交、部门一审、财务复核和进度查询。执行前重新核权，用户确认后只提交一次。
- [ ] 09 对话内可编辑表单。允许修改自动填写的字段、上传附件、补材料、保存草稿或取消。金额、日期或城市变化后重新核对制度，提交后可打开同一张单据。

### 第五批　主动跟进与分析

- [ ] 10 持续追踪问题。复用反馈 09，从回答创建巡检，确认数据范围、条件、频率和接收人后启用，可暂停或取消。
- [ ] 11 智能任务跟进。将选中的异常转给有权限的负责人，复用反馈 06、07、09 的待办与通知，跟踪到复核关闭。
- [ ] 12 异常归因。展示数据变化、影响金额和计算依据，将已证实事实与仍待核实的推测分开。
- [ ] 13 知识图谱联动。从回答或异常沿关系查阅授权范围内的项目、合同、人员和资料，能查看关系依据并返回原问题。
- [ ] 14 每日工作简报。按岗位汇总当天待办、逾期和重要变化，点开可处理具体事项，发送和查看时均核对权限。

### 第六批　改进回答与报告复用

- [ ] 15 标准答案与人工纠正。衔接反馈 10 的「AI回答质量」，从用户反馈到负责人审核、发布和同义问法复验。制度换版时旧答案重新核验。
- [ ] 16 智能报告定制。支持模板复用、定期生成、单独更新指定内容，保留其他已编辑部分，逐页核对下载文件、期间、金额与引用版本。
- [ ] 17 长期工作偏好。经用户选择保存常用分析方式、项目和报告偏好，允许查看、修改、删除或停用，切换账号后相互隔离。

各批用有权限、无权限和权限变化的账号走适用流程。桌面与窄屏保留关键步骤截图，分别记录链路、数据、内容、呈现和实际下载结果。流程未走完不得判通过。

## 2026-12-14 关系探索与业务页面联动（验收反馈 14，已确认，待统一开发）

保留「关系探索」独立入口。优先让用户在办理业务时就能查到依据，其次支持直接提问，需要深入调查时再展开完整关系图。与第 13 项共用关系数据、权限判断和问答能力。

- [ ] 就地查依据。审批单旁显示相关项目、适用制度、任务和费用记录，合同旁显示客户、项目和付款记录，报告旁显示数据版本和计算依据，异常详情显示相关人员、来源及可能受影响的业务。优先呈现最相关内容，点开侧栏看原文，关闭后继续原操作。
- [ ] 自动建立关系。覆盖项目、客户、人员、文档、数据和业务依赖。使用实际业务记录及范围内唯一的编号识别关联。上传时识别的疑似关系、同名对象及冲突交由有权限的人核实，允许纠错。展示来源、版本和确认状态，推测不得当作事实。
- [ ] 直接问助手。以「CC-304 还有哪些事情没完成，哪项影响验收」为例，列出有依据的事项、负责人、状态和依赖，缺少证据时说明。可打开原事项、查看关系或确认创建跟进任务，返回后能继续追问。
- [ ] 快速找到对象。首页提供最近查看、我的关注、与我相关和最近变化。输入名称或编号按类别联想，区分同名和版本。详情可看概览、分类列表、时间线与影响分析。更新资料前能查受影响的规则、报告和待办，历史引用保留原版本。
- [ ] 简化看图。默认只展示一层，标明中文关系和依据，支持拖动、缩放、展开、收起、返回上一步和复位。大量记录支持搜索、筛选、排序、分页。手机默认列表，可全屏看图。切换视图或从详情返回保留选中对象、筛选、位置及缩放。
- [ ] 浏览器验收。用实际演练数据走完「填写审批意见 → 查看制度原文 → 返回同单继续审批」和「问项目进度 → 查看证据 → 返回追问」。对照改造前后同一任务的搜索和跳页次数，核对结论、来源、草稿与结果。覆盖无关联、慢加载、失败重试、换版、删除、撤权、调岗、旧通知返回和迟到响应。无权内容不得出现在建议或关系图中。桌面及窄屏分别留截图并记录结果，未走完不算通过。

## 2026-12-12 全站界面与操作流程复核

- 页面验收可用[澄川工业服务样例](../scripts/seed_enterprise_demo.md)。在隔离站重复运行同一脚本，导入仓库现有知识库和按部门生成的业务资料，补齐账号、台账和审批单。员工、部门负责人、财务和审计员可按各自入口继续操作。
- 专项知识库新增 19 份资料、20 个版本，覆盖合同验收、供应商履约、财务月结、人员入场和事件复盘。真实隔离站验证了供应商制度两版读取、三页合同附件的第 2 页原文和二级财务底稿的访问限制。CC-304 四文档问答能找到合同和已签变更，但未有效取回实测记录，答案缺少实测数与验收结论，保留该问题作为跨文档检索的复测题。
- 采购问答能把 PO-4821 和 PO-4827 判为按期及逾期，但前者“承诺日”栏仍显示原日期，漏引计分办法。资料目录在本机同时执行问答时出现浏览器超时；直接读取同一员工目录用了 106.71 秒，返回 46 份有权查看的资料。复测需保留跨部门限制，并核对列表响应和搜索能否及时出现。
- 财务问答额外读了题目范围之外的《预算与支出对照表》，将费用明细用于收入结论。正确结果应由试点复核表的 72,000 元和 -18,000 元两张已过账凭证得出 54,000 元。最终验收日和付款日的缺证题没有保存答案。这两题保留作修复后的复测。
- 2026-12-13，重新由实际岗位在 18620 勾选原件发问。交付题只引用合同与变更，漏观察数据及暂缓结论。采购题的实际完成日与按期结果正确，但把原 11 月 18 日写为采用的承诺日，漏引用计分办法。财务题已限定两份选件，却误把 12 月过账的 6,000 元并入 11 月，显示 60,000 元，原表本期为 54,000 元。缺证题浏览器请求已发出，原场次未留可判定答复。失败现场分别在 output/role-ux/sol/dashboard-cc304A-employee-1440-*、business-purchasing-dec13-c-1440-*、business-finance-dec13-a-1440-*。
- 2026-12-13，新版隔离后端复验 CC-304 四文档原题。交付员工在 1440 宽度从资料中心勾选四份原件，问答实际引用合同第 2 页、签署变更、观察记录第 2 页及未签讨论稿，四个引用均可打开。巡检完成率 98.20% 高于 98% 门槛，可用率 99.79% 低于 99.85% 门槛，期末一个 P1 未闭，不能通过验收。未签稿仅供参考。该题链路、数据、内容、呈现通过。证据在 output/role-ux/sol/dashboard-cc304B-employee-1440-*。
- 2026-12-13，财务主管在同站勾选两份原件复验，回答列明 72,000 加上 -18,000 等于 54,000 元，未过账的 12,000 元和 12 月 3 日过账的 6,000 元排除。两个出处均可打开，复核表定位第 1 页。金额、期间和文件正确。回答把制度首段划期规则笼统归在「指标定义」小节，页面引用所示第 1 至 7 段覆盖实据。该场次证据在 output/role-ux/sol/business-finance-dec13-fixed-1440-*。
- 2026-12-13，同站新版的采购题已改用 11 月 21 日和 11 月 20 日两个正确的承诺日，三个引用可打开，计分办法为第 2 版。第一单实际完成日仍指向例外审批，且把供应商确认写在负责人审批的时间。第二单也漏了首日部分合格与事后申请未获批准。该场次内容仍不通过。证据在 output/role-ux/sol/business-purchasing-dec13-fixed-1440-*。
- 2026-12-13，同站新版在 390 宽度答出最终验收签认日期和实际付款日期均无法确认，两个出处可打开，观察记录定位第 2 页。同时发现正文露出检索片段编号，未把双方签字的最终验收单说成待补材料。证据在 output/role-ux/sol/business-missing-dec13-fixed-390-*。
- 2026-12-13，采购第三次复验在同一题里把未获批准的 11 月 23 日申请写成已获批准。浏览器中的引用摘录显示收货清册只取了说明段、例外审批截在第二单的行号附近。直接核对隔离索引，实际入库表和未批原句均已入库。修改后用该批原始分段回放，两条订单行、11 月 21 日 15:10 和 11 月 24 日 13:40 的实际入库、96 件及未批证据同时进入摘录。第三次失败记录在 output/role-ux/sol/business-purchasing-dec13-evidence-1440-*。
- 2026-12-13，采购原题再次从实际浏览器发送。第一单采用 11 月 21 日，当日 15:10 合格入库，按期。第二单 11 月 23 日申请延期未获批，保留原承诺日 11 月 20 日，11 月 24 日 13:40 才合格入库，逾期。答案将实际日期指向收货清册，批准和未批准指向例外审批，三个版本原件均可打开。页面给出实际日期和逾期结论，未单列相差四天，所引清册保留 96 件的首日入库记录。证据在 output/role-ux/sol/business-purchasing-dec13-records-1440-*。
- 2026-12-13，390 宽度再次复验缺证原题。两个日期均明确无法确认，分别说明缺甲方复核签认与财务回执。正文给出文件名，页面引用可打开观察记录第 2 页及待办清单。正文未出现检索片段编号。证据在 output/role-ux/sol/business-missing-dec13-records-390-*。
- 2026-12-13，从采购清册实图发现 Word 表格以竖线源码显示，混有内部文件名。修改后把表头、日期和明细渲染为表格，窄屏可横向查看，说明文字保留。用从隔离站取得的原始提取文本和新版构建包，在 Chromium 1440 与 390 宽度验证原值、横向查看和关闭预览，通过后同步到 18620。此次渲染验证使用记录下来的原文，原临时凭据文件清理后未再登录联调。证据在 output/role-ux/sol/document-table-render-*.png。文档预览行级范围的 15 项定点用例通过，更广的页面状态用例有 7 项未通过，涉及审批首页、工作台和历史入口断言，记录在 output/role-ux/sol/doc-preview-vitest.log。

按人要办的事情检查界面。同一个人可能同时是申请人和指定审批人。切换身份后重新核对入口、正在看的内容和当前可做的操作。服务端决定可操作的范围。

| 谁来用 | 第一件要找的事 | 不能出现的误导 |
| --- | --- | --- |
| 初次使用或登录已过期的人 | 登录、修改初始密码、获取帮助、回到有权打开的原页面 | 账号未核实就露出上个用户的内容，换人后恢复旧草稿 |
| 员工、资料维护人、做分析的人 | 查资料、提问、看出处、继续上一次对话、取报告、办自己的申请和确认 | 未授权的异常处置、删除数据、审批配置，或把问答确认当成审批别人的费用 |
| 负责业务的经理 | 找到分派给自己的异常，按原筛选逐条处理，核查来源 | 默认所有经理都能审批，详情返回丢失筛选 |
| 部门一审人、财务复核人 | 在待办看分到自己的单据、当前步骤和上一步意见，处理后能查结果 | 无授权仍可处理、把一审通过当成最终通过、旧通知替换成其他单据 |
| 审计员 | 先查操作记录，再看有权查看的资料、关系与成果 | 首屏请求无权使用的经营统计，提供上传、删除、提交费用或管理账号的按钮 |
| 管理员 | 账号、部门、审批授权和系统运行情况分区，能回到日常工作 | 管理权限直接变成单据审批权，把内部编号、接口和调试内容当成给用户的说明 |

| 复核范围 | 走完整段操作要看到什么 |
| --- | --- |
| 登录、工作台、导航、账号、帮助 | 电脑和手机都能找到高频动作。帮助可返回原处。直接打开旧地址有正确结果或明确退路。退出、换人、权限改变不串信息。 |
| 文档和数据、助手、关系探索与单份资料的关系、成果 | 上传时区分正在处理、可用、失败及暂时查不到结果。预览、切模板或看原文后能继续编辑。没有资料、查不到、无权限有不同说明。 |
| 异常、待办、通知、费用自查、申请与审批 | 进入前能分清要做什么，办理时能退出，重复点击和断线不会让人误以为要重办。重开旧链接仍核对同一事项。 |
| 账号与角色、费用审批设置、任务排查、响应速度、回答评测、操作审计 | 可分清查看与修改。保存前能取消，失败可纠正，成功能核对。未测量与零值分开。记录说清谁做了什么、进展和结果。 |
| 进入问答模块、周报设置、报告预览等二级界面 | 操作对象、所用资料和返回入口清楚。选错模板、清空输入、开关设置、切换页面后能继续。问答和报销分别保留各自的草稿。 |
| 打开费用单据、填写申请、费用自查 | 申请人能核对进度。部门一审人和财务复核人只处理轮到自己的单据。核对人、金额、用途、前一步意见和处理结果。返回能找到原单据。 |
| 打开账号、部门、岗位等表单和消息 | 展开菜单能直接选，第一次按退出键关选项，第二次才关弹窗。手机底栏不遮挡保存按钮。关闭后能继续原来的操作。 |

每一组同时检查正常、有等待、无数据、失败重试、返回、刷新，以及适用的中断和权限变化。对照桌面与窄屏实图，核对菜单、对话框、长名称、文字放大、键盘焦点和底栏遮挡。浏览器样例、真实预览和仍未验证的部分分别记录。全量回归、主站、虚拟机和交付包仍留到发布阶段。

12 月 12 日复核记录

- 报告排队后需要本人确认时，点「查看待确认操作」进入对应记录，再点「回到这一轮对话」能找回原问题。浏览器样例同时放入同一对话的另一条待办和另一对话的同号待办，桌面与手机都只显示目标记录。打开和返回没有代用户批准或驳回。确认页显示操作、发起时间和期限，缺少期限时不编造时间。

- 隔离预览能演示管理员在桌面和手机宽度打开 16 个页面。问答草稿进入趋势分析，清空后仍在模块内，返回找回原问题。费用申请带金额进入自查，返回仍保留申请，再切回问答可继续输入。页面跳转、草稿内容和排版通过。没有发送问题、提交费用或改账号。
- 本地浏览器用样例检查了员工、部门负责人、管理员和审计员的入口，另按单据检查申请人、一审人和财务的操作。六个问答模板、选表与取消、审批详情与返回、弹窗和消息在 1440、390、320 像素宽度检查。帮助的 19 篇内容可打开和返回。样例中的操作和呈现通过。未用真实多账号流转单据，未核验模型回答、报告文件或手机实机。
- 发布前仍需复验真实账号的审批交接、撤权和旧通知，以及问答发送、断线恢复到下载成品。原版也失败的按钮数量、旧导航结构和源码注释检查单独保留。登录整页缺两张历史对照图。截图和检查结果在本机 output/role-ux 下。

## 2026-12-11 用户操作往返与恢复

用桌面和手机窄屏从实际入口操作。每条先走完一次，再逐项试返回、切换、取消、断开和刷新。结果以当前页面、原任务或单据、已保存内容共同核对。

| 用户场景 | 浏览器验收条件 |
| --- | --- |
| 问答里打开分析模板再退出 | 新问答和有历史的对话都能退出模板，回到原对话，保留之前的问题、任务类型和已选资料。 |
| 清空或更换模板 | 清空后留在准备界面。更换再返回时分别保留两个模板的输入，包括用户明确留空的输入。 |
| 打开答案出处、关系图或报告，再返回 | 关闭或返回后找得到原回答和滚动位置，未发送内容仍在。预览失败也能退出，手机和键盘能完成相同操作。 |
| 任务进行中切页、刷新或主动停止 | 重新打开能继续看同一任务。停止后显示最终状态，已生成的成果可以查到。 |
| 提交费用申请、审批或上传时丢失回执或重复点击 | 能查询上一次实际结果。成功只生效一次，失败后可带原填写内容重试。 |
| 通知指向已由别人处理的事项 | 仍指向原单据或告警，说明已发生的处理结果和可做的下一步。 |
| 列表筛选后打开详情再返回 | 回到原筛选和上一条记录的位置，可继续处理下一条。 |
| 登录过期或权限改变 | 同一账号重新登录后能回到原入口。权限失效时说明原因和去处，换账号按新权限打开。 |

本轮浏览器验证问答模板往返、原文预览关闭、问答处理中切页再停止、告警通知保留筛选、费用提交丢回执与重新登录。待核对报告预览往返、上传丢回执、旧审批通知、其他列表的返回位置和真实模型任务在刷新后的最终结果。

## 2026-12-10 V5 关系探索与审批整合

| 用户场景 | 验收条件 |
| --- | --- |
| 在智能助手生成含图 PDF，从成果打开「查看计算依据」 | 合成费用样例通过真实浏览器预览、下载、逐页核对和来源回查。数据更新后，旧报告仍能打开生成时的版本。共享口径按当前数据及制度权限显示。 |
| 在关系探索查报告、告警、资料和费用单据 | PostgreSQL 重建后报告来源和资料连线可查。桌面和 390 像素窗口通过历史数据预览。费用申请人能打开对应单据，未获授权的其他部门只看到统一空态。 |
| 询问需要配套表单的现行制度 | 一条合成问题通过真实模型验收，答案含两项材料，引用制度和表单的实际版本。历史、单资料和跨部门补查的边界已定点核对。资料不足、冲突和性能仍需成组对照，开关默认关闭。 |
| 验收与交付 | 本地候选已完成上述定点复验。整版回归、主站切换及离线交付待发布阶段处理。 |

## 2026-12-07 V5 平台增强

主站已于 2026-12-07 发布 `d3fc7447`，数据库新增 5 项迁移，尾号 0031。主站与离线包核对了五个镜像的实际 ID。发布过程中 Compose 命令中断，补启动已创建的前端与执行器后核对所有服务并完成浏览器验收。企业微信、钉钉和内部系统集成已移出 V5。[实施计划](superpowers/plans/2026-12-06-v5-platform-enhancement.md) · [主站发布记录](../output/v5-handoff/main-v5-20261207-161518/status.json)。

C18 首轮在 `a1a1ace9` 上因主机异常重启中断。按用例 ID 保留已完成结果，在修正版补跑 839 项，再在 `d3fc7447` 定点复验。分段合计覆盖 11,218 项，11,122 项通过、96 项跳过。V1 冒烟分段通过 9/9，V2 分段通过 12/12。最终版复验告警、图谱及拒绝契约。[回归记录](../output/v5-handoff/c18-d3fc7447.json) · [冒烟记录](../output/v5-handoff/smoke-d3fc7447.json)。

| 功能 | 已核对的用户场景 | 当前证据 |
| --- | --- | --- |
| PDF 来源与解析质量 | 实时和窄屏历史打开同一旧版第 2 页。第 2 版有一页 OCR 无文字，预览显示部分内容已提取。撤权后引用清除，原文预览和原件下载均返回 403。旧记录质量兼容和索引失败保留可用版本由定点回归验证。一次额外抽查的知识问答在 90 秒内仍处于检索，保留超时记录。 | `citation-d506121112/result.json`、`citation-d84f78a0a1/result.json`、`citation-f71cd54051/result.json` |
| 文本与表格来源 | TXT、Markdown 第 4 行及 Word 第 3 段与原件一致。CSV 从答案打开原表第 3 行 A–C 列。XLSX 预览打开原工作表第 4 行 A–C 列，跨部门行未显示。 | `text-locators-aec728b2/result.json`、`csv-locator-842b31ff/result.json`、`graph-d3fc7447.json` |
| 指标与阈值告警 | 已支付两笔合计 2,200 元，答复、PDF 和告警均使用口径第 1 版。发布第 2 版后新计算为 900 元，旧 PDF 哈希与告警结果不变。过期口径返回 409，0% 和零分母分别由回归用例核对。 | `metric-report-4bab6683/result.json`、`inbox-alert-a94d435a` |
| 图谱复核与发布 | 拒绝本人复核和本人晋升，跨部门请求返回 404。两个并发发布复用同一口径。停用后指标目录撤下该口径。 | `graph-d3fc7447.json` |
| 费用自查与历史 | 制度交界使用两版标准 500／800 元和对应时限，标出批准材料缺口。撤权后历史仍保留费用记录，制度内容隐藏。 | `graph-d3fc7447.json` |
| 站内通知 | 来源和未读筛选及跨页全局计数通过。清除旧通知后，新待办仍为未读。从第二条通知进入唯一对应待办并批准。旧确认和重复提交返回 409，实际下载的两页 PDF 对应两个期间各为 2,000／2,600 元。批准后执行异常由后端和前端定点用例验证。 | `inbox-alert-a94d435a`、`approval-a332ad29/evidence/approval-87fdeee817/result.json` |
| 检索调试与 Trace | 比较同一次检索的前 1／3 条，显示实际阶段耗时和 RRF 降级。回退再复装后仍能从 PostgreSQL 回放同一条成功和失败请求，重复读取不调用模型。 | `console-f1dc5c0c/result.json`、`replay-41cb81cb/result.json`、`replay-c46071f3/result.json` |
| 配置修订 | 候选宽度 100 → 101 → 100，发布与恢复都形成修订，新请求读取对应值。越界、过期和普通员工请求被拒。 | `console-f1dc5c0c/result.json` |
| 批量评测 | 最终版在配置回退后实跑同一 30 题合成集两次，两轮均处理完毕并保留逐题结果。先前两轮实测出现 2／0 项执行失败，失败题留有记录。资料条件相同时可比较分数，版本或配置变化时列明差异。 | `evaluation-d3fc7447.json`、`evaluation-727a6300/result.json` |
| 主站验收 | 员工打开制度出处，经理下载两版制度混合 PDF 并核对金额，窄屏处置告警后桌面同事读回，管理员恢复账号并核对审计。桌面和窄屏下载哈希一致，跨部门下载 403。验收账号已清理。 | `main-v5-20261207-161518/status.json`、`main-v5-browser/business/20261207-162034-336393/result.json` |
| 断网交付 | 先前候选在 VMware 完成空环境安装和备份恢复。`d3fc7447` 在恢复卷上验证升级、旧 PDF 哈希、七天制度出处、2,200 元分析和两页新报告。隔离站与断网 VMware 均保留迁移 0031，实退 `fb44c192` 后复装 `d3fc7447`。最终包已校验 SHA-256。 | `vmware-0921f34c/result.json`、`vmware-d3fc7447/result.json`、`vmware-d3fc7447/upgrade-new-workflow/browser-result.json`、`vmware-d3fc7447/runtime-rollback.json`、`rollback-d3fc7447.json` |

主站重建应用服务时沿用现役 Compose 文件链，最后一层为 `output/v5-handoff/main-deploy.yml`。离线交付目录为 `E:/enterprise-brain-closeout-20261125/v5-20261207/release-d3fc7447`。验收资源为本机、合成资料、桌面及手机浏览器模拟、断网 VMware。VMware 升级时因磁盘空间有限，导入缺少的 OCI 层后核对五个镜像 ID。[导入记录](../output/v5-handoff/vmware-d3fc7447/offline-image-import.json)。

## 2026-10-25 企业使用体验与历史测试收尾（执行中）

### 2026-12-01 学生项目演示验收范围

- 业主确认当前为学生项目。用合成资料、本机主站、断网 VMware 与可用的手机浏览器模拟验证。沿用已通过的安装、恢复和本地模型证据。客户现场、真实业务资料、额外手机实机及正式商业分发列为后续扩展。72 小时观察已暂停。
- 复用已验收的两页合成 PDF，在 377 像素 Android 视口、微信浏览器标识和 390 像素 iPhone WebKit 模拟下，成果及资料库都能预览、滚到末页和下载，下载字节与原件一致。三组桌面快捷方式提示正确；微信模拟的下载链接交给另一独立浏览器后也能收到同一份 PDF。结果在 `output/dec01-policy-release/mobile-pdf-matrix-cases/`。
- 修复已选表的月度汇总只说“导出一份 PDF”时可能漏掉确认。`dec01-student-demo` 完成隔离回退演练和主站 1440／377 像素实测，两端都生成并下载两页 PDF，逐页核对期间、1,200 元净额、原始明细、来源版本及执行审计。链路、数据、内容、呈现通过。
- 学生演示离线包三个归档校验通过，五个镜像与主站及 VMware 导入摘要一致。断网 VMware 从最近一次恢复环境升级，原报告哈希和访问边界保留。377 像素浏览器用同一问法重新确认并下载 2,200 元的 PDF。证据为 `output/dec01-policy-release/latest-vm/student-demo-upgrade.json`。
- [演示步骤与样例](student-demo/README.md)已整理。主站用三个独立角色从准备样例走到制度原文、两笔合计 2,200 元、两页 PDF、告警确认与关闭及跨部门拒绝。390 像素浏览器可滚到末页并下载同一文件，通知全部已读、取消清除、重新确认清空及重开均通过。前端和后端定点回归通过，复用原 C18 全量回归记录。合成测试资源已清理，报告和截图保留为演示备用。

### 2026-12-01 主站复验与 12 人混合并发

- 费用自查和新版前端已上主站。1440、393 像素浏览器走通费用依据、账号入口、报表确认和 PDF 下载。隔离站使用同组资料完成升级、回退、重新安装。主站报告队列保持关闭，沿用直接入口。
- 隔离站报告队列开启后，执行器在开始接单前预加载报告入口。首个报表 7.45 秒到待确认，确认后 1.31 秒可取 PDF。12 个独立浏览器会话同时提交，10 人拿到各自报告，另 2 人用本地模型查到制度原文。报表到待确认 1.86–12.30 秒，确认后 13.91–14.28 秒出现成果。异部门数据和 PDF 下载都被拒绝，审计与交付一致。10 份合成报告共 20 页逐页检查，复验另修报告文案。该读数只覆盖本机这组负载，生产并发待定。证据在 `output/dec01-policy-release/`。
- 主站升级至 `dec01-report-delivery`。明确不生成图表的 PDF 直接展示明细，原表已标单位就省去单位待确认提示。支持“报告包含合计”这一问法，缺失的具名指标仍须提示。隔离站含图报告的 980、320、−100 元与原始明细一致，长类别名、退款负值、净额 1,200 元和来源版本逐页核对。隔离站实际回退、重装与主站桌面、窄屏预览和下载通过。本组链路、数据、内容、呈现通过。
- `dec01-report-delivery` 已打成内部离线预验包，核对了与在线镜像相同的摘要并校验归档。包内附 Qwen3.5-9B 与 Nomic Embed Text v1.5 的 Apache-2.0 许可全文和来源。随包 Redis 7.4.11 及镜像依赖的外部分发条件仍待核对。
- 在断网 VMware 对已恢复的环境使用 `dec01-report-delivery` 升级、回退并再次升级。每步核对已有资料版本、会话、计算、部门权限、下载和零待处理队列。再次升级后，浏览器复查资料及原对话，下载 PDF 的 SHA-256 与备份前一致，诊断确认 23 项迁移齐全。证据为 `output/dec01-policy-release/report-delivery-vm-proof.json`。
- 选表提速将拒绝审计改为 PostgreSQL 批量提交，仍按资源记明原因。隔离站同一组 300 份异部门资料，列表耗时从 6.109 秒降至桌面 0.282 秒、393 像素窄屏 0.453 秒。列表保留可见文件和受限数量，逐文件审计全部入库，异部门预览返回 403。合成资料已经清理。
- 主站约 34 万条审计使初次载入超过 27 秒。数据库按原有上限返回最近 2 万条，完整历史仍保存在库中。最终版 `dec01-catalogue-ready` 完成隔离回退演练及主站复验，冷启动后桌面选表 0.92 秒，随后窄屏 0.11 秒。桌面、窄屏均完成确认、预览、下载和执行审计，共四页逐页检查。证据在 `output/dec01-policy-release/`。
- `dec01-catalogue-ready` 内部离线包归档校验通过，与主站镜像摘要一致。12 月 1 日 19:33 主站可用性观察首条通过，随后按业主要求暂停，后台进程已确认结束，首条记录保存在 `output/dec01-policy-release/catalogue-ready-72h.json`。
- `dec01-catalogue-ready` 的五个归档镜像按摘要在断网 VMware 验证，从空卷安装并用 CPU 本地模型通过制度问答、打开原文、合成费用核算与两页 PDF 下载。备份恢复至另一套空卷，核对原会话、计算记录、PGVector、跨部门权限与下载哈希。对恢复站再做旧版回退、升回最新版和重启，诊断及浏览器再次通过。证据在 `output/dec01-policy-release/latest-vm/`。
- Android 14 模拟器 Chrome 393 像素用最新版主站通过软键盘下发送、制度原文、刷新后历史、滚到 PDF 末页和保存到系统下载目录。下载文件与主站原件哈希一致，两页已逐页核对。最新批量通知在 Chromium、Firefox、WebKit 的 393 像素窗口通过全部已读、取消保留、全部清除及重开空态。荣耀、微信和 iOS 新版实机待验。
- 已核对内部交付包的第三方组件及实际版本清单。模型许可在支持归档中，Redis 的分发方式以及 Ollama 随附 NVIDIA 运行库的授权条件需结合正式交付方式确认。核验表在 `output/dec01-policy-release/第三方组件分发核验.md`。

### 2026-12-01 前端文案与本地模型复验

- 费用自查改为直接检索指定费用类型，限额须有同一条款的文字依据。隔离站同组四例从 10.75–41.96 秒降至 0.09–0.49 秒。浏览器核对住宿标准 637 元、超出 43 元、冲突限额不选数、跨部门无依据时不显示金额、授权摄影标准 913 元。资料断网重试、桌面「我的账号」入口、保存失败、历史任务、成果和运行记录入口通过。三条旧组件冻结断言退出现役，其余同组用例复验通过。
- 统一登录、工作台、智能助手、资料、告警、待办、通知、成果和管理页面的文案。工作台保留三个任务入口，业务页去掉重复导语。清除通知、账号状态变更等操作保留影响说明。刷新等待账号校验时显示进度。隔离站使用 1440 和 393 像素检查 16 个页面与视图，并验证账号校验、通知确认与取消。该版前端随后已上主站。
- 费用自查查找制度标准时曾阻塞账号校验。将检索移到线程池后，经反向代理的校验用时从 8.82–17.05 秒降至 0.03–0.16 秒，三次均早于自查返回。两次自查给出与旧版一致的结果，另一次超过 25 秒。前后记录见 `output/model-acceptance-dec01/precheck-before.json` 与 `precheck-after.json`。
- 隔离站用合成制度在两个本地模型间切换。历史及引用可读，本地模型真实回答，改用轻量模型后核出 1,200 并下载两页 PDF，逐页核对。真实推理中断时结束等待并提示，恢复后可继续。八个独立账号同时提交后均收到带依据的回答。Chromium、Firefox、WebKit 复验桌面与窄屏模型提示。真实手机、客户现场、真实业务负载未验。记录在本机 `output/model-acceptance-dec01/`。

### 2026-12-01 最新版离线交付预验

- 主站同版镜像打包后在断网 Ubuntu VMware 从新项目和空数据卷安装。本地 CPU 小模型完成具名制度问答和引用预览，合成数据核出 2,200 元，实际确认并下载两页 PDF。原安装的备份在另一套空卷恢复，资料及版本、会话、计算、成果与访问权限一致，浏览器复验通过，恢复后 PDF 与原件逐字节相同。链路、数据、内容、呈现通过。
- 用交付包内的运维脚本在恢复环境执行上一版到新版的升级、重启、回滚及再次升级。报告、资料版本、会话、计算和跨部门权限逐阶段核对，最终浏览器可打开原会话、查看原文并下载同一报告。两版数据库迁移清单一致；诊断读到 23 项迁移且未输出测试凭据或制度正文。交付包附三个归档的 SHA-256 校验清单。
- 离线归档中的 `qwen3.5:9b` 和 `nomic-embed-text` 已校验，与主站本机模型清单一致，主站实测生成和嵌入通过。客户目标机、实机和实际业务并发未验，72 小时运行无新记录，外发前仍需核对分发许可。安装和恢复记录在 `output/dec01-main-delivery/`。

### 2026-12-01 单表报告提速和跨页面反馈

- 最新报表体验版 `dec01-report-experience` 已部署主站。桌面与手机尺寸浏览器均通过提交提示、操作确认、切页后接收成果提醒、返回原对话及下载。两份 PDF 共四页已逐页核对金额、单位、期间、明细与来源，审计与实际完成一致。仅使用合成材料，验收账号、会话、数据与成果已清理。主站沿用直接报告入口，报告队列保持关闭。记录在 `output/dec01-main-delivery/`。
- 在隔离站优化已选数据表、月份、分组和金额明确的一份无图 PDF。仍由现有工具计算和记录数据版本，制度核验和复杂问题沿既有路径。报告标题里的日期与统计期间分开解析。
- 同一单表样本的 8 人并发到待确认为 3.70–9.88 秒，旧轮 13.22–25.53 秒。8 人确认后 9.39–9.70 秒收到回执或成果提示，旧轮 12.17–12.55 秒。本轮队列日志显示计算前的模型调用为零。单人冷启动到待确认仍为 15.64 秒，执行器领取到进入任务分类约 14 秒。
- 首单冷启动定位。隔离站用同一合成报表做浏览器对照，按需载入时 15.73 秒到待确认，执行器启动时预加载后为 3.36 秒。编排器和聊天模块分别用时约 6.35 秒、6.05 秒；后者的主要开销来自文档检索依赖，期间模型调用为零。两轮均确认、下载并核对两页 PDF 与完成审计。预加载只在隔离试验使用，下一步先拆分纯表格任务所需代码，再验证首单和执行器就绪时间。本机记录在 `output/report-cold-dec01/`。
- 文档分块与重排序改为按需加载。隔离站同场基线 12.75 秒到待确认，候选版两轮冷启动分别为 9.44、9.55 秒，热运行 3.39 秒。执行器约 1 秒开始接单，候选冷单领取到分类仍需 6.12–6.68 秒。报表链路、数据、内容、呈现通过，三份下载 PDF 共六页已逐页核对。浏览器另验上传合成制度、用本地模型查出时限、从历史打开引用原文。证据在 `output/report-cold-dec01/`，主站未部署。
- 报表等待体验。发送后在输入框下方就地提示提交，刚入队的报表短时间内更频繁读取真实进度，使待确认动作及时出现。持续排队及网络瞬断恢复常规查询频率。隔离站窄屏浏览器通过提交提示一屏可见、确认、切页查看成果提醒以及 PDF 下载。记录在 `output/report-cold-dec01/parallel-wait-ux-result.json`。
- 排队和直接对话入口均在浏览器验证确认后切到资料中心、收到成果提示、回到待办以及下载。8 人的 16 页 PDF 逐页核对，金额、来源、跨部门访问与审计符合预期。后端定点 171 项通过、8 项跳过，前端定点 142 项通过；另有旧顶栏测试 9 项在已发布基线也失败。新版留在隔离站，证据在本机 `output/report-optimization-dec01/`。

### 2026-12-01 C17 八会话并发确认

- 使用与主站应用源码和前端资源一致的隔离站，开启报告队列。模拟 PDF 登记后一次身份存储不可用，系统重查后正常交付；待办闭合、对话正文可重读，执行审计为完成。相关定点回归 6 项通过。
- 8 个独立浏览器会话同时发送，13.22–25.53 秒到达待确认。8 次确认请求在 0.016 秒内发出，12.17–12.55 秒显示回执并从待办移除。对话、执行审计与 8 份 PDF 均一致，逐页检查共 16 页。8 组异部门数据预览和报告下载请求分别被拒。链路、数据、内容、呈现通过。
- 测试账号、数据和成果从隔离站清理。主站报告队列开关保持关闭。本机合成样本结果保存在 `output/c17-dec01/`。

### 2026-12-01 主站部署和多设备模拟

- C21 发现具名制度问答遗漏时限。修复后在候选站和新版主站复验，答复正文包含「7 个工作日」，可打开来源原文，刷新后仍能从历史读到答复；相关定点回归 68 项通过。
- Windows Chromium 与 Android 14 Chrome 使用两个独立账号同时提交任务。员工查询制度，经理确认导出两页 PDF，核对两笔费用合计 2,200 元并确认、关闭超过 2,000 元阈值的告警。逐页检查报告金额、单位、明细、数据版本及无图呈现。链路、数据、内容、呈现均通过。
- Android 预览滚动至末页，PDF 存入系统下载目录并由系统阅读器打开；Ubuntu VMware 经独立虚拟网卡登录并下载。三端取得的 PDF SHA-256 一致。使用合成材料，证据在本机 `output/multidevice-dec01/`。

### 2026-11-30 C19 浏览器模拟试用

- 用独立容器、真实 PostgreSQL／PGVector 和本机模型，在 Chromium 以四个试用角色走查。员工查到提交材料、七个自然日及 900 元由部门经理审批，可打开原文；追问境外汇率时说明样例没有规定。
- 经理核出 3 条费用合计 1,310 元。修复了具名数据表和中文月份被误读为分类筛选、“同时给出合计”被误读为列名，以及导出时忽略明确指定的 PDF 标题。原问法、实际下载与 377 像素预览均复验；逐页看过两页 PDF，金额、柱状图、原始明细和来源版本符合样表。
- 财务范围的告警显示 1,310 元、阈值 1,200 元及计算依据，管理员完成确认、指派和关闭，界面三笔记录可查。管理员按全范围计算的告警不能指派给可见范围较窄的经理。异部门账号无法列出本轮授权外文件，文档、数据和报告下载均返回 403。
- 本轮合成场景链路、数据、内容、呈现通过。47 项相关回归通过。结果、截图和 PDF 在本机 `output/c19-sim/`。真人试用、真实业务材料及手机实机未验，本轮修复在隔离站复验。

### 2026-11-30 C18 第三轮全量与隔离数据库复验

- 第三轮全量执行 11,055 项，逐项记录为 10,958 通过、96 跳过和 1 失败，退出码为 1。运行期间源码指纹未变。唯一失败是分题独立生成 PDF，隔离 PostgreSQL 在报告生成时遇到 Windows 套接字错误 10048。日志在本机 `output/c18-local-runs/20261130-170543-2680a3/`。
- 该用例使用真实隔离库定点通过。复现一次相同连接错误后，隔离库夹具仅在首次连接失败时重连一次，原用例通过，包含三份 PDF 的内容和来源检查。待修正后的完整回归确认。
- 18:56 启动的全量中分期 PDF 通过。由于运行中改动待办文档，工作树完整性检查失败 22 项，pytest 退出码为 1。保持工作树内容稳定后，这 22 项按原编号全部通过。现役产品回归确认通过，保留整轮和定点记录。

### 2026-11-30 C18 第二轮全量与定点复验

- 14:39 至 15:43 的全量回归执行 11,055 项，逐项记录为 10,946 通过、96 跳过和 13 失败，退出码为 1。运行期间代码未变。13 个失败编号在修正后逐项复验通过，连续验证批次共 42 项通过。全量与定点结果分别保留。
- 流式测试直接验证每段正文在后续生成前交付，并核对 24,000 条 Trace 下的事件编号不会扫描整份日志。此项复验未评定固定帧间隔。另修正了 Windows 测试对 Git 子进程环境的干扰和评测夹具的端口选择。

### 2026-11-30 C18 历史失败清单与整轮回归

- 11 月 26 日记录的 1,140 项中，817 项按原编号复验通过，207 项对应退役功能，98 项归独立账面自检，18 项已有通过的现役替代用例。旧清单待处理 0 项。逐项名单和日志在本机 `output/closeout-20261125/c18-full-closeout-20261129/`。
- 显式选择知识问答时，随附数据不会自动触发计算。空开发库能保存新的告警，并在恢复时保留两次观测。现役 PostgreSQL 只读抽验覆盖 8 组角色和部门组合，查询结果均符合当前权限。
- 修复后的首次整轮执行了 11,059 项，逐项结果为 10,831 通过、128 失败、2 执行错误、98 跳过。两个执行错误的测试正文曾通过，pytest 汇总将正文通过和清理错误分别计入，另有收集阶段跳过。130 个失败或错误编号中，129 个已用修正后的代码和夹具定点复验通过，1 个是检查当前工作树改动的历史自检，现役待处理失败 0 项。
- 逐项日志记录的 98 个跳过或预期失败中，55 个补验通过，1 个是已退役的 Chroma 实库盘点，42 个仍未复验。其中 33 个依赖缺失的历史运行文件。补验包括隔离 PostgreSQL 迁移及备份恢复、Redis 7 队列恢复、本机 Qwen 输出和真实 OCR。
- 通知状态库暂不可读时，铃铛和通知面板显示「未读数还没读出来」。可读且确实为零时仍显示「没有未读通知」。110 项通知前端测试和 53 项接口回归通过。隔离站在 1440 和 377 像素各验证五个常用页面及通知的正常和不可用两种显示。不可用回包为合成材料。
- 制度条款用例验证被检索到的条款进入模型上下文，真实业务资料的检索、回答和审批仍需按现役条件验收。最终修改已定点复验，待最新代码的主站部署验收和手机实机复验。

### 2026-11-30 C18 排队结果权限与现役存储

- 撤销资料共享、或用户失去已完成计算的读取权限后，后台问答轮询保留任务状态，隐藏原回答、引用、数据文件名和待确认动作。定点回归验证资料撤销和同会话不同请求的计算隔离。
- 隔离 PGVector 复验连接、读写、删除和事务失败。提交失败后旧版本仍可检索。告警库不可用时，管理入口按授权再返回不可用状态。成果列表用已登记的数据版本验证来源标签。
- 11 月 26 日记录的 1,140 个失败或错误中，655 个原用例已有通过记录，174 个属于已退役路径，81 个是独立账面自检，230 个仍待核对。待核对集合已按原用例编号续跑，日志逐项保存。新增修复尚未部署主站，C18 全量及部署后的浏览器验收待复验。

### 2026-11-30 C18 任务中断、账号与成果下载

- 修复同一会话中上一轮取消回执延迟到达时误停新回答。前端中断相关 72 项通过，Chromium 在 1440 与 377 像素下使用合成流和延迟回执复现时序并验证新回答完整显示。
- 隔离 PostgreSQL 验证账号创建、密码校验、删除，以及按登记的数据版本保存计算结果。成果权限组通过。授权账号下载两页合成 PDF 后，字节一致、逐页可读，跨部门变更后原短期下载凭据返回 403。
- C18 新增 16 个原失败用例通过，累计 627 项通过、114 项退役、399 项待处理。新修复尚未部署主站，C18 全量与真模型中断场景未复验。日志及截图沿用本机 `output/closeout-20261125/c18-full-closeout-20261129/`。

### 2026-11-30 C18 退役范围调整

- 从现役回归移出依赖 Chroma、双写开关及切回旧引擎的历史用例。名单以 `scripts/run_gate.py` 为准。混合文件按用例筛选，保留现役 PGVector、权限隔离、发布和恢复验证。
- 最初 1,140 项中，611 项按原用例通过、114 项确认退役、415 项待验收。其中 9 个待验收项的旧名称无法收集，仍需核对现役替代用例。C18 全量尚未通过。

### 2026-11-30 C18 资料发布、权限与制度预核续验

- 隔离 PGVector 已验证：索引重建或同名资料重传发布失败时，旧版本和旧正文仍可查询。重建保留资料当前权限，重试核对 PostgreSQL 已提交的版本，表格引用保留原文件名。独立关键词缓存仍持有旧正文时，撤销共享立即阻止跨部门命中。
- 新保存的问答和后台报告记录文档证据，回看时按当前目录权限复核。带证据的缓存答案也在返回前复核权限。制度预核保留与审批要求同句的明确限额，限额冲突时保留依据并不出金额判断。
- 11 月 26 日的 1,140 个失败或错误中，611 个原用例已有通过记录，529 个仍无原用例的通过记录。改名或退役用例未计通过。新修复通过本地 API 和隔离数据库定点回归，主站未部署，真模型、浏览器及 C18 全量仍待复验。日志在 `output/closeout-20261125/c18-full-closeout-20261129/`。

### 2026-11-30 C18 环境恢复与续验

- 主站和隔离验收站已恢复。两个网页入口均返回 200，后端健康检查均为 `ok`。PostgreSQL、Redis 和本机 Ollama 容器通过健康检查。
- 审批及上下文装箱定点组 103 项通过，跨身份权限组 97 项通过。隔离 PGVector 的增量索引、分享与发布组 37 项通过，模型口径不符时保留原版本与向量。现行提示词装箱的合成预留测得 559 token，适用的真模型与浏览器复验仍待做。
- 11 月 26 日的 1,140 个失败或错误中，594 个原用例已有通过记录，546 个仍待核对。旧名称替换与退役路径未计通过。C18 全量仍未通过，本轮改动留在工作树。复验日志沿用 `output/closeout-20261125/c18-full-closeout-20261129/`。

### 2026-11-29 C18 产品回归续验

- 修复三处已复现的问题。审批没有新终答时保留历史答复。已公开的一级资料在普通关键词检索和嵌入服务故障降级时均可见，恢复私有后跨部门不再命中。告警跳过损坏工作簿时显示原文件名，并区分全部读失败和没有数据。
- 从 11 月 26 日的 1,140 个失败或错误中，已有 515 个原用例复验通过，625 个仍无通过证据。最近的只续跑批次收集 612 项，80 通过、465 失败、64 错误、3 跳过，另有 46 个旧名称已更换或退役。修复尚在工作树，主站未部署，C18 全量仍未通过。证据在本机 `output/closeout-20261125/c18-full-closeout-20261129/`。

### 2026-11-29 C18 通知收件箱

- 补齐离线用例的资料索引设置后，收件箱测试 35 项通过，包含原失败的 4 项。隔离站用两个跨部门合成账号在桌面和窄屏登录，允许的资料通知正常显示，另一部门的资料名称未出现在通知响应或页面。累计 229 个历史失败或错误已通过定点复验，911 个仍无通过记录。
- 通知库首装验收通过。迁移测试的尾号从 `0021` 更新到现行 `0023`，恢复对版本缺号的检查。17 项定点通过，其中 4 项为历史失败；独立空 PostgreSQL 装齐 23 个迁移，二次运行无待执行项，两个收件人的已读和划掉状态独立保留。C18 最新累计 233 项复验通过，907 项仍无通过记录。

### 2026-11-29 主站登录与通知查询

- 主站上线复验通过，后端 `646a5aeb`、前端 `d7ff610a`。主站采样定位到会话恢复的权限检查等待审计锁。将会话读取、总览及通知的阻塞调用移出事件循环后，独立 PostgreSQL 验证审计表被锁时账号和健康检查仍可响应，解锁后拒绝审计正常落库。
- 主站两轮桌面与窄屏检查共 20 页，14 次账号校验均返回 200，最慢 1.164 秒，无 8 秒重试、页面错误或 API 5xx。四个独立浏览器窗口同时进入问答，账号校验 86–139 毫秒，无权读取会话仍返回 404，数据库留下四条拒绝审计。临时账号已清理。证据目录为 `site-session-audit-20261129`，范围为本机浏览器，C18 全量和实机状态沿用前次结论。

- 主站 `92fb10b0`／前端 `d7ff610a` 已通过登录、问答、资料、成果、帮助共 10 个桌面及窄屏页面，首轮有一次账号重试。独立 PostgreSQL 复现并修复了账号读取与通知目录阻塞无关请求；目录修复 `0dd5138a` 隔离站通过，主站冷启动仍有一次 8 秒超时，已回退到 `92fb10b0`，冷启动阻塞未结案。C18 原失败项新增 4 个通知用例定点通过，累计 225 个通过、915 个无通过记录；两项契约历史账检查在修改前同样失败。
- 运行中的主站也复现超时，直连后端及容器内的健康检查同时受影响。进程栈定位到通知、首页资料与数据列表的逐条权限审计；数据列表修复 `397773f5` 通过独立 PG 回归和隔离站 10 页。主站复验虽打开 10 页，仍出现一次 8 秒账号超时，自动回退到 `92fb10b0`。验收账号已清理，剩余超时待从候选版本的实际运行栈定位。

### 2026-11-27 并发与审批故障复验

- 主站与隔离站已部署 `53b9aafa`，1440 和 377 像素各验五个页面，三个后台服务源码一致。隔离站切回 `05622a00` 复验后装回。Android 14 Chrome 再验键盘及发送按钮、多页 PDF 滚动、同名确认和保存哈希。
- `53b9aafa` 离线包已校验。断网 Ubuntu VM 完成升级、新版备份恢复到独立卷、空卷安装；原会话、计算、CSV 权限和 PDF 哈希保留，空卷安装用本地 CPU 模型算出 2,200 元。恢复站经 Windows 浏览器下载验证。真机、真人和真实 SSO 仍待验。
- C18 旧趋势和租约夹具已适配。60 个定点用例通过，独立 Redis 验证旧执行器不能续租或覆盖重试成果。原失败或错误中累计 221 个定点通过，919 个仍无通过记录。
- 管理操作冷启动。断网 VM 三次重启后，首个新建账号分别耗时 203、219、204 毫秒，并行健康请求低于 20 毫秒。临时账号逐次清理，先前超过 20 秒仍未复现。
- 派生指标。隔离站从经营数据选择同表两列汇总比率，浏览器得 22.00%，计算关联数据版本。确认后下载的单页 PDF 显示公式、分组 20.00%、缺值与零分母限制；当分组缺可计算结果时不绘制普通合计作为替代。Redis 缓存初始化日志已去除连接凭据并复验。
- 主站切换 `0f2fa2fa` 时，浏览器直接打开问答页的一次账号核对超时，按预案回退。前端加入一次有限重试；隔离浏览器注入一次超时后可恢复，无效令牌继续拒绝。断网 VM 的 `0f2fa2fa` 离线升级已通过，原会话、CSV、计算和 PDF 一致。
- 隔离站 8 个合成账号同时提交，约 25 至 41 秒到待确认。逐个确认后，8 份报告的金额、来源和跨部门权限正确，16 页逐页核对。容量结论限于本机相同任务。
- 单份报告故障演练中，身份库第一次读取失败，重查确认权限后正常交付；故障持续或权限已撤销时拦截正文。已结束的任务再次批准或驳回均返回冲突，保留原决定与唯一成果。
- C18 定点。资料解析计数已按离线测试前提补齐索引可读性；数据行范围使用隔离 PostgreSQL 真实版本和计算记录，27 项通过；队列终态 25 项通过。全量回归保留 11 月 26 日的失败记录。
- C18 上传版本查询。隔离容器和 377 像素浏览器复现旧版断连仍返回上传成功。新版明确提示存储暂不可用，失败后无版本记录，恢复重试生成一条版本记录。通知和资料目录夹具已补齐；原失败项累计 173 项通过定点复验，967 项尚无通过记录。全量结果保留，主站未切换。
- C18 指标口径。经营数据首次选择和复用旧分析均校验用户准备问题时的口径。隔离站 377 像素浏览器实测，准备后修改合成口径，发送被拦截、原问题保留、未新增计算记录。42 项后端定点与 51 项组件测试通过，主站未切换。
- C18 大文件索引。独立 PGVector 验证 4,500 个合成文本块按 2,000、2,000、500 分批写入，提交后全部可读。原失败项累计 175 项通过定点复验，965 项仍无通过记录。
- 主站与隔离站已部署 `05622a00`，桌面 1440 与窄屏 377 像素各核对五个页面，期间没有页面错误或 API 5xx。
- Android 14 模拟器的 Chrome 已验证系统键盘、输入和发送控件可用、三页 PDF 滑到末页、本机下载并核对 SHA-256，以及从桌面图标一键打开工作台。荣耀浏览器、微信和 iOS 的新版实机仍待验。

### 2026-11-26 第二至第五天验收续跑

- 混合提问。财务部经理在同一轮得到 2,200 元和另一题的访问限制，正文和历史均保留计算结果，销售部私有资料没有成为引用。指定可见制度能答出合成凭证代号，单问无权制度会拒绝；图表批准后撤权显示“执行失败”，确认记录一致，无图表残留。改动 `24c8dcc4`，隔离站已实际撤回重建并复现旧行为，再装回复验。
- 图表与 PDF。独立容器生成单分类、长中文标签、负值和零值、空数据、宽表、多页六份合成 PDF，共八页逐页查看。桌面 1440 和模拟手机 377 像素可预览、缩放、滚到末页和下载，下载字节一致。上述样本的链路、数据、内容、呈现均通过。荣耀、微信、iOS 的新版实机仍未验。
- 检索与队列回归。浏览器覆盖正常命中、查无匹配、跨部门保密及真 psycopg 连接拒绝。故障原先同时说查无资料和检索故障，`7828554f` 改为说明暂不可用并提示重试，真实故障和恢复后命中均已复验。三个重叠报告请求分别获得 1、2、3 的排位，取消第 3 项后其余两项到达待确认。真实执行器被杀后，同一请求第二次领取恢复到确认，验收仅把该合成请求的现有租约缩短至 8 秒。R158 历史名单与原运行记录未齐，以上覆盖到本轮具名行为。
- 客机离线安装。独立 Ubuntu 24.04.5 的空 Docker 环境无公网路由，`797bf7dd` 从离线包部署全栈，迁移 23 项。CPU 小模型实际推理，嵌入为 768 维。合成 CSV 算出 2,200、制度原文交出依据、两页 PDF 可下载，匿名下载 401。Windows 端以 1440 和 377 像素读到末页并下载原字节。已生成正式恢复点，备份前后的会话、计算、数据文件及 PDF 一致。证据见本机 `output/closeout-20261125/`。
- 最终版本。离线包和本机主站的产品提交均为 `7828554f`。客机离线升级和独立 Compose 恢复后，原会话、三条计算、CSV 版本与内容及两页 PDF 一致，匿名下载 401，恢复队列为空。Windows 浏览器下载字节一致。本机主站曾因浏览器加载超时切回旧镜像，复核令牌与服务端账户响应后重装，五个页面在两种视口通过，三个应用服务的 128 个 Python 源文件各自与检出一致。验收临时主站账号已移除。
- C17 排队与确认。隔离站合成 8 账号同时提交，均可在约 22 至 39 秒看到待确认。历史会话恢复确认入口，报告措辞不再被误判成字段。8 份 PDF 金额、来源、逐页呈现与跨部门下载限制已核对。链路仍不通过，1 份 PDF 已登记且可下载，原对话与待办却仍显示失败或待确认。下一次仅定点复现审批完成状态与成果登记不一致的场景。
- C17 定点续验。审计确认登记 PDF 后身份校验曾报存储不可用。隔离站同序故障注入验证了会话提示、已登记成果的访问控制和待办闭合。审批报错和超时只记一次失败审计。另有 6 份早期任务虽交出正确 PDF，执行审计仍带校验错误。隔离站从旧容器的同类任务续跑到更新容器，确认回执、账本与正确 PDF 一致。原 8 人样本保留未通过判定。
- C18 全量续跑保留了 10,270 项原结果，仅补跑 1,156 项。11,426 项中通过 10,186、失败 1,049、执行错误 91、跳过 100，回归未通过。并行执行中断涉及的响应保护测试文件已通过定点复验。本轮无全站通过结论。
- C18 总览定点。旧离线总览和告警趋势用例没有声明资料索引可读，命中现役 PGVector 的 503 分支。补齐离线夹具后总览 24 项通过，趋势与历史告警合跑 72 项通过、1 项契约历史账校验失败。生产索引不可用时的返回行为未改。
- 手机浏览器。377 像素模拟已核对六份报告。Android Chrome 系统级软键盘、预览和实际保存已准备好验收脚本，待官方模拟器和系统镜像校验完成后运行。荣耀、微信和 iOS 新版真机均待复验。

### 2026-11-25 第一天接入与取消、撤权验收

独立工作树接入协作者 `860df809`。`9745f45e` 修复空结果绕过复核、查询重试中断悬挂，以及检索摘录和依据交出前漏查。真 PG／PGVector 定点控制取消或变更部门，空结果计算分别以取消或权限变化结束，检索摘录和引用不交付。

真实桌面浏览器复现并修正两处确认状态问题。`ca04eb5d` 保留进行中确认操作的结果流，PDF 取消后确认卡收起，记录和审计均为取消。`46c1b247` 在通知浏览器撤权失败前关闭确认记录，避免稍后由工作线程写成用户取消。图表撤权时记录和审计均为失败，未登记的图表与取消的 PDF 均已清理，两次均能继续在原会话算得 2,200。真实检索中途撤权也已验，页面拒绝且无摘录和引用，恢复权限后原会话答出合成制度的 7 个工作日。

具名链路、数据和内容通过，PDF 取消的桌面呈现通过。图表撤权后页面提示无权限并恢复输入，图表步骤徽标仍写“结果未确认”，呈现待收尾。三笔代码已实际撤回、重建、重建服务并再装回，两个工具边界旧问题复现，装回后六个边界组合复验通过，7 份既有 PDF 下载哈希相同。隔离站使用无暂停探针镜像 `day1-authority-20261125`，三个服务各 128 个后端源文件与工作树一致。主站仍为原版本。证据见本机 `output/day1-20261125/`。

次日接续多题单独拒绝和明确选文档后的来源边界，补其余取消／撤权组合。前端整文件有一条“复用分析”旧用例失败，已在原基线复现，夹具未提供当前入口需要的计算编号。V1/V2 全套与 C18 未重跑，本轮无新整体通过数字。

### 2026-11-10 新业务组合离线包、升级与隔离恢复

组合工作树为 `codex/customer-delivery-integration`，合并业务分支与交付分支后的精确版本为 `d5d198797126d4da8a6e604529c36009a5344e18`。使用旧镜像 `enterprise-brain:delivery-724b8e0`／`enterprise-brain-frontend:delivery-724b8e0` 建立升级前源站，在禁用构建网络的条件下生成后端 `enterprise-brain:combo-d5d1987`（`sha256:5c078e5c855d96b2903f34515a685a5aadf1e4fc55f976f06b30b68e5c167f5d`）与前端 `enterprise-brain-frontend:combo-d5d1987`（`sha256:8bfe9b3d7be128edb29ce10eb9443dc171df8610a13d6f674a8fe8cb8a4b732c`）。容器内核对同时存在业务均值修复和交付工具；从源码完全离线重建因基础/依赖缓存缺失而失败，因此正式组合镜像以已验旧镜像为本地基座覆盖 `app`、`scripts`、`deploy`，不下载依赖。

真实源站链路：旧镜像登录、上传六行合成 CSV、计算 2,100、生成并下载两页 PDF，PDF 31,949 字节、SHA-256 `26d40c7c2dec4d0a7fa8a55cd87e8f109adc2d1db3254fdda8ba6a3b46bac916`。联合恢复点包含 161,205 字节 PostgreSQL dump、6 个 workspace 文件和 paired globals；随后正式执行 `orchestrate.py upgrade`，新组合 backend／worker／scheduler／frontend 全部健康，migrate 输出 `applied=0`（该组合没有新迁移）。升级后浏览器重新登录，2,100 答案、两条完成计算、会话和原 PDF 均可读取，PDF 重下载字节与 SHA-256 不变；新组合上另行完成二月状态均值 750／350，正文、计算记录和 PNG 图序列一致。

正式 `recovery.py restore` 在全新项目 `eb-combo-restore2-20261105`、独立数据库/文件卷和端口 18186／18187 完成，命令返回 `restore_complete`；源站与恢复站数据文件同为 173 字节、SHA-256 `978c49c0eb7d42430d5ac45981d342b62f81581f1e3bc2d9eb0cd4e58acb8d00`，会话、两条计算和历史 PDF 均恢复，PDF 字节哈希保持。恢复站 Redis `DBSIZE=0`、queue 键 0，未复制或重放源队列。匿名访问数据列表与历史 PDF 下载均为 401。两页 PDF 已实际渲染检查，封面和正文页内容、期间、筛选、明细、来源与页码可读。

镜像回滚另行演练：切回旧 backend/frontend 后服务健康，历史会话、计算和 PDF 仍可读且哈希不变；随后重新装回新组合。明确该演练只证明镜像切换，数据库回滚由上述独立恢复点证明。交付工具与主机检查定点 17 项通过。源站与正式恢复站的脱敏诊断均为 `overall=pass`，迁移清单 23 项、最新 0023。

正式离线包已生成到 `output/combo-delivery-d5d1987/`，版本固定为 `d5d1987`。`images.tar` 为 7,330,315,776 字节、SHA-256 `3a442772eb8ee16198aa0cf2c32388f9a48644d387f5e7b955b4d5cc3cd32b5d`，包含新后端、新前端、PGVector、Redis 和 Ollama；模型归档 6,825,162,240 字节、哈希 `ab17d29b268f12cdfb093813740a6571bf7195ca83e8e9387ee330100d1cf96e`，交付支持文件 55,056 字节、哈希 `f1657b001060d4e1e587c8c3e6635bdb2f6dad4bef330f2e0fef5440fed14eaf`。`bundle-manifest.json` 已记录准确镜像 ID、平台、迁移与依赖锁摘要及许可限制，字节核验为 true。

本条链路、数据、内容、呈现在本机 Windows Docker Desktop 的独立源站／恢复站通过。**尚未验证**：把该新 `images.tar` 导入另一台干净 Docker daemon 并从零安装；客户 Linux 主机安装；真实企业 SSO、真实员工资料、生产规模并发和真实手机。模型与 Redis 许可仍需法务确认。证据位于 `output/combo-recovery/`、`output/recovery-before-upgrade/`、`output/combo-delivery-d5d1987/`，均属于本机私有验收材料，未提交、未推送。

### 2026-11-04 业务接手：取消、权限与均值图收口

接管工作树为 `codex/business-takeover-20261104`，基于主线交接 `1657590`，先审查并保留候选 `d739a8f`，最终产品补丁为 `e7094a736eb60425403ed8bf89db43fc738f6968`。该提交新增分析、查询和检索返回后的当前身份复核，取消仍落 `task_cancelled`、撤权落 `permission_denied`；另修复已批准动作取消后服务端账已 `abandoned`、页面却保留旧确认卡并恢复不了输入的问题。实际隔离栈为 Windows 11 + Edge、现有交付镜像加本次 `app/**` 只读挂载、真实 PostgreSQL／PGVector、Redis 和本地 Ollama，远端回退关闭；未使用第二套业务实现，也未操作主站或共享数据。

均值图缺陷已真复现并修复：二月经筛选后的四行数据此前答案分组虽为 750／350，但 `_analyze_data` 的 `chart_series` 仍是 1500／700。修复后普通均值问句从同一授权、筛选后的 DataFrame 使用 `.mean()`，正文、计算记录、图序列均写 750／350，并显式记录 `operation=MEAN`；求和问句维持原 `.sum()`。真实浏览器中上传受控八行合成 CSV、提问二月按状态均值并要求柱图、确认执行后，页面与两条真实计算记录均为已批准 750、已支付 350；从页面下载的 PNG 为 34,806 字节、SHA-256 `3132b93d4fc6662cd36c6a635ce98021dd6b4bd6d5ed0db7640fdadf042fbb8e`，实际查看标题、单位、坐标轴、标签和柱值无裁切。链路由真实 API／队列／模型完成并观察，数据与计算记录一致，内容数值正确，呈现合格。

同一会话真实生成含图 PDF，经确认后从页面“下载报告”取得 `经营分析简报-20261104-4d5a9c.pdf`，69,926 字节，SHA-256 `18725df6e7ba4962de376940d1fbbaf4646b0fee97e58c5dde5a887cc2bfa59f`。PDF 共两页：第一页期间、筛选、四行明细、550 总均值及 750／350 分组均值正确；第二页嵌入同源柱图，单位、标签和 1／2、2／2 页码清晰。两页均渲染查看，未见裁切、异常换页或错误数值；第二页只放一张图、留白较多，属于可读但可继续优化的呈现项。证据在本机 `output/mean-chart-browser/`、`output/mean-report-browser/`。

回滚已按提交实际演练：`git revert --no-commit e7094a7` 后重建 backend／worker／scheduler，真实 Edge 图恢复为 1500／700，真实 PG 计算记录也恢复为 1500／700；随后装回同一提交并 recreate，容器内源码再次包含均值分支，定点测试通过，既有 PDF 重下载字节与 SHA-256 不变。该结果同时说明页面可信正文由独立的复核事实生成，不能拿正文正确掩盖旧图与计算账错误。真实报告取消、无新增孤儿文件、下一问 2700、图表生成后改部门拒绝登记等前序场景保留在 `output/boundary-browser/report-cancel.json`、`chart-department.json` 及截图中。本轮活跃合成 CSV、图表、PDF 已通过产品删除入口清理，审计、计算和会话历史保留；未删除其他资料或共享环境内容。

定点检查：当前身份边界 3 项、真实渲染／PG 清理 4 项（前序）、均值相关 26 项通过／1 项既有跳过；最终装回后再跑均值 2 项通过，前端“服务端已 abandoned”用例通过。按业主 2026-11-04 指令，72 小时观察不再执行，原未完成窗口标为“按业主要求取消”，不以短跑替代。历史 C18 未重跑全仓；本次只跑索引中的三组候选，R456 与 R218 所在组通过，R158 的 16 项因退役 Chroma 夹具仍把 PG 钉到 `127.0.0.1:1`、现有 PGVector 真读腿拒绝连接而失败。该失败是旧测试夹具与现役向量库不匹配，没有证据表明是新的用户产品失败，仍计入“测试覆盖未完成”，不虚报 C18 通过。

未验边界：真实 Android／iPhone（含荣耀、微信、iOS）安装与操作、另一局域网设备、客户干净 Linux 主机安装、企业 SSO、真实员工与业务资料试用、生产规模并发、新组合的完整升级／备份隔离恢复及新组合 72 小时。它们分别缺设备、客户环境或业主已取消长跑，不能由 Edge 窄屏、组件测试或旧固定基线交付证据代替。交付分支 `codex/customer-delivery` 的 `33cc172` 与离线工具结果保留，但它和本业务补丁仍是两个版本，不能相互证明组合完成。

### 2026-11-04 转交协作者

业主要求接手本会话剩余任务，入口与可转发提示词见[接手文档](handoff/2026-11-04-takeover/README.md)。本会话暂停该批开发；原交付工作保留，协作者可接续业务写集，旧禁止改app/frontend的分工由本次交接替代。主线产品3537a472已具名验收；7875c7b2仅作为另一分支候选提交，未并入主线。上次真实PDF生成后取消返回cancelled:true，但等待输入框恢复超时，文件清理、下一问、chart-department及候选真实回滚未验完，不宣布修复完成。11-04只读核对Docker daemon不可达，未启动服务或重跑测试；部署记录为最后已知状态。未完成行为与接手顺序见交接子页，状态仍在本表收口。

### 2026-10-30 复杂多问题与含图报告真链路收尾

真实浏览器发现两处CPU直调未覆盖的缺陷：明确的“分组中位数乘3”被模型改成离线提示／错误列；“两题合成含图PDF”先派独立图表，误把两期间一起筛选而失败。b061767c为整句无歧义、精确实际列名的聚合编译受限表达式，仍走原沙箱、权限行筛和计算留痕；筛选、编译及记录使用同一任务问题，模型改写不能替换指标。仅支持现役已筛选的单月或完整日区间及一个数值列，不宣称通用派生公式、单日或月区间已解决；其他问法继续原受限查询流程。全缺失求和不补零，重叠列名有多个解释不擅选。

3537a472使多题报告内配图走现有导出确认，保留用户另要独立图件的请求；复杂查询与普通均值分别从本题复核结果绘图，不漏掉普通题、不串用别题。实际产物检查又修掉重复标题、图集中末尾和孤立来源尾页。合成数据下，一月按状态中位数乘3为1350／450，二月均值750／350；同一真实会话问答、实际确认后合并PDF两页两图，分题两份各一页一图，四页已逐页查看。1440／377px预览、末页滚动、下载字节及无JS错误通过；这条具名任务链路／数据／内容／呈现通过，窄屏不代替实机。两笔代码均实际revert、重建recreate后复跑，旧问答失败可重现，恢复后正确；回滚前六份既有报告字节不变。主站和验收站已部署mixed-report-20261030c，六个应用服务128个源码与构建树一致，主站登录、数据入口和手册在1440／377px通过。证据output/multichart-live-20261029，失败及中间PDF留底；未重跑C18全仓，未push。

本机接着处理：真实绘图／PDF生成后取消或改部门，虽未登记新成果，但各残留一份未登记文件；已保存boundary-before.json，修复与后续数据／检索内部权限检查仍在推进。本轮合成账号／资料暂保留供此边界续验，不把未完成项写成通过。

### 2026-10-29 第5项接续：四人请求与真实缺陷修复

四个合成经理账号同时请求按月汇总金额，首次均被“这份数据中金额”误判字段而拒绝，失败原样保留。e0853365修复来源指代语、选列传递及精确列名优先级；不把不存在的预算金额换成普通金额。复验四人分别35／350／3500／35000，三人页面可见排队，约57秒全部完成，刷新四个历史均恢复；真实PG计算与版本一致，四次本地模型调用，其他账号读取计算403、会话隐藏为404，未串结果。额外利润列没有进入金额汇总，但授权原始明细仍保留。另去掉短分析导出的独立空封面，新PDF一页保留35、30／5分组、明细及来源，实际确认、预览下载和逐页检查通过。上述具名任务链路／数据／内容／呈现通过，只证明本机四人抽样，不代表容量承诺、长时满载、真实手机或C18整体完成。

修复已实际revert、重建recreate，旧版原句失败可重现，装回同句35通过，既有PDF字节不变。主站及验收站现为source-reference-20261029a，六个服务各128个源码一致；主站登录、指标入口及1440/377px页面通过。本轮四个账号、活跃数据／成果及凭据已清理，审计、计算、版本历史保留；证据output/concurrency-20261029。C18另补无有效密级管理员拒绝和关闭页面后任务保留两项组件回归；第一次沿用旧参数名收集失败0项，按当前名补验通过，记录分别在20261029-194650-b486af与20261029-214057-31b09f，未重跑旧通过组。Luna复核剩余历史缓存，没有确认新的产品失败；53项无唯一映射仍为历史未知，未据此宣称全仓通过，未push。

### 2026-10-29 新版复算保留指标口径

“按这次条件再分析”现在核对原计算及当前资料权限、同一数据集身份和完整口径快照，保留原公式与筛选；普通分析仍按普通分析准备。准备后口径再变更，发送会被拒绝，问题保留在输入框；停用、不支持公式及字段／单位列变化不会降级成普通合计。用户仍须检查问题并发送，制度文档重新选择。

本机主站和验收站已部署ca987c2对应镜像metric-reuse-20261029a。独立合成账号下，旧版均值40，新版三次浏览器抽样均为400、月份200/600、缺失1；两次同题及一次同义问法保持定义与版本，旧计算不变。实际确认后PDF一页逐页查看，377px预览及浏览器下载字节通过；同部门非属主可看源表、复用私有计算403，口径停用／原地改公式／不支持公式与单位字段变化均按预期拒绝。代码已真实revert、重建recreate复现旧入口清空指标，装回恢复，既有PDF字节不变。主站真实登录、指标入口、新手册及1440/377px无溢出通过；源码哈希一致。本条具名任务链路／数据／内容／呈现通过，窄屏不代替手机实机；未重跑全仓、未更新V1/V2整体分母、未push。证据为output/metric-reuse-20261029；本轮合成账号、活跃资料和成果已清理，定义退役，审计、计算及版本历史保留。

10-29接续C18：20261029-193816-438e4d仅补默认本地管理员登录、甘特图／思维导图受控成果链接、无部门管理员检索范围四个现存历史候选，逐项通过，源码与HEAD未变。夹具使用内存身份、替代绘图和检索，结果仅为组件契约回归，不证明实际图表呈现、真实检索或C18整体合格。R456单帧形状候选复核为离线构造旧行为，未拿它替代真流式质量，也未重跑已具名通过的PG资料版本组。原缓存无唯一映射的53项保留历史未知，不能报作当前53个失败。

### 2026-10-28 并行职责更新：替代早上全量交接

业主要求双方双向独立推进，任一方进度不得成为另一方的开发前提。协作者现负责完整交付工作包及部署/重启/恢复/长期运行验证；此前只给预检，以及把业务前端交给协作者的两种划分均被本次安排替代。任务与写集见[新版协作者提示词](handoff/2026-10-28-collaborator/README.md)。早上全量接手的分派不再执行，历史结果继续保留。

| 负责人 | 当前分工 | 写集与环境边界 |
| --- | --- | --- |
| 本会话主控 | 七项中的1—4业务前后端、5业务回归/模型并发与后续7资料接入/复杂解析 | 独占app、frontend、migrations、根Dockerfile/Compose、核心业务测试；保持完成业务闭环所需前后端均在本会话，不依赖协作者新增API/工具 |
| 协作者 | 七项中的6完整交付及5部署、重启、恢复相关验证 | 独立分支/机器环境/资料；负责预检、离线包、安装升级回滚、备份隔离恢复、诊断、72小时脚本与说明；写scripts/delivery、deploy/delivery及约定既有交付脚本/对应测试，不改主控业务文件 |

双方各从固定910d7a1及自身交付快照推进，不互相追逐HEAD、不共享模型/GPU/数据库/卷/部署端口；协作者使用基线已有能力及自己的合成资料完成演练，不等主控新业务。目标环境缺失时先完成工具/脚本、记录未验并继续独立事项；越界问题列清影响，不用替身冒充验收。最终集成另列受影响验证；旧快照的72小时不能覆盖新组合，也不因主控开发提交自动重启协作者长跑。双方结果仍在本表收口，提交准确SHA与限定结果，未授予操作主控现有VM/Cloudisk或共享资源的权限。这里是职责安排，不是任何功能已验收。

详见[企业使用体验完善与历史测试收尾计划](superpowers/plans/2026-10-25-enterprise-readiness-and-regression.md)。用户已要求按计划继续。2026-10-28当前授权：继续真模型多期间制度核验、运行中停用／取消及执行器与整机故障恢复，可使用本地GPU；不关闭用户其他程序。业主允许暂停现有VM内Cloudisk、扩容后在该VM演练，保留数据与配置。覆盖原C01—C22、C18具名旧失败、多问题回答、账号恢复/停用、结构化分析范围、资料更新与重复分析建议，以及真人试用和新机交付；计划解释批次与依赖，本表保留唯一状态。

### 2026-10-28 本机业务批次：指标口径进入实际计算

员工在“经营数据”选择适用的已核对指标，进入智能助手后按该公式计算；答案、图表、计算记录和确认后的PDF保存定义快照、原始公式及数据版本。支持求和、均值、计数和目录等值筛选；权限行筛先执行。口径原地修改、停用、不适用文件、单位冲突或不支持的运算会拒绝执行。刷新可恢复绑定及取消入口，HTTP拒绝不会消耗选择，取消后明确按普通分析继续。未新增指标管理平台或改变向量库。

本批在独立合成账号、PGVector、本地模型环境及1440/377px浏览器内，链路／数据／内容／呈现通过：排除作废后的均值40、月均值20/60、缺失1条；取消后普通合计1860。图表已实际打开，PDF经真实确认、预览和浏览器下载，原文及数据版本保留；含图两页及最终无图一页逐页查看。另修复旧报告原文遗留导致新统计问题误入导出确认的缺陷，保留指标和数据版本，清除上一轮导出状态。代码57ccbee／720e7a1均已真实revert、重建并recreate：旧功能缺口及旧误导出可重现，恢复后通过，既有PDF字节不变。本机主站与验收站已更新；主站真实登录、指标入口、新帮助及窄屏无溢出通过，服务源码哈希与本机代码一致。证据放在 output/enterprise-deep-research-20261028 的 metric-* 文件，不用测试数量替代功能完成。

本批不代表总体可信分析已完成：复杂派生公式、制度原文与口径的自动核对及跨表计算仍未完成。新版复用时保留指标已由上方10-29批次补齐，10-28当时入口按普通分析准备的限制保留为历史。当前浏览器窄屏验证不代替荣耀、微信或iOS新版实机验收。交付安装、升级、恢复与72小时验证仍按协作者独立工作包推进。

收尾：仅本轮合成账号、活跃数据和成果已清理，两个口径退役，审计／计算／版本历史保留；凭据文件已移除。主站新鲜度检查通过，未重跑全量回归，未把本批限定结果折算为V1/V2整体完成度。

### 2026-10-27 总体方案核对与下一步

10-28业主指定先做第1／2／3项：复杂多问题、取消与故障恢复、权限补验。已补分题制度/含图报告、取消与确认回执丢失后的核实、运行中身份变化出口与网关SSO密钥校验；下表区分CPU限定验收和真模型验收。企业暂无SSO对接系统，先完善现有本地网关契约，资料与凭据不外发。

10-28真模型接续：隔离站本地qwen3.5:9b、PGVector、真实浏览器完成两期间制度核验：1月400元对应5个工作日，2月800元对应10个工作日；各题绑定独立制度文件、版本与索引版本。导出确认后误提示未选择报告份数已修；未注明单位的提示改为条件表述。合并PDF原有孤立尾页已修为两页，SHA另行完整列示；两页逐页查看，1440/377px预览末页可达、下载字节一致。证据：output/enterprise-readiness-20261025/live-policy-*.json、PDF及PNG。上述合成任务链路／数据／内容／呈现通过，不外推其他材料。

运行中停用在未结束模型跨度与GPU活动同时存在时触发，旧JWT401，流明确失败，会话仅用户问题且无新增成果，恢复后新登录200。真实浏览器取消发现节点内多轮仍继续执行、阻塞下一问，现补模型调用入口／返回、流式回调与工具入口检查；取消后同会话下一问已真实完成。证据为live-inflight-result.json、修复前阶段账及截图；限定具名场景通过。定点组最终96项通过；余下一项仅修正既有用例对幂等重复状态写入的计数假设后单独通过；拒绝替身已按真实update_state(as_node=...)与“已拒绝”语义更新。未重跑整组或全仓，不冒充C18完成。

VM已由2GB／40GB扩为4GB／80GB，根分区可用空间约40GB（导入镜像前）；Cloudisk六容器已重新启动并恢复原重启策略，但Consul仍因离线超过168小时拒绝加入，不能宣称Cloudisk业务恢复正常；该错误在01:37:08 UTC已出现，早于01:45:48 UTC的暂停准备记录，属演练前已有故障。Cloudisk数据未删除、配置未修改。独立测试栈已停止、数据卷保留，临时模型代理已移除，既有Ollama未重启。模型由仅回环监听的SSH隧道调用本机GPU，无远程供应商。执行器在GPU64%及未结束模型跨度时强制终止后，同一请求默认租约到期自动换新租约，attempts由1变2并恢复到确认；其后的查询沙箱拒绝str.startswith/slice，已补代码生成所需的真实白名单契约，并按实际filter_note说明已应用筛选，保留安全限制。另发明确的新报告任务按同一版本复算600/1200并下载，旧失败保留，不冒充原请求自动完成报告。VM在真实任务持有租约且处理中时硬断电并重启；同一请求到期后attempts由1变2，原会话、用户问题与队列回执保留，确认后生成一份PDF，原有PDF字节保持不变。两份一页报告逐页核对；Windows访问VM，1440/377px新浏览器预览、历史、末页与下载字节通过。上述限定恢复链路／数据／内容／呈现通过；未声称断电瞬间正在生成GPU token，也不能证明GPU宿主机断电恢复、全合一低内存部署或72小时稳定性。证据为vm-fault-run.json、vm-browser-preview-*.json、vm-pdf-quality.json及PDF、逐页图。

本机主站与隔离站均已部署enterprise-brain:live-final-20261028e、前端query-chart-20261028a，三类服务各127个Python源码与工作区一致，执行器入口及前端产物字节匹配。最终版真实浏览器两期间查询分别600/1200，377px完成态可继续提问，无横向溢出；主站首页／助手／资料／成果／帮助在1440与377px显示正常，首页另等数据加载后核对，页面无JS错误。只清理本批隔离站2个合成账号、2份制度、2份报告及6个会话，原合成数据与账号保留，审计历史保留；本地PDF/截图可复核。没有push，V1/V2整体分母、C18全仓、真实手机新增流程和真人业务材料仍未更新。

按A—F方案核对；下表区分已有具名验收和剩余行为，不把一个小组通过当作整批完成。

10-28交接：代码与多级手册整理至codex/data-file-catalog分支，接手说明和可转交提示词见[协作者交接](handoff/2026-10-28-collaborator/README.md)。随附脱敏的限定验收摘要、C18历史候选及逐次具名运行摘要；原始日志/截图/PDF、运行数据、凭据和镜像留本机，不上传公开仓库。手机桌面入口已接入登录页与“我的”菜单，真实手机安装/启动仍须补验；HTTP快捷方式不等于已验所有浏览器的独立应用安装。

10-28接续复杂查询绘图：仅使用本次导出按原题、原版本、当前权限复算的结果，保留顺序；标签缺失/重复、非有限数值、超过50项、标量或多列结果不自动作图，不拿输入合计代替。分题两份一页PDF及合并一份两页PDF通过真实PG计算/登记/下载，150/450与350/1050对应各题，四页逐页查看；1440/377px预览、末页滚动、下载字节一致和新增帮助入口通过。旧镜像隔离对照可复现同题含图导出拒绝；新版交付成功，未动主站。Luna只读指出共享结果袋串题风险，已按精确问题筛选新复算记录并在图题显示问题；复杂查询不再借用同会话旧图，未绑定的原图会明确拒绝。查询单位按本题运算解释，不自动继承输入单位；多题跨月需写完整起止日期。证据为同一产物目录内query-chart-*.json、PDF、逐页PNG和日志。链路/数据/内容/呈现只在上述合成CPU场景通过；33项定点检查不能代表C18或真模型通过。本轮新增活跃报告已清理，原合成资料和历史计算保留供续验；未调用GPU，未push。

10-28本批限定证据：`output/enterprise-readiness-20261025` 内的 `b2-multichart-cpu.json`、`b2-chart-preview-1440.json`、`b2-chart-preview-377.json`、`b1-sso-scope-cpu.json`、`b1-identity-outage-cpu.json`、`b3-processing-lost-response.json`、`b3-hitl-lost-response.json`、`b3-hitl-no-retry.json`、`b3-eight-users-restart.json`。PDF两页实际查看；取消与待办页截图也已查看并修掉“已取消仍显示结果未知”的矛盾提示。确认/拒绝测试从合成的真实PG checkpoint续跑，不能代替完整模型问答；处理中取消由真实Redis消费/确认模拟执行阶段，未运行模型。8账号仅验证队列接入和API重启，不冒充8人模型容量或整机恢复。仅本轮新增合成账号、待办和产物已清理，原合成资料留供GPU续验；凭据留在仓库外私有目录。后端身份/来源组、前端取消/待办组及拒绝不重试定点检查分别通过，不合计为C18或V1/V2整体通过。链路/数据/内容/呈现只在上述具名CPU场景通过；模型相关项仍未验。主站未晋级，未push。

| 方案项 | 已有具名结果 | 仍需完成 | 当前依赖 |
|---|---|---|---|
| A1—A3 旧失败与续跑 | 原日志、源码指纹、逐项落盘与缓存映射已保留；目录、上传、版本等定点补验 | 其余现存用户可见旧失败逐项归因；完整C18尚无新总结果 | 无GPU小组继续；全仓另选资源窗口 |
| B1 权限一致 | 六身份HTTP及五身份页面已有结果；网关密钥、真实PG按部门与密级、身份库故障保留重试已有结果；本轮真模型运行中停用、凭据失效及恢复新登录通过 | 其他角色／权限变更组合的真模型检索引用；企业身份提供方联调 | 授权材料／企业身份环境 |
| B2 多问题 | 原有统计/澄清/追问及CPU分题含图保留；真模型两期间制度核验、复杂中位数与均值混合问答、实际确认及合并／分题含图PDF通过，见10-30限定结果 | 真实手机新增流程及其他材料组合；未覆盖的复杂公式不能外推 | 实机／授权材料 |
| B3 取消与恢复 | 回执丢失、8账号排队和API重启结果保留；本轮真模型取消后下一问、真实执行器崩溃自动重试、VM任务处理中断电恢复及已有成果字节保持通过 | 已进入同步工具内部的取消边界、更多并发模型吞吐、GPU宿主机整机故障 | 独立资源窗口；已执行动作不撤销 |
| B4 图表与手机 | 具名负值/空数据/长标签/宽表PDF与缩放、滚动、下载已看实际产物 | 其他报告/图型逐类质量；荣耀/微信本轮新增流程、iOS实机 | 实机与授权材料 |
| C1 账号恢复 | 管理员重置、旧凭据失效、首次改密、实际审计、隔离联合恢复后登录通过 | 本批限定功能无已知代码缺口；企业真实使用反馈另验 | 真人 |
| C2 停用恢复 | 登录/旧下载/排队/待确认/最后管理员保护已验；本轮真模型推理中停用、停止交付、恢复新登录通过 | 其他运行阶段／身份变化组合、企业SSO | 身份环境／材料 |
| C3 分析范围 | 版本/期间/条件/单位/记录范围、历史及PDF在具名任务一致；10-30混合中位数／均值两题图表报告全链路限定通过 | 其他材料与复杂公式的代表任务；不把当前单表问法外推为通用查询 | 授权材料／业务口径 |
| D1 资料更新/告警版本 | 新版本失败回退、旧成果保持、告警固定/跟随两策略已有验收 | 真实材料使用反馈；不重复开发固定版本 | 真人 |
| D2 重复分析 | 新版本重新计算、独立任务、缺字段/单位字段变化拒绝已验 | 同名字段隐式换单位仍须人核对；不承诺自动推断/团队共享/定时 | 明示限制，无新功能承诺 |
| E1—E2 部署与复验 | 备份、隔离旧镜像对照结果保留；本轮真模型具名任务、VM安装与故障恢复、新版主站部署及电脑／377px页面通过 | 最新组合回滚、其他代表业务任务、更大并发、受影响流程实机；独立GPU宿主机故障未验 | 目标规模／实机／独立设备 |
| E3 产品回归 | 具名组持续落盘，不重跑已完成组 | C18剩余归因及获准空闲窗口完整汇总 | 资源窗口 |
| F1 真人试用 | 使用者手册与任务入口已有 | 真实员工/负责人/管理人员、批准的真实资料及反馈 | 真人 |
| F2 新机/局域网 | 现有VM独立新数据卷安装、执行器/整机恢复及Windows浏览器访问已验 | 干净操作系统交付、目标机器本地模型准备及真实手机/其他设备访问未验 | 独立交付环境与实机 |
| F3 恢复/72小时 | 本机隔离联合恢复110文件、9图表、账号/历史/计算/PDF及电脑窄屏通过；本轮VM处理中断电后同请求/回执/成果恢复通过 | 新机完整备份恢复、GPU宿主机故障及72小时持续运行 | F2及稳定版本 |

本次继续推进：B1补六身份API与五身份浏览器；B3补无执行器独立Redis的排队取消/断网返回；A2补资料版本真PG用例。B1首次断言错误要求“改部门后旧JWT必须401”，实查当前设计是每请求现取账号并应用新范围；旧JWT返回过滤后的列表与受限资源403，恢复/降级/重新登录均复验通过，没有为迁就测试改产品策略。资料版本旧夹具删除父表在先，清理失败污染后续版本数；改先删子表并用独立版本文件后4项真PG通过，旧版本字节仍保留。

以上新增证据在 `output/enterprise-readiness-20261025` 的 `b1-permission-matrix.json`、`b1-current-scope-final.log`、`b1-permission-browser.json`、`b3-queue-browser.json`、`dataset-pg-acceptance.log`。B1二级材料通过真实PG登记/目录与本地渲染PDF创建，未调用上传索引或AI生成，不能拿它证明上传与引用；B3只证明浏览器保有本地缓存时的恢复，不冒充新浏览器/新设备或运行中模型恢复。原计划复核JSON为辅助索引，本表仍是唯一工作队列。

2026-10-27接续：复杂题追问保留其他题、原版本及逗号后的部门／门槛／状态条件；仅改期间或状态不要求重写整题，无法拆清先澄清。复杂统计报告核对同用户／会话／请求／题目／版本的真实查询记录，并在当前权限下以原表达式经既有沙箱复算，正文不再被全表汇总覆盖。隔离站曾实际完成400／1800／600三题、合并两页与逐题三份各一页PDF，全部逐页核对；后续版本补修重复SHA和查询失败仍显示成功。最新版真模型复跑因超时未通过，不能沿用先前成功冒充最新版验收。禁止模型调用的真实PG组件复验已复算三题并下载三份PDF，每份只列一次SHA；这不是新一轮模型／浏览器问答验收。

历史部署快照（10-28本轮最终验收前，已由本页顶部最新部署取代）：主站后端仍为multi-task-20261026g、前端multi-task-20261026a；隔离站后端为query-chart-20261028c、前端为query-chart-20261028a。隔离站三服务各127个Python源码规范化哈希与工作区一致，另核对执行器入口。用户暂不能腾GPU，复杂问答最终模型复验、撤回与主站晋级继续待窗；不重复执行旧长回归。

10-28接续B3：独立进程登记会话时，原服务因缓存未刷新返回列表缺失／详情404；改为按归属文件变化刷新，并复用现有文件锁保护跨进程写入。四个真实进程的24条登记均保留，异主读取均拒绝；电脑与377px全新浏览器实际取回正文，未用侧栏标题代替正文断言。隔离站已实际撤回旧镜像复现404，再装回修复镜像返回200。

新浏览器恢复排队也曾实测失败：数据库只有问题正文，回执只在原浏览器。现将真实队列回执写入该问题的准确消息行，新浏览器沿用既有状态查询／取消；已有助手答案时不增加一条假答案。无执行器、模型端点断开的独立Redis／真实PG临时站，在1440／377px通过新浏览器取回排队、取消、刷新保持取消；窄屏取消按钮可见可点，已看截图。临时队列、服务及本轮合成会话已清理。仅10-28后登记回执的任务可自动恢复；旧任务未补造回执，不冒充历史任务全部可恢复。链路／回执数据／状态内容／上述浏览器呈现通过；模型执行与实机未验。

证据：session-registry-process.json、session-registry-rollback.json、session-registry-browser.json、b3-fresh-red.log、b3-fresh-browser.json、b3-fresh-browser-visual.json、queue-history-backend-final.log、queue-history-storage-final.log、queue-history-frontend-final.log。旧退出夹具改为等待真实的异步账号核验入口；旧“档位所有者私有名”断言限定到实际档位所有者nodes，保留模型调用计数反证，不再把历史归属读取误判为档位调用。上述均不替代完整C18或新一轮真模型业务验收。VM于10-28再连SSH仍超时，未安装或清空虚拟机。

C11本批CPU限定检查：长中文标签密集柱图改横向，保留全部类别及数值；负值／非有限值／零总和饼图明确拒绝。12列宽表分组并重复表内行序，避免同名行错配；长图利用标题下剩余空间，避免只剩标题的第一页。图表／PDF／可信输入定点56项通过。真实隔离容器另生成长标签、正负值、宽表、空数据四份合成样本，四页逐页看过；1440px与377px软件渲染浏览器预览及下载字节一致，无页面错误。样本仅证明渲染／登记／预览／下载，未冒充模型自动选图或真实手机／企业业务验收。证据quality-matrix、quality-container-artifacts.json与quality-preview-*.json。 随后补齐PDF预览的放大／缩小／适宽：相对适宽100%至300%，放大后横向移动，工具栏与外层下载／关闭保持可见；377／1440实际浏览器的快速点击、换文件重置、两页末页滚动通过，图像已查看。证据pdf-zoom-multipage-final.log、pdf-zoom-*.png；四份样本及既有合并／逐题报告的预览和下载字节回归通过；最终c前端的操作手册在377／1440已读到缩放说明。

C18按原日志继续：artifacts／上传131项首次10失败、修夹具后剩1项，最后只补变动的3项通过，不把重叠结果相加。具名所有者仍须达到成果密级，匿名及跨部门上传拒绝；未放宽产品权限。目录／记忆／MCP组17项中目录2失败，目录改接一次性真实PG并补存储故障503，移除重复过期的迁移尾号断言，目录6项补验通过；其他15项沿用原组结果。评测报告API具名一项通过；第一次因写错nodeid未收集到用例，原日志保留、不计通过。源码指纹均落盘。剩余未知历史失败仍未证明清零，不宣布C18整体完成。 Luna只读盘点旧缓存159条，95条精确现存、11条能明确映射改名、53条无法映射；近似名称不当覆盖。盘点只关联到11条后续明确事件，未记录的普通定点日志可能另有覆盖，因此其余只能列未知，不能当148个现存失败。原始映射见c18-inventory.json。

交付CPU准备：旧模型下载脚本改为只有显式允许下载且提供端点才执行，导入与默认运行不联网，离线准备定点检查通过；未下载模型。恢复手册改按现役PGVector描述，2026-10-27一次性PG16真归档／兄弟库恢复及向量、权限字段、最近邻核对通过，容器已删除。随后发现并修复备份包自包含、遗漏static图表、恢复后修改时间变为当天三项问题；一次性环境联合恢复110个文件及数据库，校验和、两项库级设置、9份图表、原账号登录、资料列表、会话、计算、原PDF字节均核对通过，1440／377浏览器原PDF预览通过。临时服务已移除。此结果仅证本机隔离环境，不替代新VM安装、模型恢复、排队中任务恢复或72小时；VM上次连接不可达，未安装。证据backup-isolated-pg-final.log、restore-files-pg-proof.json与restore-browser.log。

2026-10-26最新部署：主站与隔离站后端multi-task-20261026g、前端multi-task-20261026a。本批继续B2/C3：多个问题未说明报告形式时，在派发与操作确认前询问合为一份还是每题一份；选择每题一份后，实际浏览器交付三份各一页PDF，分别为1月合计400元、2月合计800元、3月均值600元，各关联本题一条PG计算，正文不混入其他期间，三页逐页核对通过。“合成验收”文件名曾被误识别为合成报告指令，已隔离文件引用；份数与题数矛盾也先澄清。相同期间的不同统计问题可分别处理，复杂查询／多期间联合制度核验／每题含图的批量导出仍不承诺。重复调用不重复登记逐题文件，第二份写入故障会撤下本轮新生成的部分文件，不删除本次尝试前的成果。

指定题追问实际将第二题改为4月均值800元，第一题400元、第三题均值600元和原资料版本保留；不存在的题号或不完整条件先要求说明。混合任务实际同时选合成制度与经营表，制度题答出5个工作日并引原文，统计题为400元，原因题明确证据不足、不把贡献当确定原因。点击“生成本次报告”再确认后取得两页PDF，逐页检查原文、数字与限制，登记关联一条数据计算及制度原版本／索引。导出原文中的制度文字曾误触新核验，把“非空记录”当指标，已改为沿用原任务范围。377px页面与本批PDF预览／末页滚动／下载通过，下载字节与本地核对文件相同；真实荣耀／微信／iOS本轮变更仍未实机复验。

管理写操作曾在等待同步数据库时冻结其他请求，改用FastAPI的同步路由线程池执行，保留原权限、密码算法、事务和审计。真实隔离PG／HTTP锁等待用例通过；真实容器合成账号写等待约4.015秒时，独立健康请求约0.031秒完成，创建合成账号约0.734秒。此前首次管理写超过20秒本轮未复现，不将其单独根因写成已确认；新进程9326条审计首读约0.288秒，不能据此归罪审计。实现参考[FastAPI并发说明](https://fastapi.tiangolo.com/async/)与[官方项目的用户路由](https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/api/routes/users.py)，Luna只读排查与检索，总控复验。

本批另修来源撤下后管理员不能清理失效成果：仍校验成果的当前删除权限并记录实际删除审计，读取／下载继续拒绝；真实PG／HTTP非属主拒绝、管理员清理通过，隔离站实际旧版撤回403、装回删除200，删除后404。多问题功能也实际撤回旧版重现提前出现操作确认、装回后先澄清，既有三份逐题PDF字节保持。相关后端组92项、其后路由45项及账号／清理8项分别通过，存在重叠不合计，不冒充C18或V1/V2整体通过。两站三类服务各127个源码与工作区相同，入口及初始JS/CSS与本地构建相同；主站原42行任务、只准备草稿不执行、新版帮助与版本更新入口复核。操作手册已补多问题、报告选择与指定题追问，1440/377宽度无溢出。仅清理本轮合成账号、两个辅助账号、CSV、制度与活跃成果，待确认0、活跃成果0，审计／版本历史保留；PG/Redis/Ollama未重启、未push。凭据在最后浏览器复核后移除。证据为output/enterprise-readiness-20261025内multi-task-*、account-responsiveness-*、artifact-cleanup-*、PDF与截图；合成验收不代表真人业务验收。

2026-10-26单份合并报告批次基线：主站与隔离站后端multi-report-20261026e、前端mindmap-20261026c（当前版本见上段）。C3/B2补修“一次问三个独立期间的问题，合成一份PDF”：原来回答正确但确认导出后仍因“多段统计期间”失败；现在逐题通过现有授权计算重新核验，绑定同一资料版本，再合并报告。编号、不编号与从已完成分析点击“生成本次报告”三条真实浏览器路径均各交付一份两页PDF；合成数据的1月合计400元、2月合计800元、3月均值600元，逐题两条记录，三份报告各关联三条真实PG计算，没有以全表2400元代替逐题结果。六页均逐页看过；均值题先显示均值，保留原分析的限制说明，题目与明细不再跨页断开。链路／数据／内容／呈现仅在上述具名任务通过。

单份合并报告基线的当时边界（提前澄清缺口已由顶部批次修复）：须明确合为一份PDF；当时未说清报告份数会在确认后的执行阶段明确说明、不给不确定的文件，并非确认前澄清已做好。需另行查询计算的复杂子题、缺指标、要求图表但未产出图、多期间联合制度核验均不能冒充完整报告。定点相关组76项、后续布局20项及最终边界6项通过，存在重叠，不合计、不外推全仓或全部多问题。377px浏览器内两页可滚动、标题与下载按钮可见，实际下载字节与核对的PDF相同；本轮未重验真实荣耀、微信或iOS的系统保存。最终镜像已实际撤回旧版复现原导出失败、装回恢复，三份既有PDF字节未变。主站既有42行任务、仅准备草稿不执行、帮助与版本更新入口通过；两站各三类服务的127个源码均与工作区一致。仅重建本批后端服务，PG/Redis/Ollama未重启。自己的合成账号、CSV及8项活跃成果已清理，待确认0、活跃成果0，凭据文件移除，审计／版本历史保留。证据为output/enterprise-readiness-20261025内multi-report-*.json、逐次日志、PDF与截图；合成文件不代表真人业务验收，V1/V2整体分母未更新。

2026-10-26思维导图批次部署基线：主站与隔离站后端mindmap-20261026b、前端mindmap-20261026c（当前版本见上段）。真实思维导图失败确认容器缺dot程序，Dockerfile补Graphviz；原图表用例替换了绘图边界，不能证明镜像可出图。实际聊天指定中文根节点、两分支及四子节点，确认后生成PNG，逐项看图正确，成果预览/下载、聊天历史恢复、377px无溢出通过。另修明确“不需要查询资料或生成PDF”仍派分析/导出的错误；所给完整树且无所选资料时，只执行绘图，确认前不再自称已生成，确认后不追加PDF。早先合成任务多余导出已明确拒绝，最终任务无待确认动作。图表无文档引用时不再误导用户先上传制度；partial状态明确“部分结果待核对”，不与未知结果或待审批混同，不把它升级为执行成功。最后真实请求、流式结束与新浏览器历史均核对，原始PNG中文及七节点均已查看。

本轮上述思维导图限定链路/输入内容/呈现通过；通用图型、复杂输入、任意混合问答不因此达标。实际旧镜像撤回重现ExecutableNotFound、装回可生成；主站旧42行任务、准备草稿不执行、帮助、版本更新入口再验通过，三服务各127个源码与工作区一致，两站入口及初始JS/CSS与本地构建字节相同。后端上下文41项、前端相关61项及构建通过，不合并为全仓通过数。Luna整理缓存候选后，取消/恢复现存10个定点用例通过；真实Redis独立随机队列验证取消不派发、运行中取消丢弃结果、租约过期仅重投一次、旧执行者不能覆盖新结果，已删除自己的全部键；不外推整机崩溃、浏览器取消链路或满载容量。三次思维导图合成任务资源及新增复核账号均已清理，活跃成果/待确认均为0，凭据文件移除，保留审计历史；PG/Redis/Ollama未重启。证据为output/enterprise-readiness-20261025内mindmap-*.json、partial-status-*、queue-recovery-*、逐次日志及截图。当前V1/V2整体分母仍未更新。

2026-10-26接续C3/B2（部署基线unnumbered-20261026a，当前版本见上段）：不编号、以问号分开的明确期间统计不再整体拒绝；真实浏览器两问分别计算1月100元、2月200元，三问再独立得到3月均值300元，均核对真实PG计算记录的版本、单条筛选和数值，刷新可回看；未生成图表或报告。377px无横向溢出与页面错误，截图已实际查看；窄屏不代替实机。旧镜像实际撤回复现“多段统计期间”拒绝、装回可回看两个计算；主站旧42行任务、只准备草稿不执行、帮助及版本更新入口通过，三类服务各127个源码与工作区一致。限定链路/数据/内容/呈现通过，定点41项通过；不承诺任意混合问题、共享筛选、原因判断或报告组合，关键歧义仍要求明确。仅自己的合成账号、CSV与TXT已清理，活跃成果为0，审计/版本历史保留，凭据文件已移除。证据为output/enterprise-readiness-20261025内unnumbered-*.json、截图与日志，主站复验见alert-version-main-browser.json。Luna另从pytest缓存发现历史候选nodeid；它们不等于当前失败，接续按现存用例与日志核对，不据缓存宣布不通过或重跑全仓。

2026-10-26任务1/2本批限定验收已落地（部署基线alert-version-20261026l，当前版本见上段）：新规则默认固定所选版本，可显式跟随最新版；旧规则保持原策略。实际同一份资料更新后，固定规则保持v1合计2100元，跟随规则读取v2合计4200元；陈旧保存409且必须手动刷新。固定告警进入分析、确认和报告仍读v1，最终PDF两页逐页核对，六条明细、合计2100、均值350、元单位、版本和哈希一致。图表有真实刻度与数据，不能用早先纯色分页图片证明图表合格；该次错误判定已撤销。本地real-chart-example仅为合成排版样例，本轮业务链路另有alert-version-report.pdf及逐页图。

本批另修：告警附带的规则/日期不再成为新筛选或误触制度检索；告警趋势图使用实际计算序列，不由图表模型补写业务结论。独立巡检首次调用会初始化账号存储就绪检查，并按登记的版本目录读取；负责人停用时两条规则均明确未判断，恢复后持续检查且不重复触发。文件缺失不报恢复，有权属主仍能看见规则失败。原短附录、孤立尾行及折线图挤页已修，均用实际下载产物复验。确认与实际执行完成审计分开留存，不能以批准代替执行结果。

权限限定复验：同部门和异部门非属主均不能批准/读取私有会话、计算或本次私有成果，列表也不暴露成果；同部门经理能读授权源表，员工及异部门账号不能读二级资料的列表/预览/下载。新规则页面320/377/768/1440无横向溢出，主站既有42行任务恢复范围、准备新版草稿而不执行、帮助及更新入口均复核；三类服务各127个源码与工作区相同。隔离站实际撤回旧镜像后旧任务仍可读、版本策略入口消失，装回恢复；回退前必须停止/移除本批固定规则，旧代码不支持固定规则执行。本次仅清理自己的合成规则、账号、活跃数据与成果，审计/版本历史保留，清理后活跃测试资源均为0；未push、未重启PG/Redis/Ollama。证据均在output/enterprise-readiness-20261025的alert-version-*.json、日志和截图。

C18具名旧失败定点处理：R700已迁到真实隔离PGVector，10个CSV/XLSX上传/检索场景通过；R217预算与具名队列用例通过，退役Chroma写回用例因依赖退役而跳过，不计通过。新增及受影响后端最终组51项、独立告警趋势用例、路由上下文39项、前端114项与构建通过；这些是具名检查，不能合并为全仓通过数。上述固定版本任务的链路/数据/内容/呈现通过；新变更在真实手机上的操作、其他报告类型、未定位nodeid的C18失败、真人资料、安装恢复与72小时仍未验。V1/V2整体分母未更新。

本轮已修并部署本机主站（80）与隔离站（18080）：月份列/数字YYYYMM可按月计算；月内范围遇月度精度明确拒绝；不再把数字月份求和；“不要生成图或报告”不再误派导出，明确要求PDF简报仍进入确认。三题分别为2000/2450/2900；五题前四项独立正确，第五项缺预算字段明确未计算，未拿报销数替代。原镜像撤回复现旧问题、装回修复复验；377px无横向溢出，桌面真实拒绝后正文/步骤/决定账一致且无报告。主站42行合计1001096584与独立复算一致，backend/worker/scheduler各127个Python源码规范化哈希与工作区一致。证据：output/enterprise-readiness-20261025；合成任务，不能外推任意多问题或真人材料。

告警登记目录不可读现在明确未判断，不误报正常/恢复；隔离故障注入撤回500、装回明确结果，未触碰客户资料。旧告警测试已接真实独立PG，持续去重按数据集区分。链路/数据/内容/呈现仅上述具名场景通过；PDF质量组是自动检查，不能替代新报告逐页验收。使用帮助已随主站部署，手机“浏览目录”、电脑侧栏目录均可打开。

C18继续分组：output/c18-local-runs/20261025-163639-aa1313为报告/图表/上下文55项通过；20261025-170039-01a6d4在42项通过后被进度插件Windows文件锁错误打断，保留失败原日志；修复后仅补剩余组20261025-170331-e1a515，98项通过且源码指纹未变。最终业务组64项、前端39项及构建通过，日志在上述产物目录。脚本已逐项落盘、记录未提交源码指纹/依赖/命令，进程崩溃与文件锁不再冒充仍执行或打断测试。旧99%无完整失败汇总，C18全仓仍未验；不自动重跑。

C3本批限定通过：新分析从独立计算记录显示版本、期间、筛选、单位、行数，多问题分别展示；刷新仅恢复与已保存终答或本账号待确认任务严格对应的末轮标识，不猜历史轮次。跨部门及同部门非属主读取管理员的计算均被拒绝；无部门管理员改存数据部门，主站新任务42条可刷新回看，旧空范围记录未批量改写。新浏览器恢复待确认任务后仍可核对范围，实际决定回执不随待办消失；没有日期列时不推荐趋势分析。合成资料逐版更新后，旧任务批准导出明确拒绝并提示重新核查，新任务v4合计8400、6行、元，与独立复算、范围卡和下载PDF一致；旧v3成果仍按原版下载且字节不变。“不生成图表”得到无图PDF，重复单位与建议表跨页已修，最终3页逐页检查。定点后端53项、前端113项与构建通过，桌面/377px范围、回执及帮助已看；主站及隔离站均部署context-quality-20261025e，主站三容器各127个源码哈希一致。证据在上述产物目录的context-*.json、日志和逐页图片；2026-10-26接续只读复核源码一致，未重跑整组。链路/数据/内容/呈现仅本段具名场景通过。旧轮次与query_data缺失范围仍明确标缺，C3整项未完成；真实手机本轮变更、任意查询与全部报告类型未外推。

C1管理员恢复账号已在主站与隔离站通过：确认账号后设置临时密码，旧密码/JWT/下载凭据失效；员工登录和刷新均先改密，密码不一致不提交，改完重新登录，其他账号不受影响。独立PG与HTTP、身份版本/队列兼容73项，前端101项与构建通过；377px实际页面无横向溢出。重置、本人改密的实际成功审计分别留存；隔离站已演撤回/装回，0022为增量迁移，两站事前备份目录可读，非完整恢复演练。主站复验合成账号qa-recovery-16dabcaefa与临时成果已清理，没有重置原有账号。升级前不带身份版本的排队快照需重新发起；部署前实读队列与处理中均为0。证据account-browser-main.json、account-live-changed-main.json、account-audit.json等在上述产物目录。首个管理写请求冷启动审计超过20秒已观察到，超时后核对并清理了唯一合成账号，没有盲目重复写入；冷启动耗时仍需后续定位。

C2停用/恢复已部署主站与隔离站：管理员确认后名册显示实际状态；停用使旧JWT、短期下载链接失效并禁止密码登录，恢复后必须重新登录，旧凭据仍无效。两份在停用前进入真实Redis的任务分别在停用后、恢复后消费，均拒绝执行且无结果；隔离站真模型报告停在导出确认后，停用时旧凭据不能批准，恢复后仍待确认，最后明确拒绝并关闭。最后一个可用管理员的停用、删除、降角色及SSO改角色由同一道锁保护，独立PG并发验证至少保留一名。定点后端76项、前端103项与构建通过；两站真实浏览器、377px页面及状态成功审计已核对，链路/数据/内容/呈现仅本段具名场景通过。两站0023增量迁移前已备份用户表/序列/迁移账并核对目录可读，非整库恢复；隔离站完成旧镜像撤回、装回，主站三容器各127个源码哈希无差异，默认local镜像标签也已更新。临时账号、TXT成果及私有队列键已清理，未停用原有账号。证据为上述产物目录内status-browser-main.json、status-live-*.json、status-audit-*.json及截图。已下载到设备的文件与已经执行的动作不能撤回；实际企业SSO联调、运行中模型节点的中断时机未验，不将HTTP/队列结果外推到这些场景。

2026-10-26接续：主站与隔离站已部署query-version-20261026c。查询计算补存独立输入范围，界面明确输入行数/单位不等于查询输出；金额超过300的记录数由错误的6条修为3条，中位数乘2由错误的300修为真实查询计算700，要求PDF时沿用该次查询结果，未改成全表合计2100。最终查询报告2页实际打开并逐页检查。D1显式“更新版本”已落地：取消不上传，同内容不增版本，并发旧确认409要求刷新，上传人/部门/密级保持原值，异部门更新403；真实PG事务内登记、向量及版本发布任一失败均回退，故障注入503后旧版本/文件/向量/目录均未变化，旧镜像撤下可复现误报成功、装回通过。原报告在多次新版更新后仍逐字节相同。当前阈值提醒沿用现有“下次巡检跟随当前版”，页面及手册已明确；计划建议的固定版本提醒仍未实现，不能把此默认策略差异算作已完成。证据为上述目录内query-*.json、query-report-page-*.png、version-*.json及日志。D1最终布局补验377px取消无请求；320/377/768/1440的先前具名布局结果保留，不外推实机兼容。

D2“按这次条件再分析”已在隔离站query-reuse-20261026d通过正向浏览器验收：原v1中位数乘2为700，点击只准备新任务、不请求计算，发送绑定所核对v5版本，真实本地模型生成查询并计算3500，生成独立任务/计算，刷新能回看且无多余报告。原问题/期间保持，制度文档需重新选；旧计算缺字段时不猜。发送时旧版本409；新版将“金额（元）”改为“金额（万元）”后，复用明确拒绝、输入未覆盖且无计算请求；跨部门复用403，旧PDF字节保持。377px无横向溢出、无页面错误。随后在队列/处理中均为0时，隔离站实际撤回旧镜像，旧任务可读而无复用入口，装回恢复；主站已部署同一d镜像，三容器各127个源码与工作区无差异。主站既有42行任务能恢复范围，实际准备新版草稿但没有发送/计算；当前帮助、更新版本入口及377px均核对，无页面错误。定点后端版本入口38项、既有上下文/档位119项、前端最终30项通过，未跑全仓。证据reuse-browser.json、reuse-negative-browser.json、reuse-main-browser.json、reuse-rollback.log、live-sources.json及截图；临时账号、异部门账号、TXT/PDF和活跃合成数据已清理，审计/版本历史保留。本段具名场景链路/数据/内容/呈现通过，主站未重复生成合成报告。字段名未改但实际业务单位被隐式改变不能自动识别，用户仍须核对数据；不提供团队共享、定时执行或自动替换相对期间。

接续未完成：C3超出顶部具名任务的复杂查询／多期间联合制度核验／每题含图批量交付、其他混合条件及真实手机受影响路径；跨账号尚未覆盖组合；C18缺少完整nodeid的其余历史失败；真人试用、新机安装、完整恢复与72小时观察。报告份数提前澄清、简单统计逐题PDF、指定题追问及制度＋统计＋原因待核实的混合任务已在本表顶部限定验收；D1固定版本策略及R700具名旧失败也已处理，不能继续按旧段列作未实现。下面历史状态按日期阅读，未因本批修复整体升级V1/V2分母。

2026-10-14 密级列表排版补修：前次只验三级单条，漏掉二级长列表压缩。现场59条二级数据的三行内容约59px、条目被flex压为32px，全部越界；DataPanel条目禁止收缩、密级范围允许换行后，条目约78px，59条内容越界0。前端重建部署，实际截图与几何检查在output/file-classification-20261014/layout-fixed.jpg和layout-result.json；无数据及权限改动。

2026-10-14 资料中心密级修复：上传设置与已有文件筛选分别标注；知识库密级筛选的数量、列表及空态对应，经营数据可选择新上传密级并显示文件等级/部门范围、按密级筛选。沿用数据默认2级、不批量改旧资料。具名三级合成CSV在数据登记与PG知识目录均为3级，销售预览403、管理员200、非法等级400；页面三级文档1/179、数据1/60已实际检查。权限决策未改；旧认证/Chroma替身用例仍存在失败，不宣称全量回归通过。证据output/file-classification-20261014。

本笔实际撤下与装回通过：旧镜像没有知识库列表筛选及数据上传密级，最终镜像装回后恢复；四项验收在具名三级CSV与列表筛选场景通过，历史资料权限未改。运行三类容器各127个源码文件与当前工作区一致，前端最终构建已部署；未提交混合工作区、未push。

2026-10-14 四批改进限定验收：联合制度核查保留第一批通过范围；销量阈值提醒可核对原版本、期间、单位、贡献和明细，持续去重、更新恢复、人工关闭、再次触发及分析成果回链已验。确认/拒绝/取消/网络失败、权限撤销续跑与真实执行审计分别核对；关闭浏览器后成果、终答和审计仍留存。非费用分析不合计毛利率与编号；含图PDF及再生成血缘通过逐页核对。390px导航重叠已修，多级操作手册19页链接完整。五方向与四项验收见[本轮执行结果](enterprise-brain-controller-prompt.md)，证据在output/remaining-batches-20261014；仅具名合成任务，不更新V1/V2整体质量分母。下面“收敛计划”仍保留其他会话制定的交付目标，未因此承诺真人、新机器或72小时验收。

2026-10-14 第一批联合核查：财务经理选一份经营表和制度，得到授权范围内120+80=200、2条记录，明确未标注单位与缺失材料；追问、确认导出、下载、成果返回及新浏览器恢复所选资料通过。桌面链路／数据／内容／呈现通过，同题两次与同义一次，三份PDF共9页逐页核对。CSV及Excel各工作表预览复用行权限，销售账号不能访问财务预览、报告正文/下载及计算记录，管理员可访问；数据版本、制度依据、计算与完成审计可回查。制度更新后原任务拒绝静默换版，旧报告仍标生成版本。已实际撤下与装回修复镜像复现/消除预览泄露；证据为output/joint-review-20261014。只覆盖本轮合成任务，不更新V1/V2分母；告警升级、管理员联合核查全流程及全部取消/拒绝场景未验。

此前窄屏失败已在第四批修复：390px导航文字不重叠，管理入口保留；真实手机完整任务仍未验。

## 2026-10-14 本轮收敛计划（待执行；不代表新增功能已获实施授权）

执行顺序与验收见[产品收敛与交付准备计划](superpowers/plans/2026-10-14-product-consolidation.md)。本表是当前工作队列，下面旧条目保留历史；已有功能先复验、只修实际缺口，不重复开发。保留现有知识库，不扩库、不自编内部业务资料，不建完整报销/OA、不做独立App或公网开放。本轮仅整理计划，未更新V1/V2质量通过数。

| 顺序 | 可演示行为或前置任务 | 当前结论与交付目标 |
|---|---|---|
| C01 | 总控核对工作区、HEAD、部署与写域 | 工程前置；大量未提交修改，先明确归属和可复验环境。 |
| C02 | 用户看懂角色、部门、文档密级及所有者规则 | 默认矩阵已写入计划“一之二”：敏感度与共享范围分开，上传者不越权，管理员跨部门，审计限登记部门；目标未实施。 |
| C03 | 上传者选择等级，知道访问影响并得到合法回执 | 核验默认、非法/越级值、部门归属与同名更新；不批量重标现有资料。 |
| C04 | 不同账号在列表、预览、下载、问答看到一致授权资料 | 当前未完成双账号实测；重点核对所有者例外与检索规则差异。 |
| C05 | 用户按当前权限读数据、成果和历史，续跑不越权 | 本轮具名账号跨部门正文、下载、历史和计算拒绝通过；撤销部门后确认续跑无成果，恢复授权后正常。其他角色组合未外推。 |
| C06 | 管理员和员工在账号页读懂权限与部门 | 按计划固定四角色与等级；补管理员角色调整、身份变化立即生效及权限说明，不建自由授权设计器。 |
| C07 | 选择资料后追问、移除、更新、导出保持范围与版本 | 第一批所选资料恢复、追问、导出与制度更新拒绝静默换版通过；告警原版本带入分析与数据更新边界也通过。 |
| C08 | 业务人员结合现有表格和制度得到可核对分析 | 第一批合成制度联合核查通过，120+80=200、缺材料及未知单位明确；不承诺多表联查或管理员完整联合流程。 |
| C09 | 查询、分析、制度核验按意图执行 | 四类意图和费用自查去向已在计划定明：待办只放真实确认，费用自查移至场景工具；不建正式审批。 |
| C10 | 用户分清成功、拒绝、取消、排队与失败 | 本轮确认/拒绝/取消/网络失败与权限失败通过，失败正文不显示内部原因码；排队专项沿用10-11历史，不冒充本轮复验。 |
| C11 | 用户得到正确、可读的图表和报告 | 本轮联合费用、销量无图PDF与含图/再生成PDF分别逐页通过；销量柱10/20与正文一致。其他图型与真实材料仍未验。 |
| C12 | 用户从成果追到原任务、输入和实际执行结果 | 版本、计算、制度及告警来源和再生成父成果通过；实际完成/失败/拒绝/取消审计分别核对，关闭浏览器后终答与成果仍保留。 |
| C13 | 负责人从异常通知进入核查并完成处置 | 本轮销量阈值依据、持续去重、关闭/恢复分离、版本更新和再触发通过；本地通知、同范围转派与成果回链通过，外部IM出口关闭。 |
| C14 | 新员工沿三模块完成首条任务 | 复用已有导航/模板/手册；澄清操作确认、制度核验与正式审批边界。 |
| C15 | 员工用真实手机问答、查依据、看通知及下载报告 | 12 月 1 日 Android 14 模拟器的 Chrome 393 像素在 `dec01-catalogue-ready` 主站通过软键盘下发送、查原文、刷新历史、滚到 PDF 末页和保存到系统下载目录，核对了下载哈希。最新批量通知在 Chromium、Firefox、WebKit 窄屏通过，系统阅读器沿用旧版实测记录。荣耀、微信和 iOS 新版实机未验。 |
| C16 | 同局域网另一设备登录并完成任务 | 12 月 1 日 Ubuntu VMware 经独立虚拟网卡访问 Windows 主站，登录并下载 PDF，文件哈希与桌面浏览器一致。客户实体设备和实际网络未验。 |
| C17 | 当前规模多用户使用有可解释的响应与排队 | 12 月 1 日本机隔离站开启报告队列，12 个独立浏览器同时使用，10 份 PDF 和 2 条带原文的制度问答均完成，待办、会话、权限和审计符合预期。主站沿用直接入口，客户生产容量未验。 |
| C18 | 现役 PG 上的产品用例能发现用户可见回归 | 11 月 30 日产品回归通过；整轮的 22 个工作树完整性检查已逐项补验通过。逐项记录见本表顶部。 |
| C19 | 员工查询制度、经理核对费用并交付报告、管理人员处理告警 | 用户指定的多设备模拟通过。12 月 1 日新版主站由 Windows Chromium、Android 14 Chrome 两账号并行完成。11 月 30 日已另验管理员处置、异部门拒绝。使用合成资料。 |
| C20 | 在新机器按手册安装后能使用 | 12 月 1 日用 `dec01-catalogue-ready` 在断网 Ubuntu 24.04 VMware 的新项目、空数据卷安装通过。浏览器登录、查制度和原文、核对 2,200 元、确认及下载两页 PDF 均通过。采用 CPU 小模型和归档中的同款嵌入模型。客户实际机器未验。 |
| C21 | 隔离恢复后找回资料、权限、会话与下载成果 | 12 月 1 日用 C20 同版恢复到独立空卷，核对 PGVector、资料版本、计算、旧会话、角色权限和 PDF 下载哈希。恢复端队列为空。回退、再次升级、重启和诊断通过，浏览器复查通过，证据在 `output/dec01-policy-release/latest-vm/`。客户实际机器未验。 |
| C22 | 指定环境持续运行72小时并保留可核对结果 | 按业主要求暂缓。保留 12 月 1 日首条主站健康与镜像摘要记录，后台观察已结束。 |

以下为原有功能与历史更新；本轮任务执行后只更新对应队列行及相关使用说明。

2026-10-14 本次使用流程修复：知识库勾选多份可检索文件后，可一次带入智能助手；真模型对两份合成制度分别答出600元审批门槛与追问的5/10工作日期限，实际来源均包含两份文件，查询不再误触发费用预审。刷新、移除、清空与390px布局已复验；此结论仅覆盖本次多文档流程，不更新V1/V2整体分母。详见操作手册的[知识库文档](user-guide/analysis/documents.md)。

操作手册现按“总目录 → 业务模块 → 具体功能”分成19个页面：[从这里开始](user-guide/README.md)。每页包含用途、步骤、结果或使用边界，链接均可定位；本次未调整工作台导航层级。

修复更新（2026-10-12）：会话「核对 V2 与 V3 版本差距」已部署费用报告修复版，管理员/财务费用CSV/XLSX的8份PDF、16页通过链路/数据/内容/呈现复验，成果中心和聊天下载均通过；范围仅限这些合成费用样例，不代表V1/V2整体完成。原表未标注金额单位，不假定人民币。拒绝后没有图/PDF或重复回答，但绿色步骤徽标及内部错误码呈现仍不通过；其他下载权限、知识问答、告警缺陷和未覆盖场景仍待处理。上传前核对源码与已验部署一致，并复跑针对性回归及构建；下方质量订正保留为修复前历史。

质量口径订正（2026-10-12）：验收须同时满足链路、数据、内容、呈现，标准见 `docs/engineering/dev-mode-2026-10-06.md` 的「生成内容与产物质量验收」。下文10-11的9/9、12/12是旧判据历史链路结果，不证明新标准通过。已复核的报告正文/版式及财务单分类图不通过，其他内容质量未逐项复验；本次未改产品或冒烟脚本。

验收更新（2026-10-11，后端 `2d475a5`／前端 `2ad37a1`）：真容器、真模型、真浏览器完整冒烟 **V1 9/9、V2 12/12 能演示**，两套退出码0且新鲜度通过。V2独立计算记录与完整队列边界专项已收尾：运行详情读回输入版本、筛选口径、结果与关联成果；10条计算记录重建后内容哈希不变，异部门读取均拒绝。真实Redis并发幂等、租约过期旧执行围栏、三次重试死信、不可重试首发终止、取消与领取中断恢复均通过；真实页面取消/3次失败终态、批准后PDF下载及同请求不重复报告均能演示。修复跨用户幂等键碰撞；报告登记后租约过期重试仍仅一份PDF，旧执行不能登记。两笔改动实际撤下重建复现旧问题，再装回通过，临时队列开关已恢复off。前轮14项合成业务、行权限/记忆隔离、20项重启恢复及13笔修复回滚证据保留。证据 `%TEMP%\evalrun\v2-completion-1011`；可读资料在 `C:\Users\fengx\Documents\企业智脑-费用报销内部试用\合成验收-2026-10-10`。

版本边界：按业主授权使用合成材料与自动账号，本轮可执行的V2技术验收已完成，独立CalculationRun与完整队列专项不再挂未验。客户真实密级、库尺寸和真实材料仍留交付核验；真人0人/0工作日，不能把合成技术验收称为真人业务验收，V3真实员工持续使用未验；新机器部署与72小时运行属于V4。历史Chroma回归尚未适配PG，不宣称全量夜间回归通过。

口径只有一条：**能演示＝做完**。以下为10-10及之前历史读数；本班以顶部更新为准。10-10 前序功能码 `1b4b56a`，后端与前端新鲜度检查放行。**V1 九环 9/9 能演示**：整套 `final-v1` 为 8/9，上传环在计数加载中被误判；`5a1922d` 修正取数时机后，`upload-count-committed` 环 1–4 全通过。**V2 十二环 12/12 能演示**，前序完整读数在 `final-v2-complete`，退出码 0；被中断的那轮不作为完整验收。以上目录均在 `%TEMP%\evalrun\pgvector-retire-1009`，含逐环日志与截图。这张表之外的账面单不再执行；`docs/tickets/index.tsv` 只当历史事实看。
V2 自 10-07 起有自己的第二张验收面（环 10–21，见下面『一之二』那节），两张分母分开报，不许拿一张盖另一张。
「演示状态」一栏由 `python scripts/smoke_v1.py` 现跑现填，禁止引用上一班读数，禁止凭码在树上就填「能演示」。

10-10 夜间产品回归退出码 1，不能宣称全量回归通过。主要红为 Chroma 退役前的构造器、双写／旧库回退、旧 collection 替身与历史字节账；保留反证，待适配现役 PG。实际停库复现的 500／空召回问题已由 `1b4b56a` 修复并完成撤下、装回演练。R149 安静复跑通过；R695 模型替身污染、R218 UTF-8 子进程回执已由 `df72537` 修复，原判据两态复验通过；Chroma 历史测试仍未适配 PG，本轮没有全量重跑。日志为 `night-product-regression.log` 及定点复跑日志，均在上述产物根目录。

## 一、V1 演示清单（九条旅程＝验收面）

| # | 旅程 | 屏幕上必须看到 | 演示状态 | 差什么 |
|---|---|---|---|---|
| 1 | 登录页 | 账号密码框＋本地/演示账号能填，无死链无异常串 | 能演示 | — |
| 2 | 进工作台 | 文档／数据／问答三个入口在位，空态写「暂无」不写假数字 | 能演示 | — |
| 3 | 上传文档 | PDF/DOCX/TXT/MD 上传回执上屏，状态从处理中到成功；失败给稳定错误态 | 能演示 | — |
| 4 | 文档列表/搜索/预览/下载/删除 | 列表出现刚上传那枚；预览、下载、删除各走一遍 | 能演示 | — |
| 5 | 知识问答（流式） | 逐字往外吐，新气泡当场落屏，答案带文件名/来源可点 | 能演示 | —（10-07 15:12 现读：流式期间字就往上走，收尾那一份等于服务端落库那一份，不再等刷新） |
| 6 | 权限隔离 | 换部门账号问同一句，拿不到不该看的来源；界面无泄露痕迹 | 能演示 | 生产库 `department`/`classification` 全空＝业主回填（R35②） |
| 7a | **带部门的账号问一句要图** | 图先上屏（卡片排在正文之前）、标题说得出「金额（按发生月份）」、一组数一根色、正文里的表格是真表格 | 能演示 | —（16:0x 现读：reportowner 那一轮 decoded_imgs=1、cards=1，屏见 evalrun/r78-fix 与 evalrun/r7table） |
| 7b | **没部门的账号（admin）问同一句** | 屏上必须看得到那张柱状图（管理员不被要求与自己的图同部门） | 能演示 | —（业主 10-07 裁定走「admin 角色不过密级闸」那一支：读那一侧早是 `administrator_scope`，写这一侧今天补齐同一口径（cba7d29）。17:0x 现读 admin 真问一句：decoded_imgs 由 0→1、cards=1，屏见 `%TEMP%\evalrun\adminprobe\admin.png`；17:2x 官方九环里 admin 那一格同样 charts_on_screen=1。`users.department` 对 admin 仍是 NULL＝R35② 那一格不变，今天靠策略放行、没改数据） |
| 7 | 数据分析＋出图 | 授权数据独立复算一致；图与正文一致、单位清楚、单柱与长标签可读，图上屏且可下载 | 能演示（限定费用样例） | 10-12修复版费用样例复验通过；单柱宽占比21.64%，原表单位未标注如实提示。`app/tools/chart.py::bar_chart` 已修；长标签、负值、大数及其他图型的现场质量仍未全面复验。 |
| 8 | 报告导出 | 本轮报告真实可下载；正文回应需求且有依据，图文/来源/单位一致，逐页阅读合格 | 能演示（限定费用样例） | 10-12修复版8份PDF/16页复验通过；管理摘要、图注、明细与来源及两种下载入口已核。`app/agents/tools.py::_export_report` 与 `app/tools/export.py::generate_pdf_report` 已修；其他行业报告与大规模表仍未验，拒绝步骤呈现仍失败。 |
| 9 | HITL／审计 | 挂起待批可批准也可驳回，两态都有终态与原因码，审计面读得到 | 能演示 | R675 剩一处 `str(e)` 未具名＝B4 |

## 一之二、V2 演示清单（环 10–21＝第二张验收面，同一把尺）

跑法 `python scripts/smoke_v1.py --suite v2`；要连续测试加 `--repeat N`（同一套连跑 N 遍，逐环交回「绿 N/M」，任一环没遍遍绿就报抖动并 exit=1）。口径与 V1 一字不改：真容器·真模型·真浏览器里走通＝绿，走不通＝没做完。
（10-07 21:0x–21:2x 官方读数＝**12/12 能演示，连跑 3 遍 36/36 稳定**，out=`%TEMP%\evalrun\v2-cont-1\pass1…pass3`；环 10 在 B17（87e9215）之后另跑一遍，out=`%TEMP%\evalrun\r10-b17`；10-08 01:03–01:05 B23／B24 并树装回后复跑＝**12/12 能演示**，墙钟 112.7 s，out=`%TEMP%\evalrun\v2a`，`code_freshness` 当场放行）

| # | 功能 | 屏幕上必须看到 | 演示状态 | 现读凭据／差什么 |
|---|---|---|---|---|
| 10 | 表格进知识库 | 上传本轮标记的 CSV → 数据与知识库目录列得出同一文件 → 问答档和分析档各答同一行的真值 → 来源卡点名该表 | 能演示 | 最终 V2 本环通过：目录可见、两腿同数且分析步子牌在位；预览下载与两向删除见 B15。 |
| 11 | 总览是真数据 | 「总览」不许挂着「演示数据」牌；文档数那一格要与「喂料」屏、与接口现读相等 | 能演示 | KPI 111＝喂料屏 111＝接口 111，牌没出现 |
| 12 | 告警处置闭环 | 屏上登记一条必然越界的规则 → 立即巡检 → 这一条真落进列表 → 确认／转派／关闭三态各拿到一张**当场换掉的**回执 | 能演示 | 规则 `走查闭环195446` 落账、屏上 65 行、三态各一枚回执 |
| 13 | 通知中心 | 角标有数 → 面板列得出行 → 点「标记已读」→ 面板自己那句未读数当场少一枚 | 能演示 | 93 → 92，角标 93+ → 92+ |
| 14 | 一次运行的关键 Trace | 点选一次运行 → 屏上那句「服务端说记了 N 条／这一屏读出 N 条」两个数对得上且非零 | 能演示 | 31 ＝ 31 |
| 15 | 知识图谱写读回路 | 登记一条关系 → 刷新 → 列表里读得回它 | 能演示 | 列表 7 条，本轮那枚读得回 |
| 16 | 管理员读数据列表 | 没有部门归属的 admin 进「数据」屏，列表要读得出来，不许被「你还没有部门」挡在屏外 | 能演示 | 接口 200／屏上 10 行。业主 10-07 裁「管理员不被要求与资源同部门」：读侧 `app/common/policy.py::administrator_scope` 早是这个口径，这一环把它钉在屏上 |
| 17 | 交成果拿得回来 | 「交成果」屏列得出产物 → 点开一枚图表当场解出图 → 删除是两步、第一下能撤回来 | 能演示 | 屏上 20 行／图表 `naturalWidth` 1079×791（blob 通道）／两步与撤销各一枚读数。**首跑是红的**：屏上「暂无分析产物」而接口对同账号交回 29 条，抓出 B20，已由 5c8cae5 治 |
| 18 | 我的账号读得出改得回 | 四格身份（账号／角色／密级／部门）读得出来 → 职位改一次当场刷新读得回 → 再改回原值不留痕 | 能演示 | 改前原值、标记 `走查职位HHMMSS`、刷新读回、`position_restored` 四格都在账上 |
| 19 | 账号与角色开改删一圈 | 屏上开通一枚走查账号 → 名册读得回它 → 调部门读得回 → 删掉 → 刷新不再有它 | 能演示 | 账号 `walkHHMMSS`，市场部→财务部，结尾删净；`created_and_listed`／`department_changed`／`gone_after_reload` 三格 |
| 20 | 服务等级目标三档各自说得清 | 问答／分析／报告三档各在屏上，每档说得出「今天有几枚请求窗口、还欠几枚」，目标列显示 policy A 上限，但实测百分位仍须过样本闸，屏上不许把目标值说成「达成」 | 能演示 | B21 环 20 真跑 `tiers_on_screen=3`，三档请求窗口 1176／638／509，来源为已落盘运行事件；目标列登记问答 10,000／首屏 1,000／缓存命中 999／分析 45,000／进度间隔 15,000／报告 120,000 ms（均为 P95 policy point），`words_claiming_met` 空。旧未归属池 3312 枚如实保留；未经目标机器实测不对外承诺 |
| 21 | 评测报告屏读得出 | 题集列得出行、总数那格读得出数字、没有失败脸 | 能演示 | `sets_rows`／`eval_total` 数字在位、`evaluations-failure` 空 |


**这一轮把 V2 的门从 5/7 抬到 7/7，中间四格红经查全是尺子不周，逐格记法如下（下次改尺子的人别再踩）：**
- 环 10 前两版：一枚把「问一句」发在数据屏（那一屏没有输入框，等满超时记成产品坏）；一枚数整枚气泡（把自己那句问话和来源卡正文都算了进去，于是屏上答的是上一笔旧表也算过）。现在只读 `.msg-bubble.assistant` 那一个元素，且要答的数按本轮时间戳生成，旧档里没有第二个它。
- 环 12 点完「立即巡检」只等 4 s 就去数行，那会儿屏上站的是产品自己的「正在读取告警列表」loading 脸，`alert-rows` 整块不存在 ⇒ 把「还在跑」读成「屏上没有告警」。现在按规则名等这条告警真落进服务端账本（180 s 上限）再看屏。
- 环 13 判据里那句 `or (marked and rows > 0)` 是白给的：同一轮里前面几环自己会长出新通知，点完已读角标反而 88+ → 94+。现在读面板自己那句未读数，点完必须少一枚。
- 环 16 上一班记的「admin 读数据列表被挡」其实是**上传**那一腿的拒绝句挂在「数据文件列表没读到」这个标题下面（见 B16）；列表这一腿对 admin 一直是通的。

## 一之三、V2 这十二环现出来的新账（今天现读，不是抄来的）

- **B15 表格进入知识库目录＝能演示（95c2671，业主 10-08 批准）**：`app/documents/knowledge_ingest.py::index_dataset_copy` 登记当前用户、部门与密级，目录复用 DATA_DIR 原件。真浏览器 `b15-fixed`：目录列得出、预览最后一行、下载与原件字节相同；移出知识库后数据列表仍在、原表 HTTP 200；`b15-cascade` 从数据页删除本班新表后，两边目录均消失、两条取文件接口均 404。`git revert -n 95c2671`＋重建＋recreate 后 `b15-revert` 同一上传流程目录缺失，随后恢复。环 10 从此把目录可见纳入判据。
- **B16 上传拒绝与列表错误分开＝能演示（ba4aa8b，业主 10-08 授权）**：`frontend/src/components/DataPanel.vue::uploadExcel` 使用独立 uploadError。真浏览器 `b16-fixed`：admin 上传无部门归属表仍返回 403，上传区显示「数据上传失败」，既有列表 28 行保持可读；改前同一流程错误标题是「数据文件列表没读到」、列表消失。前端已重建并 recreate。
- **B17 文档腿可以在一次检索都不做的情况下答话，还会编出处**：19:36 现读，问「资料里『走查标记193540』这一行的数值是多少？只报数字，并说出它来自哪一份文件」，屏上答「193540 来自文件《走查标记记录表》」——`trace_events` 里那一轮只有**一次模型往返、零枚工具调用**，那个文件名产品里根本没有。同一句问题换个问法（点名档名）检索就发生了。要裁的是：文档腿要不要加一条「先检索再说话」的硬规矩（今天它由本地模型自己决定要不要调 `search_docs`）。环 10 现在靠产品自己的「问答档」把这条腿钉住——**那是绕开，不是治了**。回滚演练欠账补记（10-08）：`git revert -n 87e9215`＋重建＋recreate＋单跑环 10＝撤下态也判「达」，这一枚退回去演不出东西——环 10 的判据只在模型偷懒那一发（不检索直接答）才红；凭据记这儿，不当绿牙用。
  🔧 **已治（87e9215，业主 10-07 批准）**：这一腿收口前先看它读没读过知识库——证据袋有原文或 ReAct 走过工具串＝一枚都不多打；三条都不中而屏上出了一段话＝拿调用者真身份补一发 `search_docs`、带着原文在同一腿重答一次；边界报过坏的那一轮（模型不可用／检索不可用／越权）是错误脸，不去盖它。环 10 判据同时加硬一格：屏上必须出现**点名本轮那枚档**的来源卡（编出来的出处画不出卡），21:2x 现读 `v2-table-210728.csv` 第 4 段在位。
- **B18 同一句话今天走知识库、明天走算数，走算数那一次答错了行（本班已治：`app/agents/tools.py::_named_row_hits`）**：19:47 现读，问句里带「数值」，规划器把这一发派给 data 腿，屏上答「…这一行的数值为 3，对应数据行：项目=月度差旅194738-01」——把表里第一行当成了被点名的那一行，真值 1094738 没答出来。
  🔍 现读定性（10-08 10:0x 探针复现，夹具 41 行、末行 项目=走查标记425273／数值=1325273）：屏上答「数值为 3／项目=月度差旅425273-01／该数据位于文件第 1 行（按当前预览顺序）」。因由叠在两处：`app/agents/tools.py::_answer_query` 那四段（排名／统计／分组／兜底预览）里没有一段是「照问句点名的值取行」，这一发只落到兜底预览；而预览每行只印一枚 `label_col`，这张表挑中的是「部门」——41 行全是「市场部」，被点名的那一行在 prompt 里根本没有身份，模型于是回头读同一条消息里那份 `数据样本(前15行)`，第一行就是 3。
  🔧 改法＝问句点名一行时先把那一行连同它所有的列摆进 prompt（`_named_row_hits` 那一段，排在其余四段之前、并顶掉兜底预览）。两条通路：先拿问句里的候选名与文本列的整值比（向量化，一个字符都不猜），一枚不中才在引号里找「表里某枚真值整段出现在引号中」；只收挑出 1～5 行的命中——「市场部的数值合计」那种一次挑走 41 行的不是点名一行，那种问法归分组汇总那一段管。
  🧻 同名件 `tests/test_r730_named_row_gets_its_own_number.py` 四枚（引号点名／不打引号／引号里多打三个字／提部门不算点名），摘掉那一圈 `for` 当场红三枚。量具：环 10 从此拿同一句话问两遍——问答档那一条腿与分析档那一条腿各答一次，判据加硬成「两腿同数且屏上牌子真写了『📊 分析数据』」（`Walk.ring10`：`data_leg_actually_ran` ＋ `both_legs_answer_the_same_number`）。第二发有三格会假绿：问法逐字相同＝产品答案缓存直接回旧那一份；不点名数据表＝天花板允许 data 而 supervisor 仍只派 doc；只看屏上有没有那个数＝没人问这数是谁算的。
  📷 现读（10-08 10:4x，`%TEMP%\evalrun\b18-fixed`）：夹具 v2-table-104410.csv／真值 1004410，两腿各答一次，牌子「✅ 📊 分析数据 7.6s」，问答档落点 1004410、分析档落点 1004410＝达。
  🧻 回滚演练（`git revert -n e21e4a5` 只撤 `app/agents/tools.py` 那一格、量具留着＋重建＋recreate 三枚）：撤下态环 10 **未达**——屏上「在文件《v2-table-103946.csv》中，「走查标记103946」这一行的数值是 103946」（真值 1003946，牌子「✅ 📊 分析数据 10s」在图 `%TEMP%\evalrun\b18-revert3\v2-r10-answer-data-leg.png`）；装回态同一把尺＝达（上面那行）。这一笔要真演第二次才立得住，因为头两回撤下态**也判过达**：
  ⚠️ 两格假绿就是这么堵上的——① 夹具里被点名的那行恰好是全表最大数，模型「猜预览第一行」也能猜对（10:3x 原话「数值为 1003038（该行为数据中数值最大的记录）」），所以表里另放一枚更大的数当诱饵；② 旧判据只看「这枚数在答案里出现过」，而模型会一路自问自答、中间抄到过真值、最后一句落回错的数（10:3x 现读「…数值=1003548…因此…的数值是 3」照样绿），所以 `Walk.stated_value` 改取**屏上最后落点**那一枚数。
- **B19 选了「问答档」，那一轮的步子牌仍写「📊 分析数据」（本班已治：`app/api/v1/chat.py::_chip_legs_within_lane`，并树 `2a7fdd9`）**：屏上那句承诺是「只用文字回答，不算数、不出图、不产文件」，步子牌却说分析了数据。
  🔍 现读定性＝**牌子说假话，档位真管住了腿**：同一轮响应头 `x-effective-lane: qa` ＋ `x-lane-source: explicit`，服务端日志 `[R141] 声明档 qa（系统判 analysis） → 派 ['doc'] | 砍 data`——data 腿确实被砍，一个数都没算。病在 `app/api/v1/chat.py` 里 `data_kw` 那一串关键词回写：牌子是按规划器**天花板之前**的原始 `dispatch` 现推的，档位那道闸推不到它。
  🔧 改法＝牌子只能在档位放行集合里挑（`_chip_legs_within_lane`，紧接关键词那一串之后、发牌之前），被砍的腿不许再上牌。同名件 `tests/test_r141_lane_behavior.py` F 组四枚，关掉这一格当场红四枚。
  🧻 回滚演练（业主点名要屏上那枚步子牌的截图）：`git revert -n 2a7fdd9` ＋重建后端镜像＋`--force-recreate` 三枚→`python scripts/smoke_v1.py --rings 5 --chat-lane 问答档`＝环 5 **未达**，屏上牌子 `✅ 📊 分析数据 17.4s`（`%TEMP%\evalrun\b19-revert\r694-r5-step-chips.png`）；`git restore --source=HEAD --staged --worktree` 复原＋重建＋recreate＝同一把尺 **达**，牌子 `✅ 📄 搜索知识库 26.5s`（`%TEMP%\evalrun\b19-browser\r694-r5-step-chips.png`）。不点名档位的原形状另跑一遍也达（33.6 s，`b19-default-shape`）。
  📌 顺手补的量具：`scripts/r694_walkthrough.py::Walk.lane_chip_probe` ＋ `smoke_v1.py --chat-lane`——以前只数牌子枚数，名字说反话照样绿，这一格全靠人眼盯。
- **B20 「交成果」屏永远列不出产物（已修 5c8cae5）**：`frontend/src/components/ArtifactList.vue` 自己取数，可 `loadArtifacts()` 只写在 `reload()` 里、全文件没有一处 `onMounted`，而两处挂载点（`ArtifactsPanel.vue` 与 `DataPanel.vue`）都只是 `<ArtifactList />` 不带 ref——没人替它按第一下刷新。屏上现象＝永远停在「暂无分析产物」，接口那边同账号有 29 条。DataPanel 读文件列表用的是 `onMounted(loadDataFiles)`，这里只是漏了这一行。
- **B21 服务等级目标三档读数已能跨进程落盘并按档归属（`aee59a9`；policy A 目标值本班登记）**：`TraceStore.all_events()` 重放持久化事件，当前请求把解析出的 lane/tier 写入请求与阶段事件；环 20 真跑三档窗口 1176／638／509，屏上来源写「已落盘的运行事件」，当前窗口按档计数。问答／分析／报告的六枚产品目标已登记为 10,000／1,000／999／45,000／15,000／120,000 ms（P95 policy point），stage 目标仍待定；样本不足时百分位继续 `null`，目标值不冒充实测。历史未标档样本 3312 枚仍列入未归属池并显示 `lane_attribution_absent` 诊断，不能冒充达标；桌面版本文档只确认当前问答 p95=50.1 秒，未经目标机器实测不能对外承诺。
- **B22 改了前端，新鲜度拦门不响（本班已治：`scripts/smoke_v1.py::FRESHNESS_TRACKS`）**：`smoke_v1.py::code_freshness` 以前只比「最新 `app` 提交时刻」与 backend/worker/scheduler 三枚容器的启动时刻。`frontend/**` 是另一枚镜像（`enterprise-brain-frontend:local`），改它不触发拦门——10-07 那笔 5c8cae5 就是靠手工 build＋recreate 才作数的。风险形状＝前端没重建时，走查件跑在全是旧页面上照样能报绿。
  🔧 改法＝同一把尺量两族：`FRESHNESS_TRACKS` 现在两笔（`app` 对 backend/worker/scheduler、`frontend` 对 frontend 容器），措辞与「拿不到读数照样门红」那一格逐字同形。**当场就抓到一枚真旧**：现读 frontend 容器启动于 10-07 20:46、最新 `frontend` 提交 5c8cae5 落在 20:48，拦门当场红一行；`docker compose --env-file deploy/.env.server build frontend` 加 `up -d --force-recreate frontend` 之后同一把尺交回零行。
  📌 账面新规矩（写在这里，不写进 AGENTS.md 那 21 枚）：**改 `frontend/**` 要 `docker compose build frontend` 才换码**，它不在 `migrate` 那条道上；只 `--force-recreate` 不 build＝端上去的还是旧页面。

- **B26 批准续跑保留点名表＝能演示（71e6d16）**：`app/agents/state.py::AgentState` 与 `app/agents/orchestrator.py::_initial_execution_state` 保存本轮 data_filename，`_make_worker_wrapper` 在续跑时恢复选择、继续使用当前调用者身份校验。改前环 7 批准后候选由 3 扩成 82、选中表被装箱挤掉、无图；`b26-fixed` 选中报销明细表后批准，图上屏、PNG HTTP 200。实际 revert＋重建＋recreate 的 `b26-revert` 同环无图，随后恢复。批准后档位声明仍走既有默认路径提示，这笔只修数据选择。
  📍 坐标：`app/api/v1/chat.py::approve` 的续跑轮只还了档位（`_resumed_lane_readout`），没还 `configurable` 里那枚 `data_filename`；`app/agents/tools.py::_authorized_dataset_files` 读不到点名就退回全量可见集——这一格它自己的注释里就写着（R709 那一段）。
  ⚠️ 触发条件是环境脏：走查夹具只进不清，`/app/data` 今天现读 34 枚（其中 25 枚 `v2-table-*`、2 枚 `b18-*`；本班环 10 跑六遍＋探针两遍，添了 8 枚）。班前 08:43 那一遍 V1 9/9 就是在这条线以下过的——同一份码，夹具少时装箱还塞得下，夹具一多就把要用的数挤了出去。**清夹具属业主动作，本班没动。**

本班判据（10-08 业主批准）：B26 在问答屏选定报销表、批准出图后仍只算该表，图上屏且可下载；B15 从数据口上传表后，喂料目录列得出同一文件、能预览下载，移出知识库不删除数据原件；B16 admin 上传被拒时上传区写「数据上传失败」，既有数据列表仍可读；B13 本轮图真生成后正文不再保留文档腿的「无法出图」段，制度依据与来源保留。B10 保持默认 internal 与角色密级校验，不增加属主自读豁免，不改客户数据。

## 二、可派的功能单（写集互不重叠，一枚＝一条上面那行）

- **B1 前端流式落屏**＝已交付（2a5e0a6＋a5c258a，业主 10-07 授权动 `frontend/**`）：repaint 治「屏上 0 行」，`reconcileAuthoritativeBody` 治「屏上那一份 ≠ 服务端落库那一份」——15:12 现读九环 9/9，环 5 与环 7 都在这一格上翻绿。
- **B2 队列道点名表**＝R724：已交付——入队载荷从此带 `data_filename`（点了哪张表就带着进后台），worker 两条道（普通与报告档）都把它塞进 `configurable`，与同步路径同一条件；没点名一格都不多加。同名件 15 枚绿（含新增那枚对照）。
- **B3 图腿错误码被折**＝R723：已交付——`evidence._terminal_status` 在 failed/rejected 那一支单独点名 `generate_chart` 自己的码，不再被同一条腿上另一枚失败挤掉。16:2x 现读（admin 那一轮）屏上第一次说得出「为什么没有图」那句因由，就是这一枚的效果。
- **B4 一处未具名错误码**＝R675：已交付——收尾那处 `str(e)` 换成在册的 `internal_error`，原句只留在日志那一行（日志同时带上异常类名）。
- **B5 分段计量两张尺**＝R696／R697：检索腿视图合并＋`r636` 真窗重绑。属「读数」不属「演示」，排在 B1–B4 之后。
- **B6 表格上传后检索可见**＝能演示（V2 环 10，见 B15／B18）：本班业主批准表格登记目录并复用原件；本轮上传后，知识库与分析两条道各读到被点名行的真值。R687 号留作历史事实。
- **B7 热集让路驱动件重写**＝R677（R44①）：属性能项，不挡演示。
- **B8 overlay 真机取证**＝R669（R25②）：要动容器，排窗后。
- **B9 图腿把同一发失败连打八次**＝已交付（上限那一半）：`_generate_chart` 按参数指纹在本轮缓冲里数次数，第 3 次直接交回「不必再试」并记 `chart_refusal_repeated`（因由表认得它，屏上会说得出）；图腿提示词同步补一句不要用同一枚参数重试。数值那一半由 9561e1f 的装箱承担。原始 12:43 那一发本轮未复现。
- **B11 导出件里永远不会有图**＝已交付（16:0x 现读：报告 PDF 43,151 → 93,347 字节，`/Subtype /Image` 由 0 枚变 1 枚，凭据 `[R726ExportCharts] leg=export round_charts=1`）：装箱改走产物台账的生成血缘（证据袋是按腿开的，按袋查图必然查不到图腿那一枚）。原文留底——（10-07 13:44 现读，两枚报告 PDF 逐枚查字节）：`app/tools/export.py::generate_pdf_report` 的 `chart_paths` 参数是死的——函数体只嵌 `sections` 里 `type=="chart"` 的那几格，而模型交回的 sections 永远不会有这一格（它不知道图在容器里的路径，工具给它的是 URL）。实测 `report_0d5cd5ecd2.pdf`（43,135 字节／3 页）与 `report_30bd261808.pdf`（42,976 字节／3 页）里 `/Subtype /Image` 均为 0 枚。屏上那一格今天已由 R725 修好（终答末尾由产品自己贴一行图片地址，13:40 现读 charts=1 pasted=1），导出件这一格仍缺：要治的是 `_export_report` 按本轮真登记过的图表件装箱（`app/storage/artifacts.py` 的 lineage 两列 session_id／request_id 就是为这一格留的），不是叫模型抄路径。环 8 今天的判据仍只看「导出件可查回、字节数 >0」，「含图」那一半本轮读数明记：这一轮没有图可嵌。写域 `app/agents/tools.py::_export_report` ＋ `app/tools/export.py::generate_pdf_report`。
- **B10 属主档位政策＝业主 10-08 已裁**：数据上传默认 internal，属主仍按角色密级核验，不增加自读豁免；staff 密级不足时拒绝符合批准政策。演示表部门与客户真实密级均不由总控修改。`app/storage/datasets.py::DatasetRegistry.register` 与 `app/common/policy.py::authorization_decision` 沿用现有策略。

- **B12 正文不许再教客户怎么画**＝已交付（8f2bb18）：本轮真出过图 ⇒ `_drop_plot_recipes` 摘掉点名绘图库的那一节（围栏代码＋小标题＋那句引导话），`DATA_PROMPT` 同时从源头止住；`_carry_dataset_truth` 补写改幂等，同一句真话一轮只说一次。17:2x 现读会话 `muxvqndilrj4b7` 正文：plt.bar=0、matplotlib=0、「可视化建议」=0、反引号=0。
- **B13 图已交付而文档腿否认出图＝能演示（ea35969＋5e6a2d0，业主 10-08 批准）**：`app/agents/nodes.py::_reconcile_document_chart_refusal` 只在本轮存在真实图表时清理文档腿的出图拒绝及自助步骤，制度正文、已核验引用与来源证据保留。`b13-fixed` 真浏览器图上屏、PNG HTTP 200、无出图拒绝且来源卡在位；实际 revert＋重建＋recreate 的 `b13-revert` 图仍在但重新出现拒绝，随后恢复。5e6a2d0 另保留提到 Excel 的制度摘要；小补丁实际撤下后同一出图流程仍可演示（`b13-policy-revert`），这里只证可撤，误删反证由合流用例识别。无图与独立制度答复反证保留；R206／R216／R703／R710／R715 及流式替换相关同名件两态复跑通过。
- **B14 图与导出内容判据已补齐（`c4ea85b`）**：环 7 现在要求真实解码图、非默认标题和至少一组彩色像素；环 8 解析 PDF 字节并要求至少一枚 `/Subtype /Image`。真浏览器复跑环 7/8 均「能演示」：标题「本轮生成的图表」、PNG 43,330 字节且 23 枚彩色像素，PDF 93,771 字节且 1 枚图。

- **B23 数据一多就出不了图：装箱把窗口顶穿，服务端把本轮问题挤掉**＝已治（本次提交，10-08）：现象＝批准门后续跑那一发回 HTTP 500「Jinja Exception: No user query found in messages」，兜底把 11,716 字原始材料当答案回屏，屏上零张图、零枚登记（10-07 23:36 环 7 现读）。取证＝同一份消息只改工具输出的长度，真机 qwen3.5:9b／num_ctx=8192：估算 1032／3012／4538／5322 枚的表格 JSON，真机 prompt 分别 1836／4716／6936／8076 枚，拟合 real ≈ 1.45 × est + 338；再大一档（6023）服务端不答「太长」，它把最前面几条挤出去重渲染模板，被挤掉的正是本轮那句问题。两处少算：`estimate_prompt_tokens` 不含 `bind_tools` 挂进请求体的工具字段（chart 541／data 272／doc 167 枚，而 456 那枚壳是 run5 在 doc 腿上量的），料价那把尺在表格 JSON 上少算 45%。走查半年堆出的 10+ 枚 `v2-table-*.csv` 把候选从几枚顶到 52 枚才顶穿——**客户数据一多就出不了图，不是测试噪声**。治＝建图时按真源量各腿的工具字段、登记与 doc 缺省的差额（chart 374／data 105／doc 0／export 0）随子图 config 交给装箱，表格那两条腿另交一枚料价倍率 1.6；装箱房＝窗口−输出顶−(壳＋历史＋本腿壳差额) 再按倍率折；守卫量完整的一发（消息＋请求体工具字段），装不下就在出门前拒、指名道姓。没登记＝今天的算术一字不变，钉装箱那七枚用例（r112／r116／r119／r122／r445／r451／r463，200 枚）不必重测。进退凭据（10-08 真演，不是写一句就算）：装回态环 7＝达（`%TEMP%\evalrun\r7fix2` 00:36 单跑、`%TEMP%\evalrun\v1a` 00:56 全九环）；`git revert -n ae27193`＋重建＋recreate＝未达，00:45:57 逐字复现 500／`room_total=5294 packed_tokens=5223 prompt_estimate=6585`（`%TEMP%\evalrun\r7revert`）。
- **B24 模型只点横轴的名、不给数时图腿当场炸**＝已治（本次提交，10-08）：`app/agents/tools.py::_boxed_chart_series` 里那段按名对齐的代码用的 `given` 从来没被赋值（7c00d9a 从同文件的打分函数 `_best_series_row` 搬这一段时漏了那一行）⇒ 模型这一发不带 values 就当场 NameError，图腿整轮崩，屏上零张图、正文退成一段「您可以这样画」。它是 B23 修好之后才露出来的（00:25 那一轮就是这个形状）。钉在 `tests/test_r703_reply_never_fakes_a_chart.py::test_chart_leg_boxes_the_numbers_it_was_not_given`——摘掉那一行当场红，10-08 演过。顺带一格：`tests/test_chart_agent_types.py` 那 5 枚 `fake_bar(labels, values, title)` 追不上产品 7c00d9a 起的 `xlabel`／`ylabel` 两参，10-08 现读 5 枚红（本次改产品之前就红），补 `**_axes` 收下两参，判据一个字没动。
- **B25 兜底会把工具输出整段当答案回屏**＝已治（`4ed3939`，10-08）：`app/agents/nodes.py::_offline_tool_output_reply` 接手那一格——头一句当场点名「本轮模型不可用，下面是系统这一步返回的原文，未经整理：」，材料只送头 600 枚字（`OFFLINE_TOOL_OUTPUT_MAX_CHARS`），超出部分当场写明「余下 N 字未显示」；小段原文照常送到屏上（`tests/test_offline_runtime_fallbacks.py` 钉的「住宿费标准为500元」那一格一个字没动）。同一笔让 `is_offline_reply_text` 认这枚前缀：以前这一格既会被答案缓存收下（一次故障被当成这个答案回放半小时），又会被 `_answer_leg_publishes_tail` 当成刚才那半截字的延伸接到屏上。钉在 `tests/test_r729_offline_never_dumps_raw_material.py` 四枚，实现之前 4 枚全红已演。真演凭据两本（把本机模型那枚容器停掉，再问同一句要图的话；两本里环 7 都合法地未达，取的是屏上那一格的形状）：撤下态＝out=`%TEMP%\evalrun\b25rev2`（08:42，正文 5,027 字原始材料、正文里零句点名，屏上只剩状态脸那句「本机模型服务这一刻连不上」）；装回态＝out=`%TEMP%\evalrun\b25down`（08:24，正文 1,854 字、两处当场点名、每段料都限住；那两本用的是改词前那句「已经查到的原文」，只差一句用词，同一枚函数）。回滚按规矩真演过：`git revert -n 4ed3939`＋重建镜像＋recreate＋重跑环 7＝撤下态那一格退回原样（`b25rev2` 就是演练读数），再装回＝V1 九环 9/9 与 V2 十二环 12/12。
## 三、不再当门的东西（降级，不是删除）

- 全量回归门 `scripts/run_gate.py`（978 s 级）＝夜里跑一次，红只在产品用例名册内阻塞。
- 账面自检 `scripts/selfcheck_ledger.py`＝退出码恒 0，红只打印。
- 105 题评测窗／33 题 D 相窗＝产品统计口径，机器空着才跑，不是 V1 前置条件；昨夜 `run30d` 因环境变量名写错已判废样本，重开由 `scripts/day1006_queue.py` 承接。

## 四、只有业主能做的（总控一件都不代做）

1. `git push`——本机仍是唯一副本（H6 未结）。
2. automation-2 的 `targetThreadId` 仍指向死线程 `01a0acfb`（现 PAUSED；判别字段 `mode`，update 传 camelCase）。
3. `.gitignore` 调整仍需授权；Chroma 反跟踪与退役已按 10-09 授权完成。
4. 删陈旧 worktree 与残件（`.r695stray`、根目录 `0`）。
5. R35② 客户真实密级回填＋R44① 真库 37,483 枚尺寸——本机不可证，不许拿合成标签翻绿。
6. 换一台干净机器装一遍 V1（`deploy/README.server.md` 那套路走通再报）——本机自证不了「客户第一次装能不能起来」，回滚那一半今天已演（见 B14：退得回去、产品读数跟着变；门看不见这一格已另立单）。

## 五、10-09 接管与试用

| 功能 | 演示状态 | 结果与下一步 |
|---|---|---|
| PGVector 全面接管 | 能演示 | 上传、检索、删除只访问 PG；Chroma 依赖、挂载、旧卷退出，原目录归档到仓库外，六枚旧二进制退出 Git。恢复备份位置见 `docs/deployment/chroma-retirement-path.md`。 |
| 重启恢复 | 能演示 | 10-11重建backend/worker/scheduler后，8会话、6文档、2数据、4成果共20项内容/下载哈希一致；销售读财务私有会话404，浏览器回到新报告仍显示200元。产物 `v2-repair-1010/accepted-recovery-result.json` 与 `persistence-browser`。 |
| 队列故障恢复 | 能演示 | Redis 失败可见、同请求不重复；worker 中断后按真实 300 秒租约重试，批准后仅一份报告，返回问答显示终态；产物 `queue-fixed` 与 `queue-terminal-committed`。 |
| 扫描件与复杂表格 | 能演示 | 扫描/混合 PDF OCR 无降级、PDF/Word 表格与其他工作表的知识问答有正确值和来源；分析档指定第二张表答出 20，合并格正确展开。撤回 `a4e1b28` 后原错误重现，装回后恢复；产物 `ocr-committed`、`sheet-revert`、`sheet-restored`。 |
| 补充演示知识库 | 能演示 | 八份资料已上传：四份合成业务文档、三份官方技术摘要、一份十行费用 CSV；流程、备份与指定记录问答均有正确值和来源。文件在 `C:\Users\fengx\Documents\企业智脑演示知识库\2026-10-09`，来源与用途见其中使用说明；产物 `knowledge`。 |
| 按状态汇总费用 | 能演示 | 无引号“仅统计已批准或已支付，排除待审批和已驳回”在CSV/XLSX两条真链路得到管理员200/480/420/210、1310，财务经理200；未知状态及时拒绝，不静默算全表。`app/tools/excel.py::filter_explicit_categories` 与 `app/agents/orchestrator.py::_make_worker_wrapper` 已修，产物 `v2-repair-1010/accepted-finance`、`accepted-admin`。 |
| 知识库停机与恢复提示 | 能演示 | 真停 PostgreSQL：接口 503、页面明确暂不可用且不显示空库、检索抛 `retrieval_unavailable`，诊断记录 `vector_store_failed`；重启后列表恢复 200。撤回 `1b4b56a` 重现旧 500／空召回，装回后修复；产物 `storage-committed`、`storage-revert`、`storage-restored`。 |
| 费用报销内部试用 | 不能演示 | 真实参与人员、现行制度及获准的脱敏文件待业主安排；任务和记录表在 `C:\Users\fengx\Documents\企业智脑-费用报销内部试用`。机器演示不代替人工试用。 |
| 多账号权限核验 | 能演示 | 10-10本轮真容器、20技术账号、5合成部门、4角色、3密级；目录／预览／下载／版本正负对照及20次独立浏览器登录均通过，临时账号和文件全部清理，产物 `%TEMP%\evalrun\v2-followup-1010\multiuser`。前轮两态产物 `v2-acceptance-1010/dirty2`、`committed` 留底。不是20名真实员工，也不证明客户真实标签或混合表行权限。 |
| 文档上传权限与同名更新 | 能演示 | 审计员上传、异部门同名更新返回403且原文哈希不变；有权账号仍能上传与更新版本。入口 `app/api/v1/chat.py::upload_document` 已补两处授权；复用 `scripts/v2_multiuser_acceptance.py --out <目录> --browser`。 |
| V2真实用户与材料验收 | 不能演示 | 业主授权代定：20席、5个试用部门、连续3个工作日；20个专用账号已开通并验证登录，领取文件仅本机当前用户可读；20份分组资料已备好，入口 `C:\Users\fengx\Documents\企业智脑-费用报销内部试用\试用安排.md`。真实人员登记与操作记录仍0，公司获准真实制度与脱敏明细未提供；不将样例改称真实业务验收。 |
| 公开原文PDF表格质量 | 能演示 | 官方公开历史差旅标准原表真上传、解析及来源问答，原表北京其他人员500／天津司局级480均正确，原文、出处、哈希与截图在试用资料和 `v2-acceptance-1010/public-quality`；不作为本公司现行政策。 |
| 来源日期不误称制度生效 | 能演示 | `SourceCard.vue`／`AnswerHeadlineCard.vue` 将索引发布时间标签改为“知识库更新”；10-10 本轮真浏览器两问数值、出处与日期均正确，产物 `v2-followup-1010/date-dirty`。R150 旧缓存文案断言同步当前界面，整文件复验通过。 |
| 验收工具子进程与模型替身恢复 | 能演示 | R218 父子进程显式统一 UTF-8；R126 模型替身改在类上安装，恢复后不遮蔽 R695。修改前已复现四项失败，修改后原判据与反证复验通过；日志 `v2-followup-tools-before.log`、`v2-followup-tools-dirty.log` 在 TEMP。不代表 Chroma 历史测试已适配 PG。 |
| 合成表格行权限 | 能演示 | 同一混合表检索正文、模型上下文、来源摘录均按既有行权限裁剪，财务经理仅200且来源只含指定CSV，管理员全范围1310。`app/rag/row_scope.py::project_spreadsheet_hit` 与检索入口已修；撤下后越权旧问题重现，装回通过。 |
| 报告内容与来源 | 不能演示（完整质量） | 历史经理/管理员PDF金额200/1310、来源及嵌图正确，但10-12逐页复核正文仅统计摘要，缺分析、图注随机PNG名、结束页近空白；缺少裁切不等于报告合格。待修 `app/agents/tools.py::_export_report` 与 `app/tools/export.py::generate_pdf_report`。 |
| 单分类柱图布局 | 不能演示 | 财务经理在报告档生成部门汇总图，单柱须不超过绘图区宽35%、留白且标注可读，PDF和浏览器分别验；不得加入其他部门数据。待修 `app/tools/chart.py::bar_chart`，旧财务PDF保留作反例。 |
| 合成材料与部门对照 | 能演示 | 6份原输入哈希不变；本轮制度/无依据拒答/版本/OCR750和751/Word350×3/缺条件补问六项全通过，另换问法核验实际费用补问；财务/管理员八项业务对照通过。合成账号不等于真人，入口仍为费用试用资料中的 `合成验收-2026-10-10`。 |
| 记忆随权限变更隔离 | 能演示 | 真实PG记忆读回本部门200；旧命名空间、改部门、改角色均不召回旧内容。`app/agents/nodes.py::_scoped_memory_user_id` 修复；四项实测通过，撤下后反证保留。 |
| 分块检索保留原行号 | 能演示 | 权限过滤后保留原始位置；销售自己的后段180元能检索且不从其他片段补行。实际上传混合CSV、真PG四段和销售浏览器对照：撤下丢段及扩段，装回正确；临时数据已删除。产物 `fragment-rollback`、`fragment-restored`。 |
| V2独立计算记录专项 | 能演示 | 管理员在运行详情按稳定计算ID读回真实数据版本、问题/条件、工作表、结果及显式关联成果并下载。PG验证运行中/完成/失败、结果不可覆盖、输入退役保留历史、当前权限收紧；浏览器10条记录与10次异部门403，重建后全内容哈希不变。入口 `app/storage/calculations.py::CalculationStorage`、`frontend/src/components/CalculationRuns.vue`。 |
| 队列完整失败边界专项 | 能演示 | 真实Redis验证并发幂等、租约过期/领取中断恢复、旧执行结果与成果围栏、三次重试死信、不可重试首发终止、终态不被取消改写。真实页面排队取消、处理中取消、3/3失败终态及原因能读出，报告批准后下载、同请求重发仅一份PDF；跨用户同键各自任务，报告登记后崩溃重试复用原成果。入口 `app/common/reliable_queue.py::ReliableQueue`、`deploy/queue_worker.py::_process_reserved`。 |
