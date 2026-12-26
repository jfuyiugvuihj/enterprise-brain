# 企业智脑私有化应用接入实施计划

> **执行方式**　按 writing-plans 的任务拆分方式，由 executing-plans 逐项实施。独立任务具备单独工作树时可按 subagent-driven-development 分工。勾选项只表明施工步骤，[唯一工作队列](../../backlog.md)维护状态、负责人和验收入口。本文编制于 2026-12-23。

**目标**　第二家企业在断公网的环境里，用同一份安装包接入自己的知识库和 Odoo 18。管理员改配置即可完成标准场景，员工在原系统看得到可追溯的结果，撤权后不会再获得新内容。

**架构**　保留管理员入口和现有业务接口。门户、兼容聊天接口、插件、Webhook 负责转换输入输出，共用一套权限策略、检索和业务判断。同步数据另走只读连接器，模型不直接连接客户数据库。

**技术栈**　FastAPI、LangGraph、Ollama、PostgreSQL + PGVector、Redis、Vue 3、Docker Compose。每家企业独立部署，客户持有数据和密钥。

## 一、交付节奏与人员

首选试点是**另一套 Odoo 能否不改代码完成接入**。第 1 周先证明能复装现有插件，第 4 周交付内网问答，第 8 周用陌生配置检验整套接入。达到试点目标后，可先交付前两阶段，数据源和其他软件分批上线。

| 交付节点 | 负责人安排 | 可交付范围 | 验收不通过时 |
| --- | --- | --- | --- |
| 第 1–4 周 · 内网问答 | A 主做身份、检索与协议，B 主做复装、管理端和门户 | 一份受限知识库，内网页面和一款本地客户端共用，撤权可验证 | 保留站内入口，关闭新增发布渠道 |
| 第 5–8 周 · 复用接入 | A 主做制度日期、事件与写回，B 主做 Odoo 配置和映射 | Odoo 18 标准插件、通用事件接口、两套配置及操作说明 | 保留原单据和旧插件，停用新规则，回到人工复核 |
| 第 9–13 周 · 自动取数 | A 负责同步与查询，B 负责来源配置、权限及对账 | 共享目录、Nextcloud、PostgreSQL 和 MySQL 只读视图 | 暂停有问题的来源，权限不确定时隐藏相关结果 |
| 第 14–18 周 · 推广交付 | A 负责执行、隔离与离线包，B 负责工单、流程配置与复装 | Zammad 内部建议、受控流程、离线目录、只读分析助手 | 分连接器禁用，回退到上一个已验证组合 |

**估算条件**　按两名全职开发估算，A 偏后端与权限，B 偏产品接入与前端，双方交叉验收。每人每周 4 天开发、1 天联调和修正。首轮 8 周共 80 人日，其中 64 人日开发、16 人日联调。全程 18 周共 180 人日，已含首轮。按启动后的工作周计算，不代表承诺日期或实际人名分工。假定试点有本地模型、离线镜像、授权测试账号和两套隔离实例。第 1 周核实版本及环境，第 4、8、13 周用实测重估。遇到阻塞，先顺延其他连接器，不能压缩隔离和撤权测试。

**范围边界**　首次适配新产品可能需要开发。已有插件且版本兼容时以配置为主。只有事件推送、没有回写能力时提供结果查询。没有接口或扩展点时只交付独立内网页面或授权导入，不承诺自动回写。首版排除公有云渠道、任意脚本节点、对外发送、自动审批和付款。Gitea、Mattermost 作为可选扩展，在首个实际需求确认后各自估算，不计入 18 周。

**试点接入成本怎么量**　下表是验收目标，尚无实测耗时。每条路径都记录操作人员、宿主版本、源码差异、首次成功时间、求助次数及失败原因。将采购、环境准备和首次适配开发单独计时，避免隐藏客户成本。

