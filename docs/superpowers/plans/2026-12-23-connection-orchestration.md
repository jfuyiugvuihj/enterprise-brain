# 统一应用连接管理与可视化工作流编排实施计划

> 评审稿 · 2026-12-23。仅制定计划，待用户确认后开始开发。执行时按 executing-plans 在同一会话逐项实施，默认不派子智能体。勾选框用于导航，进度与验收证据只记在[项目待办](../../backlog.md)。

**目标**　企业 IT 完成一次内网部署后，管理员可从「外部应用管理」添加真实连接、测试并授权，拖拽组合多个系统，查看逐步试算结果，发布、暂停和恢复流程。业务人员继续使用原系统。

**架构**　保留应用身份、知识助手、现有插件和回执协议。把服务器文件中的来源逐类迁入可管理的连接，画布提交受约束的流程定义，后端验证后调用已有业务逻辑。所有配置、凭据、模型、队列、审计和静态资源留在本企业。

**技术栈**　Vue 3、项目现有 UI 组件、FastAPI、PostgreSQL、PGVector、Redis、本地 Ollama、Docker Compose。画布优先验证可离线打包的 Vue Flow，依赖与许可核对通过后锁定版本。未通过则使用 Vue + SVG 和同一套步骤列表。

## 一、验收时管理员要能做到什么

在一台干净的企业内网服务器上，从已有菜单进入。验收人员只拿到手册、可用的业务账号、允许连接的地址及脱敏样例。标准接入过程不打开终端、不改环境变量或源码、不重启智脑。每个动作都要能看到业务结果。

| 角色 | 首次准备 | 后续能独立完成 |
| --- | --- | --- |
| 企业 IT | 部署离线包，设置内网可达范围、证书、主密钥和备份。建立业务服务账号、授权视图，挂载允许读取的共享根目录。Odoo 安装一次插件 | 新增网段、根目录、信任证书或第三方扩展时负责基础设施变更 |
| 智脑管理员 | 选已有应用身份或在向导中创建，绑定部门、用途和密级 | 添加同类连接、录入或轮换凭据、试连、选资源、编排、试跑、发布、停用、查错与恢复 |
| 资料负责人、复核人 | 确认资料与发布范围，指定内部复核岗位 | 批准新制度版本、复核待写入结果、处理无法确认的单据 |
| 员工或客服 | 使用本企业身份及原业务系统 | 在原工单、报销单或智脑经营助手中查看有依据的结果，无需知道服务密钥 |

**首条演示**　客服管理员从空连接列表添加 Zammad，选择「差旅工单组」，绑定服务端知识助手。从工单列表按展示单号选择来信，画布生成「读取来信 → 查制度 → 检查引用 → 人工确认 → 写内部备注」。试运行后原单无变化，发布并确认后同一张工单恰好新增一条内部备注，客户仍不可见。第一个可用版本允许手动选单，自动触发单独验收。

**最终演示**　同一企业至少有三个实际连接。管理员把 Nextcloud 的财务制度、智脑知识助手、Zammad 和自研 OA 组合起来。文件同步和工单处理分成两个触发流程，通过已批准的资料范围衔接，避免文件更新导致批量重写旧工单。

~~~mermaid
flowchart TD
  NC[Nextcloud 财务共享目录] --> S[定时同步与版本比对]
  S --> R[资料负责人核准新版]
  R --> KB[财务服务端知识助手]
  Z[Zammad 新客户来信] --> Q[读取获准工单]
  Q --> A[查制度并核对引用]
  KB -.仅用已发布版本.-> A
  A --> C{有有效依据吗}
  C -->|有| H[复核建议与目标工单]
  C -->|无| M[进入人工处理，不写入]
  H -->|通过| N[写回原工单内部备注]
  H -->|退回| M
  N -->|已核实写入且另有授权| OA[内网 OA 接收工单号和处理状态]
~~~

第二个场景用费用表单验证复用。OA 推送 16000 分，转换为 160 元，按发生日查到 150 元限额，超额 10 元进入人工复核。改为 120 元限额，超额变为 40 元，不改流程代码。Odoo 原插件仍能按原协议同步预审，费用审批和付款始终留在业务系统。