| 客户现有条件 | 首选方式 | 客户要做的事 | 首轮验收目标 |
| --- | --- | --- | --- |
| 有兼容聊天客户端 | INT-07 | 管理员配置内网地址，用户绑定个人凭证并选择助手 | 10 分钟内问到有出处的答案，零源码修改 |
| 门户可配置内嵌页 | INT-06 | 管理员指定允许站点、放入嵌入地址并验证登录 | 30 分钟内完成一次提问和退出，若需改页面则单列 |
| 有兼容的 Odoo 18 | INT-15 | 安装插件，选类别、触发方式和凭据 | 60 分钟内收到正确建议，零源码修改 |
| 自研软件能发事件 | INT-11 至 13 | 配置签名、映射、回执或回写目标 | 两种输入得到同一业务结果，记录是否需要中间服务及耗时 |

## 二、施工前先核对的现状

| 现有入口或文件 | 已知条件 | 施工决定 |
| --- | --- | --- |
| `frontend/src/components/ExternalApps.vue`、`frontend/src/router/index.js` | `/admin/apps` 已有注册、查询和撤销 | 从此入口增加发布与连接配置，沿用单次展示密钥、只读提示和管理员守卫 |
| `app/common/open_platform.py::verify_open_request`、`app/api/v1/open_platform.py::open_query` | 应用签名和员工身份是两回事。`X-Open-User` 是自报字段。`query` 查指标定义，部分接口不按部门筛选 | 给知识问答单设 `knowledge.ask`。不把旧权限升级为问答权，不用旧指标接口代替受限检索 |
| `app/main.py`、`deploy/nginx.conf`、`deploy/nginx.https.conf.example` | 现有应用路由逐项分流，前端代理已有 `/api/` | 新入口逐项校验认证方式。兼容客户端单独代理两个明确路径，禁止放开整段路径 |
| `app/api/v1/chat.py::chat`、`app/rag/retrieval_pipeline.py::RetrievalPipeline.search_for_principal` | 有站内问答及按主体检索 | 提取共享服务，复用权限过滤和原文版本。禁止服务端借管理员令牌转发 |
| `app/api/v1/open_platform.py::open_approval_preview`、`app/approval/assistant.py::resolve_standard_from_knowledge_base` | 解析层已有费用日期和版本参数，当前开放入口未传日期 | 保留老客户行为。新插件使用明确日期和版本证据，重叠时转人工 |
| Odoo 18 的 `addons/brain_expense/expense.py` | 插件在仓库外，类别、地址、币种和预审类型有固定值 | 首周只迁入三份源码，排除环境文件、注册凭据、客户数据和容器卷 |

本轮仅安排实施。工作区有未提交改动，演练站 Compose 目录 `output/role-ux/chengchuan-rebuilt/.venv/var/ebupgrade18/fix1220` 中的 `app/main.py` 和 `app/api/v1/chat.py` 与当前工作区文件不同。目录差异不能证明运行镜像内容。INT-01 先核对实际镜像、入口、部署配置和工作树，再确定隔离基线。演示插件定位于本机用户目录下 `.codex/visualizations/2026/12/21/01a29698-9aa3-7e61-886b-3f01d236a0a8/odoo-expenses/addons/brain_expense/`。不得将该临时路径作为交付依赖。

## 三、各阶段共用的验收条件

- **不出内网**　模型、嵌入、重排、OCR、静态资源、队列和更新包全在客户侧。关闭远程回退、外部遥测和在线更新。运行网络默认禁止公网出口，连接仅允许管理员确认的内网服务。试验在独立网络中进行，不改变用户主机网络。检查出口与 DNS 记录，任何业务数据外发或未说明的公网连接尝试都要查清。
- **先认人，再查资料**　员工访问取应用、发布范围、已验证员工和源对象权限交集，密级取各自上限的最小值。仅有应用身份时只开放管理员指定的服务范围。未映射或失效的员工不能降级为服务身份。客户端传来的姓名、部门、模型名和历史消息都不构成授权。
- **撤权后止用**　每次访问、回源、返回引用及流式续传前复核有效授权。在途失权停止后续输出并失效缓存。历史页重新打开时按当前权限过滤。已发送给外部软件的信息可能被保留，不能承诺远端抹除。回写默认只给结论和受控链接，敏感正文不落业务备注。
- **最少记录**　日志只保留请求号、应用、受控主体标识、动作、版本、时长、结果及拒绝原因。密钥进客户控制的密钥存储，配置引用密钥编号。导出模板、截图、代理日志和错误响应不得出现密钥、令牌或原文。
- **验收证据**　遵循[项目约定](../../../项目.md)。新界面先用脱敏数据出桌面和窄屏目标图，评审后实施。主控从菜单走真人物流程，查第二页、搜索、键盘、撤销、失败和返回。至少核对 1440×900、390×844，密集控件再查 320 和 768。实体机与模拟分别记。每单保留链路、数据、内容、呈现四项结果，截图、回执、审计号放同一次走查目录。
- **变更顺序**　同一文件单人修改。A 统一处理路由、迁移与共享契约，B 统一处理菜单和页面入口。SQL 遵循 `migrations/README.md`，登记 `migrations/manifest.json`，新列兼容上一版本。独立工作树按单合入，先补能复现业务偏差的用例，再实现、定点复验和提交。涉及后端按仓库约定重建、重建容器并演练回退。命令失败先留现场，定位和修复后只重验受影响路径。

## 四、第一阶段 · 从已有授权到内网问答

**首十个工作日**

| 时间 | A 负责 | B 负责 | 当天留下什么 |
| --- | --- | --- | --- |
| 第 1 天 | 核对镜像与两份工作区差异，确认隔离数据与授权 | 清点插件三份源码、Odoo 版本和安装依赖 | 可重建版本清单，记录实际差异 |
| 第 2 天 | 固定注册、撤销、旧接口返回及部门边界 | 在独立实例安装插件，替换测试凭据 | 一笔可追溯的历史基线，未触碰原演示单 |
| 第 3–4 天 | 设计发布范围、个人凭证和服务身份，确定接口样例 | 走管理员操作路径，出发布、撤销、只读及错误状态目标图 | 双方核对同一份权限矩阵和示例响应 |
| 第 5 天 | 验证重启、只读存储与旧授权 | 另一人按说明重装，检查包内无客户配置 | 结束 INT-01、02，按实测校正工期 |
| 第 6–7 天 | 建立发布与主体绑定，先验拒绝路径 | 完成范围选择、预览、禁用和凭证交付流程 | 无权用户在预览与接口均看不到受限标题 |
| 第 8–9 天 | 接入受限检索，校验缓存隔离和在途撤权 | 接真接口核对桌面、手机和换账号返回 | 同一问题的授权与拒绝结果可追溯 |
| 第 10 天 | 复核旧接口兼容和撤权 | 从管理菜单重走首次发布，确认失败恢复 | 结束 INT-03、04，锁定第 3 周问答契约 |

### 第 1 周 · INT-01、02

- [ ] INT-01 在 `tests/test_open_platform.py` 补演练应用重启后继续有效、撤销后跨进程拒绝，以及只有 `query` 的老应用不能提问。先保存旧返回样例，再把新增授权项和迁移说明写进 `docs/api/contract-v1.md`。只读注册表不得误报成功。
- [ ] INT-02 将 `__init__.py`、`__manifest__.py`、`expense.py` 纳入 `integrations/odoo18/brain_expense/`。保留原安装名。新建 `integrations/odoo18/README.md` 列出依赖、离线安装、停用、旧备注保留和凭据配置。隔离网内给旧服务地址提供内部别名，验证员工新建、修改、提交后主管看得到预审，不产生付款。

### 第 2 周 · INT-03、04