## 二、把功能放到管理员找得到的位置

保留 `/admin/apps` 和已有入口。首屏增加「添加连接」「新建工作流」两项主操作。旧八个页签的功能全部可达，保留旧入口跳转和已保存配置。

| 页面 | 管理员看到与点击的内容 | 离开、失败和恢复 |
| --- | --- | --- |
| 连接管理 | 按应用类型、部门、状态检索。显示连接名称、用途、最近试连、最后业务成功时间、依赖流程数。详情列出谁在用、可读范围及可写目标 | 无连接时从模板开始。停用前列依赖，取消不变。失联与被停用分开显示 |
| 添加连接向导 | ①选模板和调用方向 ②填写地址、认证或密钥引用 ③只读测试，选择工单组、目录、视图、事件或接口动作 ④勾选部门与读写范围 ⑤核对摘要并启用 | 失败回到具体字段，保存非敏感草稿。凭据不回填，取消清除临时值。启用后可直接「用此连接建流程」 |
| 工作流列表与模板 | 从空白、客服、费用、目录同步、经营汇总模板创建。可按连接过滤，复制为草稿，查看版本和运行记录 | 同名显示部门和来源。复制不复制密钥和发布授权 |
| 流程编辑器 | 左侧节点库，中间画布，右侧配置，底部试运行。拖线或点选下一步，搜索资源，选上一步输出字段。撤销、重做、缩放、定位错误、草稿自动保存 | 保存冲突显示变更人与版本，允许另存。返回列表保留页码与筛选。窄屏改用步骤列表、分支卡片和全屏配置，不依赖拖拽 |
| 发布与复核 | 展示每一步读取什么、发往哪里、以谁身份、哪些字段会离开原系统、与上一版的差异。逐项确认高影响动作 | 试运行永不写外部系统。发布本身不重放历史。审批超时、目标变化或被撤权均停止写入 |
| 运行记录与待处理 | 按业务号、应用、部门、结果、时间找运行。显示逐步耗时、脱敏输入输出、引用版本、原单链接、负责人、下一步。复核直接进入「待办事项」 | 支持取消、查证、从安全步骤恢复。无权时隐藏标题与原文。状态未知先查原单，禁止一键全量重跑 |

**界面验收先行**　开发前基于[现有流程页](../../../output/playwright/int23/final/answer.png)和[连接器页](../../../output/playwright/int23/final/vm103/vm-restored.png)，用 ImageGen 生成并评审桌面、窄屏目标图。覆盖列表、向导、画布、节点配置、试跑、发布差异、复核、故障与返回，含等待、空数据和授权变化。使用合成示例。实现后在 1440×900、390×844 和密集控件 768、320 宽度核图，从第 2 页用键盘完成选取和返回。实体设备与浏览器模拟分开记录。

## 三、支持哪些连接

| 类型 | 在智脑前端配置 | 必须满足的外部条件与验收结果 |
| --- | --- | --- |
| Zammad | 内网地址、令牌、工单组、读取来信及内部备注权限、人工或来信触发 | 服务账号限指定组。按展示单号查找并核对内部 ID，只处理客户新来信，禁止公开回复和自身触发 |
| Nextcloud／共享目录 | WebDAV 地址、账号、应用密码、授权文件夹或既有只读根目录、部门、密级、周期 | 仅接专门授权目录，不推定每个员工的个人权限。换版、改名、移出、停权均要重新核权 |
| PostgreSQL／MySQL | 主机、端口、库、只读账号、证书引用、已批准视图、部门和指标 | DBA 预建只读视图，先沿用 eb_ledger 契约。对账 4 笔 99.30 元，断连不展示旧值为实时值。不接受自由 SQL |
| Odoo 18 | 选公司、应用、部门、费用类别、触发时机和内部备注位置，生成短时配对码，查看插件连通和样例预审结果 | 旧插件继续按原设置使用。新配对需升级我方插件并在 Odoo 确认一次，不能仅从智脑远程安装。首版延续人民币市内交通费 |
| 自研 OA／通用 HTTP | 登记受控内网服务，配置允许的固定路径、方法、认证、字段映射、回执和响应校验。可选有签名的入站事件 | 对方必须提供相应操作。无写接口只给查询回执。无事务号或无法核实写入的操作默认人工处理 |
| 门户和知识助手 | 复用已发布的员工入口、服务端助手与资料版本 | 区分员工身份和服务身份。个人凭证不能用于后台共享，禁止把应用密钥放进浏览器页面 |