- [ ] INT-03 新增 `app/integrations/access.py`、`app/api/v1/publications.py`、`migrations/0048_integration_publications.sql`（落地前核对序号）。发布记录含应用、助手、渠道、资料范围、身份模式、权限版本与启停。用 `app/common/authorization.py` 复核，员工凭证经站内登录或可信内网单点登录签发，限定发布对象、主体和有效期。服务身份不读个人会话。撤销时轮换授权版本，缓存键包括应用、员工、权限版本和知识版本。
- [ ] INT-04 扩展 `frontend/src/components/ExternalApps.vue`，新增 `frontend/src/components/integrations/PublicationEditor.vue`。`POST /api/v1/apps/{app_id}/publications` 默认创建停用草稿，管理员核对范围后启用。未知权限、空范围和已撤销应用拒绝启用。`tests/test_integration_access.py` 覆盖同名跨部门、伪造员工字段、旧凭证、过期和停用。页面同时显示实际生效范围与拒绝原因。

### 第 3 周 · INT-05、06

- [ ] INT-05 新增 `app/integrations/knowledge.py`、`app/api/v1/open_knowledge.py`。`POST /api/v1/open/knowledge/ask` 由新权限控制。复用 `app/agents/orchestrator.py` 中本地问答和按人检索逻辑，只准读文档，禁止工具写入。先过滤范围再召回，引用重新鉴权。空范围直接拒绝，不能把空列表传成全库。模型不可用明确告知，禁止回退外网。
- [ ] INT-06 新增 `frontend/src/components/integrations/EmbeddedAssistant.vue` 与 `/embed/:publicationId`。只允许指定内网来源嵌入，采用一次性交换凭证或已有站内会话。退出、切换账号和撤销清理本地状态。禁止将长期密钥放入链接或网页。若宿主禁止嵌入，提供同权限的独立内网页面。先对接发布接口，收到 INT-05 后同周联调。

**问答契约样例**　下列为隔离验收数据。主体从凭证解析，应用不能指定要借用的用户。无适用证据返回 `insufficient_evidence`，不得编造来源。

```json
{"publication_id":"travel-reader","question":"市内交通费每天最高多少元？"}
```

```json
{"status":"answered","answer":"每天最高150元。","citations":[{"document_id":"policy-city","version":3}],"request_id":"ask-015"}
```

### 第 4 周 · INT-07、08

- [ ] INT-07 新增 `app/api/v1/openai_compat.py`，代理 `GET /v1/models` 和 `POST /v1/chat/completions`。仅枚举本人已获授权的助手。用独立的可撤销 Bearer 凭证复用 INT-05，禁止复用管理密钥。首版支持文本、普通响应、流式增量和结束标志，不支持的工具调用与多模态显式拒绝。选一款自托管客户端（优先 Open WebUI）验证可配置性，禁止共享员工凭证。
- [ ] INT-08 在 `frontend/src/components/integrations/InvocationLog.vue` 按请求号查原因。`tests/test_integration_access.py` 和 `tests/test_openai_compat.py` 校验权限缩小、客户端断开和模型不可用。管理员撤权时分别检查正在输出的回答、旧引用、再次提问和第二账号。断公网后从菜单完成内嵌页和客户端两条路径。

## 五、第二阶段 · 让另一家企业用同一个插件

### 第 5 周 · INT-09、10

- [ ] INT-09 扩展 `app/api/v1/open_platform.py::open_approval_preview`，新契约传 `expense_date`，按发生日调用 `resolve_standard_from_knowledge_base` 并取版本详情。日期取业务当地日，金额按十进制定点处理。新插件要求唯一有效制度，否则返回 `manual_review` 与原因，不能虚构限额或以 0 代替未知。旧调用省略日期时保留当前行为并注明口径。增加 `tests/test_open_expense_dates.py`。
  - 新连接固定使用知识库模式，拒绝调用方传入限额。按日查版显式传入 `include_details=True` 和 `expense_date`。现有 `_precheck_policy_versions` 补查历史时只遍历 TXT、Markdown 且每个文件最多 20 个版本。首轮只承诺受控文本制度。覆盖旧版超过窗口、当前版未召回、PDF 旧版缺失三种样例，不能确认覆盖完整就提示人工核对。