保留「连接器」用于离线包与能力版本管理。「连接」代表具体企业系统实例，允许同类多个实例。「应用授权」控制谁能调用什么。添加连接向导贯通三者，避免把安装本地能力误报为已连通外部系统。

## 四、工程边界与数据契约

### 4.1 复用清单

| 现有实现 | 改造方式 |
| --- | --- |
| `frontend/src/components/ExternalApps.vue`、`frontend/src/router/index.js` | 保留入口和管理员守卫，增加可深链的连接、流程、运行详情。沿用现有搜索、对话框和反馈组件 |
| `app/api/v1/open_platform.py`、`app/common/open_platform.py` | 保留应用签名、撤权和旧费用预审。入站凭证与访问第三方的出站凭据分开 |
| `app/integrations/sources/files.py::configured`、`sources/views.py::configured`、`connectors/zammad.py::configured` | 后两个路径相对 app/integrations。替换来源解析入口和各次调用读取凭据的位置。兼容 BRAIN_DIRECTORY_SOURCES、EB_LEDGER_VIEWS 和 EB_ZAMMAD_CONFIG |
| `app/integrations/flows.py::resolve`、`live`、`switch`，`app/api/v1/managed.py` | 旧费用、工单、经营模板可只读打开，显式复制为新草稿。新旧共用动作实现和授权检查。按触发器登记唯一活动归属，禁止新旧双消费 |
| `app/integrations/ticket_runs.py`、`knowledge.py`、`access.py`、`published_agents.py` | 保留工单原文变化核对、可见原文校验、引用及只读经营复核。助手输出不能决定写入对象、连接地址和权限 |
| `app/api/v1/integration_events.py`、`app/integrations/mapping.py`、`receipts.py`、`delivery.py` | 保留原有签名事件及「领取、写入、确认」协议。原 ExpenseEvent.connection_id 仍是映射标识。新增连接实例使用 binding_id，避免混淆 |
| `app/integrations/sources/sync.py::scan`、`deploy/scheduler.py` | 同一来源复用排他扫描、游标及隔离机制。新调度接管后禁用相同来源的旧定时入口 |

### 4.2 数据与接口

新增迁移按当前 0053 顺延。开工时先核实最新编号，按 [迁移规约](../../../migrations/README.md)登记摘要。只增表或列，禁改历史脚本。数据库是配置和运行的事实来源，队列仅传任务标识。

| 迁移文件（拟） | 持久化内容与约束 |
| --- | --- |
| `0054_integration_connections.sql` | 连接实例、不可变修订、应用与动作授权、凭据引用、限时试连证明。旧来源用类型和旧键唯一映射，连接名称不能充当主键 |
| `0055_integration_graphs.sql` | 流程草稿、不可变发布版本、依赖修订、激活指针、试跑凭据。布局坐标与执行内容拆分。修改草稿不影响运行中的版本 |
| `0056_integration_runs.sql` | 触发归属、事件收件箱、运行、节点尝试、待办、写入意图和外部回执。按来源、业务对象、外部修订和动作去重，升级流程不得绕过去重 |

以下为拟新增接口，相对 `/api/v1`。明确注册在 `app/main.py`，管理接口沿用管理员权限。待办接口按经办人和部门授权。入站事件单独校验签名，禁止开放整个管理路径。

| 操作 | 请求与返回约定 |
| --- | --- |
| GET、POST /apps/connections | 分页检索和创建草稿。返回 binding_id、类型、修订、凭据是否已配置、状态及摘要。地址按权限显示，不返回密码 |
| PATCH /apps/connections/{id}；POST 同路径下的 /test、/activate、/pause、/rotate | 变更携带 expected_revision。试连返回 test_id、资源摘要、能力、时间。启用必须核对操作者、修订和有效期。轮换先验新凭据，失败保留有效旧版，明确撤权优先 |
| GET /apps/connections/{id}/resources 和 /dependencies | 在当前授权范围内按关键词、游标返回资源及关联流程。目标变更后原选择失效 |
| POST /apps/workflows；PUT /apps/workflows/{id}/draft | 返回 workflow_id、draft_revision。提交节点、边、输入映射、引用与独立布局。并发编辑冲突 409，支持另存 |
| POST /apps/workflows/{id}/validate、/preview、/publish、/pause | 校验错误返回 node_id、字段、业务原因与建议。试跑只读，返回 trial_id、依赖摘要、逐步脱敏结果。发布校验试跑与当前依赖一致，返回不可变版本 |
| GET /apps/runs、/apps/runs/{id}；POST /apps/runs/{id}/cancel、/reconcile | 查询轨迹、取消未执行动作、查证未知结果。对已生效外部动作只展示证据，不自动撤销 |
| GET /workflow-reviews；POST /workflow-reviews/{id}/decision | 复核人看到原单、建议、引用和目标，带修订提交同意或退回。一次性决定，重复点击不重复写入 |
| POST /integrations/events、/integrations/receipts/query；新增 POST /integrations/hooks/{binding_id} | 前两项保持原契约。新增入口仅接收启用的事件类型，校验原始请求、时间窗、唯一事件号及来源身份，落库成功才确认收到 |

**流程定义样例**　以下为拟定格式，符号值指演练资源。画布仅引用已保存资源，后端从当前授权重新解析真实目标。业务数据引用只能选取经声明的字段。

~~~json
{
  "schema": 1,
  "name": "财务客服内部建议",
  "nodes": [
    {"id":"start","type":"ticket.received","binding_id":"support","group":"travel"},
    {"id":"lookup","type":"knowledge.ask","publication":"travel_policy","question":{"node":"start","field":"question"}},
    {"id":"check","type":"condition","input":{"node":"lookup","field":"has_evidence"},"operator":"is_true"},
    {"id":"review","type":"human.review","role":"finance_reviewer"},
    {"id":"write","type":"ticket.internal_note","binding_id":"support","ticket_from":"start","suggestion_from":"lookup","approval_from":"review"},
    {"id":"notify","type":"http.action","binding_id":"office","action":"record_status","fields":{"ticket_no":"start.number","status":"write.status"}},
    {"id":"manual","type":"manual.stop"}
  ],
  "edges":[
    ["start","next","lookup"],["lookup","next","check"],
    ["check","yes","review"],["check","no","manual"],
    ["review","approved","write"],["review","rejected","manual"],
    ["write","verified","notify"]
  ]
}
~~~

### 4.3 后端必须执行的约束

1. **凭据安全**　企业内网受信 HTTPS 下只写录入或引用现有密钥。部署方独立挂载主密钥，使用成熟加密库的认证加密或企业内网密钥服务。数据库只存密文及密钥版本，流程仅存引用。缺少解密能力就停止该连接。浏览器存储、URL、错误、审计、导出及试跑样例不得保存明文。每次轮换、撤销、读取使用均可追踪。
2. **限制目标**　由 IT 一次性定义可访问的业务主机、端口、证书和目录根。解析后与实际连接时核对目标，禁止代理转发、跳转到未授权地址、访问宿主控制接口和元数据地址。通用 HTTP 只允许已登记方法、路径模板和受限 JSON 字段，先提供 GET、POST。不能把任意网址、脚本、SQL 或模型输出当作执行指令。
3. **限制跨应用数据**　每个节点分别核对应用、部门、密级、用户或受限服务身份、来源、资料版本和目标动作。跨系统边必须单独批准字段传输，默认拒绝。首版只允许同部门组合，跨部门走人工交接。工单示例允许 OA 接收单号与结果状态，不传问题、原文、答案或密钥。试跑、审批后、执行前及返回前重新核权。
4. **编排语义**　首版只允许一个触发器、有向无环图、受控条件、互斥分支和人工复核。所有节点必须可达，引用字段必须在当前路径可得。拒绝缺口、回环、并行竞写、无依据写入、绕开人工确认的写入路径。分支首版仅支持金额、日期、枚举、布尔和是否有依据。金额用十进制并声明币种和单位。
5. **试跑与发布**　试跑请求禁止调用外部有副作用的操作，写节点只显示目标及脱敏预览。发布须绑定操作者、流程内容、连接和授权修订、映射版本、资料版本、连接器版本，沿用 15 分钟试跑窗口。授权或目标变化后需重新试跑。还原旧版只复制为草稿，不能复活旧密钥和旧授权。
6. **可靠执行**　收到事件后同一事务保存事件与执行意图，按业务键约束唯一性。消费者以租约领取，逐节点持久化检查点。只读临时故障限次退避，永久错误转人工。外部写前持久化意图，写后保存远端标识并核实。超时或崩溃后先查原单，未知则停，已写入的备注不能因为 OA 通知失败而重写。审批等待释放执行进程，恢复前核对来信、制度与操作人。
7. **停用与隔离**　停用即阻止新触发和在途下一步。已经外发的请求须查证结果。文件来源失权同时禁止旧索引和下载入口继续提供该资料。保留审计，不擅自删改原业务记录。暂停新流程不得静默切回旧路由继续写入。