- [ ] INT-10 在插件新增 `models/settings.py`、`views/settings.xml`，维护公司、内网地址、密钥引用、类别对应关系、币种、触发时点和备注方式。首版只承诺人民币市内交通，其他类别或币种显示不支持，不能套用交通标准。试连只做只读校验，禁用后单据仍可人工办理。

**容易漏掉的验收**　旧演示第 2、3 版都声明同一个生效起点，不能拿旧备注证明按日选版成功。另建两套脱敏制度，保留旧演示库原样。

| 在隔离实例操作 | 新预审应显示 |
| --- | --- |
| 市内交通 160 元，费用日 12 月 22 日，旧版截至当日，限额 80 元 | 引用旧版，超 80 元 |
| 同金额，费用日 12 月 23 日，新版当天生效，限额 150 元 | 引用新版，超 10 元，原单备注未改 |
| 同日同单两笔 70、90 元，新版有效 | 按合计 160 元判断，超 10 元，不跨单声称全日汇总 |
| 同一日期两份有效制度冲突、缺日期或查无依据 | 提醒人工核对，列明原因，不建议放行 |
| 制度变更、撤销授权或服务离线 | 新请求按新权限与版本处理，旧单保留历史标识，失败不能显示合规 |

### 第 6 周 · INT-11、12

- [ ] INT-11 新增 `app/api/v1/integration_events.py`、`app/integrations/receipts.py`、`migrations/0049_integration_receipts.sql`。`POST /api/v1/integrations/events` 校验独立事件权限、签名、时间与防重标识。以应用、连接和事件号唯一落库，重复且内容相同返回原回执，内容不同返回冲突。`GET /api/v1/integrations/receipts/{id}` 只向所属应用返回授权范围内结果。保留原 HMAC 协议兼容，不开放匿名入口。
- [ ] INT-12 新增 `app/integrations/mapping.py`、`frontend/src/components/integrations/MappingEditor.vue`。只支持选字段、枚举、单位及日期格式，禁止任意代码和表达式。用两种来源样例验证等价映射。预览不落业务单，来源员工编号先做可信绑定，部门字段只用于核对。映射变更留版本，可回退。

```json
{"event_id":"trip-51-r1","source_id":"trip-51","revision":1,"payload":{"money":"160.00","type":"市内交通","date":"2026-12-23","currency":"CNY"}}
```

第二份样例用 `amount_fen=16000`、`expense_code=CITY`、`spent_on=20261223`，配置分转元、类别与日期格式，输出同一笔 160 元预审输入。省略单位和日期格式必须拦截。两个样例用不同事件号试跑。

### 第 7–8 周 · INT-13、14、15

- [ ] INT-13 在 `app/integrations/delivery.py` 复用 `app/common/reliable_queue.py`。回执区分已接收、预审结束、已写回、状态待核实和人工处理。写回目标固定为管理员配置的内网端点，不接受请求方指定任意地址。超时后按外部单号、修订号和回执查证。无法查证就停，不重复写。无回写能力时仅提供回执查询。用 `tests/test_integration_delivery.py` 验并发、旧修订晚到、同号异文、停权及未知结果。
- [ ] INT-14 改造插件 `expense.py`，继续使用同步费用预审，不同时投递同一事件。提交时按报表、日期、费用类别及币种分组，显示制度版本与人工建议。按修订号去重，已更改单据不得写入晚到的旧判断。员工与主管两种身份走完新建、改金额、提交、查看、服务中断及撤权。
- [ ] INT-15 在两套隔离的企业智脑和 Odoo 18 使用**同一插件包**。甲使用类别 EB-CITY、标准 80 元，乙使用另一个类别编号和标准 150 元。改地址、密钥引用、映射和知识范围，不编辑源码。核对安装包摘要、160 元对应的 80 与 10 元差额、拒绝跨实例凭证。再用内网 Node-RED 检验通用事件收发，分别记录插件复装和事件适配结果。