## 五、实施顺序与验收清单

估算按一名全职开发者、已有隔离环境和可用测试账号计算。每周 5 个工作日，含联调。基准 16 周，预留 2 周处理企业网络、第三方接口差异和首次安装问题。新增厂商专用插件另估。第 4、8、12 周以实际交付和首次成功用时校准，不能用计划周次宣称完成。

| 周次 | 阶段交付 | 进入下一阶段的条件 |
| --- | --- | --- |
| 1–4 | 真实连接与首条可用链路 | 未参与开发的管理员在页面添加 Zammad，用现有流程完成一张真实工单，客户不可见 |
| 5–8 | 来源统一与第一版画布 | 网盘、两种数据库和 Odoo 均能看到真实连接状态。管理员可从空白画布连出可试跑的流程 |
| 9–12 | 可可靠执行的跨系统流程 | 接收真实事件、人工复核、写入原单、OA 接收状态。重复投递、断连与撤权不会造成错误写入 |
| 13–16 | 旧流程迁移与独立交付 | 目录换版、工单、费用、经营查询均有结果对照。独立人员离线复装并回退，按场景签收 |

下列文件为拟定写集。相对路径前缀分别为后端 `app/integrations/`，界面 `frontend/src/components/integrations/`，其他写完整仓库路径。每个编号按「先写对应失败用例 → 补最小实现 → 定点测试 → 真实系统和页面验收 → 单独提交」执行。一个编号包含多个用户动作时按动作拆提交，先交可独立验证的最小步骤。

### A. 管理员从页面添加真实连接

- [ ] **UC-01 · 第 1 周 · 菜单与现场基线**　核实主工作区、1.0.3 交付包、运行容器的差异。以 `frontend/src/components/ExternalApps.vue` 为入口验证旧八页签和已发布流程。建立 `frontend/playwright.integrations.config.js` 与 `frontend/tests/integrations/legacy.spec.js`，只允许指向独立验收环境。完成第二节各状态的目标图评审，保存第一张旧工单与旧报销单作为回归基线。
- [ ] **UC-02 · 第 1–2 周 · 连接登记与凭据**　新增 `connections/store.py`、`connections/credentials.py`、`app/api/v1/connections.py` 和 0054 迁移。提供管理员草稿、修订比较、只写凭据、撤销和依赖查询。用 `tests/test_connection_registry.py` 在隔离 PG 验证重启能读配置、普通员工不可见、响应和审计无口令、失去密钥不回退到明文。
- [ ] **UC-03 · 第 2 周 · 真实只读试连**　新增 `connections/targets.py`、`connections/probe.py`。改造 `connectors/zammad.py` 的来源和凭据读取，复用原工单组核对。分别试正确令牌、权限不足、证书不匹配、超时和旧修订。测试不能写备注，令牌、主机或组变化使旧试连凭据失效。验收文件 `tests/test_connection_probe.py`。
- [ ] **UC-04 · 第 3 周 · 添加与管理向导**　新增 `ConnectionList.vue`、`ConnectionWizard.vue`、`ConnectionDetails.vue`，改造 `ConnectorCatalog.vue`。先打通从选 Zammad 到「用此连接建流程」。验证第二页同名实例、取消换密、错令牌纠正、并发改动、停用依赖提示。见 `frontend/tests/integrations/connections.spec.js`。
- [ ] **UC-05 · 第 4 周 · 首条业务闭环**　改造 `flows.py::sources`、`ticket_runs.py`、`app/api/v1/managed.py` 和 `FlowEditor.vue`。向导带入选中的应用与来源，按单号选择工单。检查真实 Zammad 新来信、试跑、取消、确认、客服和客户两个视角及撤权。记录从首次打开向导到可见备注的耗时，复用 `tests/test_zammad_integration.py` 和新增 `frontend/tests/integrations/ticket.spec.js`。

### B. 接入更多应用并画出工作流

- [ ] **UC-06 · 第 5 周 · 目录与网盘**　改造 `sources/files.py`、`sources/nextcloud.py`、`sources/sync.py`、`app/api/v1/directories.py` 和 `SourceManager.vue`。向导列出授权根目录，选择文件夹、密级与部门。对同名文件、变更、重命名、撤权和暂停逐一验证资料中心、原文、引用和问答。使用 `tests/test_nextcloud_source.py`、`tests/test_integration_sources.py`。
- [ ] **UC-07 · 第 6 周 · 两种数据库**　改造 `sources/views.py`、`sources/postgres.py`、`sources/mysql.py`、`published_agents.py` 与 `LedgerPanel.vue`。前端选择证书引用和获批视图，校验只读权限、必填列与样例合计。财务能查、销售看不到，断开后明确报错，恢复后重新取数。使用 `tests/test_integration_views.py`、`tests/test_published_agents.py`。
- [ ] **UC-08 · 第 7 周 · Odoo 配对**　改造 `integrations/odoo18/brain_expense/` 下的 `client.py`、`models/settings.py`、`views/settings.xml`、`expense.py`、`__manifest__.py`。新增 `connections/odoo.py` 和 `OdooPairing.vue`。管理员生成一次性码，Odoo 管理员确认目标公司，插件经受信内网通道领取限定配置，显示两端一致的版本及最后握手。码过期、二次使用、串公司均拒绝。旧插件保留手动配置，不能冒报已配对。用 `tests/test_odoo_pairing.py` 和两套真实 Odoo 18 核对。
- [ ] **UC-09 · 第 7–8 周 · 流程结构**　新增 `workflows/schema.py`、`workflows/validate.py`、`app/api/v1/workflows.py`、0055 迁移。为节点声明输入、输出、权限、可见字段与副作用。从第四节样例构建、保存并重新读取。用 `tests/test_workflow_graph.py` 验证环路、无授权边、币种不明、无依据分支通向写入、跳过复核及条件分支缺失均被拒绝，并返回错误节点。
- [ ] **UC-10 · 第 8 周 · 画布和试跑**　新增 `WorkflowCanvas.vue`、`NodeInspector.vue`、`WorkflowSteps.vue`、`RunPreview.vue`、`workflows/preview.py`。先实现手动触发、读取、映射、查制度、条件、复核和内部备注预览。复用 `MappingEditor.vue` 和真实动作的只读部分。验证空白绘制、模板、合法连线提示、撤销、重做、刷新草稿和窄屏键盘操作。用 `frontend/tests/integrations/canvas.spec.js` 对照试跑前后原单零写入。

### C. 让多个应用真正协作