**第 8 周是否值得推广**　计时从管理员拿到已准备好的实例、离线包和账号开始，到主管读到正确备注为止。记录安装、授权、映射、首笔成功各段耗时，另记环境准备与求助次数。目标为无需开发者操作、零源码修改、60 分钟内完成。超时记录卡点再决定下一轮范围。只验证了一个版本就只声明该版本兼容。

## 六、第三阶段 · 从客户内网持续取数

每周由 A 交付一个可运行的来源适配或权限行为，B 在 `frontend/src/components/integrations/SourceManager.vue` 交付对应配置、同步状态、上次成功时间和失败恢复。先用隔离数据验证下表，不能把源数据复制到开发机。数据源凭据和业务应用密钥分开管理。

| 周次与任务 | 主要落点 | 解锁下一步的可观察结果 |
| --- | --- | --- |
| 第 9 周 INT-16 | `app/integrations/sources/files.py`、`app/documents/catalog.py`、`app/api/v1/chat.py::_publish_uploaded_document_pg` | 只读挂载指定目录。以来源、稳定对象标识和版本去重，文件名只用于显示。两目录同名文档各自检索，改一份只新增一个版本，不重复建索引 |
| 第 10 周 INT-17 | `app/integrations/sources/sync.py`、`app/scheduler/jobs.py`、`app/rag/retrieval_pipeline.py` | 先取来源与本地权限交集。不明权限、访问被拒或授权失效先隔离，恢复后从检查点继续。改名保留身份，删除停止召回，历史成果不级联删除。停服务再恢复不重入 |
| 第 11 周 INT-18 | `app/integrations/sources/nextcloud.py` | 内网 Nextcloud 指定目录试同步。校验权限映射、改名、增量和游标失效后的全量对账。无法获得可靠的个人授权时只接专门授权的共享目录 |
| 第 12 周 INT-19 | `app/integrations/sources/postgres.py`、`app/storage/datasets.py` | 只读账号及获批视图，参数化固定查询，数据库限制行列、时长和行数。用已知合计对账，拒绝写入、敏感列和越部门读取，模型不得生成自由 SQL 直送源库 |
| 第 13 周 INT-20 | `app/integrations/sources/mysql.py`、`tests/test_integration_sources.py` | 复用视图与数据集契约。相同样例在两种库得到同样的币种、精度、日期和空值处理。断连显示数据截至时间，不能将历史值标成实时值 |

- [ ] 第 13 周交付前，让资料员在源目录换版，等待正常同步后由员工从问答入口、主管从 Odoo 核对同一制度版本。撤销资料权限，检查搜索、旧链接、引用和新预审。检查源侧断开、权限判定和历史结果可见范围，分别记录同步延迟与失权生效时间。

## 七、第四阶段 · 换一种软件复用并离线交付