- [ ] **UC-11 · 第 9 周 · 发布和持久执行**　新增 `workflows/registry.py`、`workflows/runner.py`、`workflows/jobs.py`、0056 迁移。复用 `app/common/reliable_queue.py` 的隔离队列能力，采用独立工作进程 `deploy/workflow_worker.py`。发布只切换已试跑的版本。队列中断后从 PG 执行意图恢复。用 `tests/test_workflow_runs.py` 在真实 PG 与 Redis 验证重复事件、执行中重启、两个进程竞争以及暂停阻止后续动作。
- [ ] **UC-12 · 第 10 周 · 人工复核和写回**　新增 `workflows/reviews.py`、`app/api/v1/workflow_reviews.py`，接入 `frontend/src/components/ApprovalPanel.vue`。复用 `ticket_runs.py` 和 `connectors/zammad.py::deliver`。预览只保存必要的受保护复核内容及摘要，超时销毁。用 `frontend/tests/integrations/review.spec.js` 验证非经办人不可见、退回不写、原文变更须复核、重复同意只落一条备注。
- [ ] **UC-13 · 第 11 周 · 通用内网 API 和事件**　新增 `connectors/http_action.py`、`app/api/v1/integration_hooks.py`、`HttpActionForm.vue`。按 IT 允许范围配置 GET、POST、认证引用、字段白名单、结果校验和查证方式。签名事件沿用现有认证逻辑。对运行中的工作流只传绑定的最少字段，拒绝模型任意指定请求内容。用隔离内网 Node-RED 作真实外部调用方和接收方，分别验证接收费用事件与 OA 状态通知。用 `tests/test_http_actions.py` 拒绝目标变化和敏感字段。无实物联调不得宣称已支持某厂商 OA。
- [ ] **UC-14 · 第 12 周 · 自动触发和多应用联动**　新增 `workflows/triggers.py`，改造 `deploy/scheduler.py`、`app/api/v1/integration_events.py` 和 `receipts.py`。支持手动、签名事件、定时扫描，以及经验证的工单来信触发。没有安全推送时使用已授权增量读取。首次启用建立起点，不回放历史。完成第一节的双流程演示，Node-RED 只收到单号和状态，重复事件与自身备注不触发第二次。测试 `frontend/tests/integrations/cross-app.spec.js`。

### D. 企业可交付与故障恢复

- [ ] **UC-15 · 第 13 周 · 运行记录**　新增 `app/api/v1/workflow_runs.py`、`RunHistory.vue`、`RunDetails.vue`，补齐 `frontend/src/lib/auditEvents.js` 业务名称。按原单定位失败节点、最后确认结果和可执行操作。用 `frontend/tests/integrations/recovery.spec.js` 在写入确认丢失、多窗口操作、暂停后恢复、运行中撤权的场景核对原单。
- [ ] **UC-16 · 第 14 周 · 迁移与回退**　新增 `connections/legacy.py`、`workflows/import_legacy.py`。默认只读列出旧来源及风险，显示差异，由管理员明确选择接管。保留稳定来源标识、旧回执与撤权，不自动复制旧密钥到浏览器。用 `tests/test_workflow_cutover.py` 对照接管前后单据与版本，验证双路不会同时响应，切回需重新核对权限。
- [ ] **UC-17 · 第 15 周 · 离线交付**　更新 `deploy/compose.integrations.yaml`、`deploy/offline_integrations.py`、`deploy/README.integrations-offline.md`、`integrations/README.md` 与 `docs/api/contract-v1.md`。校验画布依赖本地化、新执行进程、凭据存储、离线迁移与恢复。运行 `tests/test_offline_integrations.py`，再从全新零镜像虚拟机使用同一最终包安装，不能用旧版升级代替首装。
- [ ] **UC-18 · 第 16 周 · 独立验收**　第二名未参与开发的管理员仅按手册操作。保留从首次打开向导到原系统首次出现正确结果的时长、求助次数、第三方改动、脱敏原单、页面、出口记录和回退证据。按第六节逐项判定。独立人员或客户网络缺席时保留未验，不以开发者自测替代。

## 六、验收办法与发布决策

**用时目标**　以下是评审建议值，尚无本批实测。用屏幕录制和原单时间记录。分开计算环境准备、供应商授权、安装插件、前端配置、首次成功和求助时间。连接计时起点为管理员首次打开添加向导，终点为测试通过并选定真实资源，流程计时终点为业务系统可见的正确结果。

| 验收项目 | 通过条件 | 必须保留的反例 |
| --- | --- | --- |
| 前端独立配置 | 已具备前置条件时，每个标准连接目标 10 分钟内接通，模板首单 30 分钟内。Odoo 从安装插件到首单 60 分钟内。完成 IT 前置准备后，标准操作零源码修改、零人工改服务器配置、零开发者代操作 | 未开放网段、错误凭据、同名不同部门、插件过旧。分别告知由谁处理，不显示虚假成功 |
| 可视化编排 | 管理员从空白画布选择两类以上真实应用，增加条件和复核，修改节点顺序并保存。重开后布局与逻辑一致，窄屏可独立完成同样任务 | 未连好、非法引用、循环、缺权限、复核被绕过时定位具体节点，无法发布 |
| 工单、网盘、OA | 同一来信试跑 0 写入，确认后内部备注 1 条，客户看不到。OA 仅收单号与状态。新版生效后新工单引用新版 | 来源失权、无引用、重复来信、原单变更、用户退回均不得写入。OA 超时不能重写工单 |
| Odoo 与事件 | 两个公司配置不同费用类别，160 元在 80 元和 150 元制度下分别超 80 元和 10 元。70＋90 同日汇总一致，原单号与制度版本可追溯 | 失效凭据、同号异文、错币种、制度重叠、跨部门均拒绝或转人工。插件路径与通用事件路径不得双写 |
| 隔离与恢复 | 真实 PG、Redis、模型和第三方实例，重复投递 10 次只产生 1 次外部效果。重启后待办可继续，撤权后旧流程和旧试跑均拒绝。3 个观察段覆盖安装、运行与恢复 | 模拟确认丢失、模型离线、证书变化、密钥缺失和写入后进程中断。记录 DNS、代理、防火墙和实际出口，未解释外连不得放行 |

**自动化验证入口**　只在获准的隔离实例上执行，下列含新增文件的命令为开发后的目标。使用主树虚拟环境。现有前端默认 Playwright 配置只服务静态视觉测试，需用 UC-01 新配置连接真实后端，关闭自动重试，禁止拦截 API 伪造业务结果。

~~~powershell
$python = (Resolve-Path .venv/Scripts/python.exe).Path
& $python -m pytest -q tests/test_connection_registry.py tests/test_connection_probe.py tests/test_zammad_integration.py
& $python -m pytest -q tests/test_nextcloud_source.py tests/test_integration_sources.py tests/test_integration_views.py tests/test_published_agents.py tests/test_odoo_pairing.py
& $python -m pytest -q tests/test_workflow_graph.py tests/test_workflow_runs.py tests/test_integration_access.py tests/test_integration_delivery.py
& $python -m pytest -q tests/test_http_actions.py tests/test_workflow_cutover.py tests/test_offline_integrations.py
Push-Location frontend
try {
    npm.cmd run build
    npm.cmd run test:e2e -- --config playwright.integrations.config.js --retries=0
} finally { Pop-Location }
~~~

开发时只运行本单关联文件。新测试例先证实旧行为偏差，再实现并只复测受影响路径。首个非预期失败保存环境、版本、角色、数据、操作和首处偏差，按[项目约定](../../../项目.md)定位，不能反复重跑。改动后端须在隔离环境重建对应镜像并重建容器，核对镜像版本后再做真实链路验收。旧功能的全产品 V1、V2 结论按项目规约另报。

**发布与回退**　按「只读查看旧配置 → 新连接试跑 → 单部门单流程接管 → 分批扩大」发布。两个功能独立开关，缺省关闭。切换前停止旧触发器并核对未完成回执，在同一事务内切换归属，失败保持原路由。回退时先停止新触发，核实在途副作用，再由管理员确认恢复仍获授权的旧路径。先备份并实测恢复配置、发布版本、待办、凭据引用及密钥备份，回退数据库前合并最新撤权和外部写入记录。只恢复快照无法撤回第三方已经产生的动作。

**交付物**　离线包及摘要、兼容矩阵、管理员向导、可导入的无密钥模板、两套 Odoo 配置、内网 Node-RED 示例、权限与数据流清单、部署和回退手册、真实业务结果及独立操作员记录。证据统一放入 `output/playwright/connection-orchestration/` 的对应任务目录，分别判定链路、数据、内容和呈现。未验证版本不得写入兼容清单。

**明确边界**　首版不提供任意代码节点、任意跨部门数据传送、自由 SQL、自动审批付款、自动对客户发送消息或公网 SaaS。缺少开放接口、插件机制或导入能力的软件只能使用独立入口或人工导入。新增专用连接器需要单独适配，先由管理员看到能力范围和前置条件。