| 周次与任务 | 主要落点 | 验收操作 |
| --- | --- | --- |
| 第 14 周 INT-21 | `app/integrations/connectors/zammad.py`、`tests/test_zammad_integration.py` | 在自托管 Zammad 新建工单，受权客服查看带制度引用的内部建议。客户账号看不到内部建议。自身写回不再触发机器人。无可靠可见范围时仅给受控链接 |
| 第 15 周 INT-22 | `app/integrations/flows.py`、`frontend/src/components/integrations/FlowEditor.vue` | 仅组合已授权的事件、映射、只读能力与回写目标。用同一套步骤配置工单和报销。先预览，启用后可暂停、按版本恢复，禁止循环和跨应用调用 |
| 第 16 周 INT-23 | `integrations/catalog.json`、`frontend/src/components/integrations/ConnectorCatalog.vue` | 只展示本地已核验包，显示适用版本、所需权限和已验证功能。安装前检查完整性、来源与兼容性。旧版本可恢复，停用停止事件和新同步 |
| 第 17 周 INT-24 | `app/integrations/knowledge.py`、`app/agents/orchestrator.py`、`tests/test_published_agents.py` | 发布只读经营分析助手，只允许已授权的查询与计算工具。每次工具调用独立核权。用两部门对照数据核算，拒绝未经授权的写入、下载、外发和审批 |
| 第 18 周 INT-25 | `deploy/README.server.md`、`deploy/offline-integrations.yaml`、`docs/api/contract-v1.md` | 第二名实施人员在干净隔离主机按手册离线安装，导入本地镜像、模型和连接器，重启、撤权、备份恢复和回退。核对版本、出口日志和原业务单据 |

- [ ] 发布前交付安装包、兼容清单、字段模板、最小调用样例、权限矩阵、脱敏日志定位方法、回滚手册和实际接入耗时。分别标明哪些只需配置、哪些需安装插件、哪些仍需开发。未验证的软件版本不得列入可交付清单。

## 八、联调顺序与放行

**依赖读取方式**　待办中的前置编号指正式联调依赖。可先做不冲突的设计、测试样本和本地配置。INT-06 的真实回答依赖 INT-05，INT-08 的最终撤权验证依赖 INT-07。先过 INT-15 再扩展来源及第二种业务软件。角色 A 和 B 代表拟分工，实际领取与状态只记在待办表。

**每次验收的顺序**

1. 在隔离工作树和独立测试库中写能观察到业务差异的用例，确认首次偏差来自目标行为。仅在已有授权的隔离环境运行下列命令。新测试文件创建后再执行相应命令。示例按仓库根目录执行，其他工作树仍引用主树解释器。
2. 只实现本单需要的改动，记录目标、版本和预期变化。定点复验。按项目要求验证合入前后两态，主控对真实模型、容器、页面和单据亲验。测试成功不能单独证明可交付。
3. 用例有偏差先暂停该场景，记录首次偏差、角色、请求号、单号和截图。提交失联先核实外部单据。不要通过刷新、换账号或重复提交规避失败。
4. 关闭新增渠道或回退独立插件，确认旧接口和原单可用。涉及后端按 `AGENTS.md` 演练回退、重建及恢复，保留授权与审计记录。不得通过恢复旧凭据让已撤销应用重新生效。未通过的渠道保持关闭。

```powershell
# 旧应用权限与预审基线。预期原部门限制、权限上限及判断依据仍成立
.venv\Scripts\python.exe -m pytest -q tests/test_open_platform.py tests/test_r71_open_department_convergence.py tests/test_r482_registered_ceiling_is_the_ceiling.py tests/test_r75_standard_source_single_source.py
# 管理菜单。预期只有管理员可访问
npm --prefix frontend test -- src/router/__tests__/r316-admin-entry.test.js
# 第一阶段。预期同一资料跨渠道结果一致，失权后两个入口均拒绝
.venv\Scripts\python.exe -m pytest -q tests/test_integration_access.py tests/test_openai_compat.py
# 第二阶段。预期日期重叠转人工、重复投递只有一个结果
.venv\Scripts\python.exe -m pytest -q tests/test_open_expense_dates.py tests/test_integration_delivery.py
# 第三、四阶段。预期撤权无残留、工单无外发、分析无越权写入
.venv\Scripts\python.exe -m pytest -q tests/test_integration_sources.py tests/test_zammad_integration.py tests/test_published_agents.py
```

**单项结论**　每个连接器分别写明验证过的版本、谁操作、在哪里看到什么、是否动了客户源码、耗时、剩余限制和证据路径。以未被口头指导的第二名操作员能否完成为准，不把单机演示当成跨企业验收。
