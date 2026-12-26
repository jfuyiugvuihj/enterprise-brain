# 私有化接入离线交付

供交付人员在获准的干净隔离机上操作。需要 Python 3.11–3.13 标准库，启动时另需本机 Docker Engine 和支持 `--pull never`、`--wait` 的 Compose。Windows 和 Linux 都从仓库根运行。先核实 Docker 上下文指向目标本机，阻断公网并启用出口审计，检查磁盘能同时容纳包、解包文件和导入的镜像。已有生产环境单独安排维护窗口。

## 1.0.1 版隔离安装示例

目标平台为 Linux amd64 容器。准备至少 60 GB 可用空间。模型文件约 9.3 GB，8 GB 内存的纯 CPU 容器无法装入本包的 14B 模型。先用本地模型实答核对资源，再开放入口。包内无客户数据、应用密钥和已授权来源。

1. 将本节下方安装命令中的包名、摘要和安装目录换成本次交付值。先用 install 加 --load-images 导入，不加 --start。核对 versions.json 列出的镜像 ID。镜像标签与现场已用版本冲突时使用单独 Docker 实例。
2. 在安装目录外的受保护位置新建 site.env，权限仅部署账号可读。按 .env.example 分别填写 PORT（空闲回环端口）、PGPW（随机 56 位十六进制）、JWT（独立随机 96 位十六进制）、HASH（单引号包住的 bcrypt 哈希）。管理员用户名为 deliveryadmin。生成哈希可执行以下命令，按提示输入新口令，不把明文写入命令或日志。

~~~text
docker run --rm -it --pull never --network none --entrypoint python eb-integrations:1.0.1 -c "import bcrypt,getpass; print(bcrypt.hashpw(getpass.getpass().encode(), bcrypt.gensalt()).decode())"
~~~

3. 在解包目录内执行以下命令。需要 NVIDIA 显卡且 Docker 支持 GPU 时保留第二个配置文件。纯 CPU 主机需留足内存并去掉第二个配置文件。不要把服务暴露到公网。

~~~text
docker compose -p eb-site --env-file ../site.env -f compose.yaml -f templates/gpu.yaml up -d --pull never --no-build --wait
~~~

显卡覆盖文件让生成模型使用 GPU，嵌入模型使用独立 CPU 服务，避免切换时互相卸载。默认网络隔离。首次使用或模型卸载后，先在本机预热，返回 200 后再提交工单。未经预热的冷启动可能超过问答时限。以下命令仅发送本地算式。

~~~text
docker compose -p eb-site --env-file ../site.env -f compose.yaml -f templates/gpu.yaml exec -T api python -c "import requests; r=requests.post('http://ollama:11434/v1/chat/completions',json=dict(model='qwen2.5:14b',messages=[dict(role='user',content='1+1=?')],max_tokens=8),timeout=600); r.raise_for_status(); print(r.status_code)"
~~~

4. 在目标机打开 http://127.0.0.1:18801 （按 PORT 调整）。从外部应用管理注册并限定部门，在连接器中启用所需版本。财务人员只授予指标查询与分析，费用系统只授予事件和预审，客服只授予知识问答和内部建议。按 templates/views 和 templates/zammad 配置。源系统由企业自行提供。默认网络隔离，按需为 API 与调度服务加入仅通向已批准内网来源的网络，使用单独覆盖文件保存挂载和网络设置。没有可信范围时保持关闭。
5. 在经营助手选择已授权视图试算并核对金额，再启用。员工在资料中心的经营数据中查询。工单流程需要同应用、同部门的服务端知识助手。填写客户来信的工单内部 ID，试运行并核对制度版本后手动写入内部建议。更新授权后须重新试运行。费用事件金额按映射使用分或元，样例为 amount_cents=16000、category=TAXI、day=20261223。Odoo 18 的独立插件位于 connectors，需由实施人员安装。包中不含 Odoo、Zammad、Nextcloud 或企业源数据库。
6. 用请求发生时间、流程版本、原单号核对审计记录和原业务系统。日志只保留状态码和脱敏标识。遇到写入未确认，先查原工单，禁止重复发送。目录校验失败时恢复配套镜像。连接器版本回退后要重验权限和金额边界。

## 制作与交接

1. 从已审核版本单独取得 `deploy/offline_integrations.py` 和相邻的 `offline-integrations.yaml`。后者是用 JSON 写的 YAML 格式契约。工具、契约和预期摘要须来自可信渠道。只接受经过代码审查的 Compose、镜像和插件，摘要只证明字节一致。
2. 建立独占、无其他写入者的空目录 `stage`，手工放入以下发布材料。禁止把仓库、用户目录、线上卷、私钥、客户数据、令牌或已填值的环境文件交给打包器。它会拒绝链接、常见私密文件名和清单外路径，无法发现写在配置正文、插件和镜像里的秘密。发布人须复核内容与再分发许可。
3. 生成新的 ZIP64 包。保留交付命令输出中 `version`、`files` 和 `sha256`，通过独立的已认证渠道向安装人员传递包名、版本和完整的 64 位摘要。禁止从收到的 ZIP 或同盘文本计算预期值来代替交接。

| 目录中的路径 | 交付内容 |
|---|---|
| `compose.yaml` 必带 | 已审查的独立拓扑，镜像固定版本、独有项目卷、本地挂载、内网或回环端口。禁远端引用、构建、共享生产卷、特权容器、Docker 套接字与外部下载。用变量引用现场配置。 |
| `versions.json` | 交付时记录代码提交、架构、镜像标签与 ID、模型版本和摘要、连接器及适用系统版本、数据库迁移版本、回退包版本与许可。只有实测过的组合可标为兼容。 |
| `images.tar`、`models/` | 可按需提供。用本机 `docker image save -o stage/images.tar` 后接已核对的镜像名。模型只放许可允许的本地权重或干净归档。 |
| `config/`、`.env.example`、`templates/` | 可选无密配置、空白变量、字段模板、权限矩阵、脱敏调用样例与验收表。 |
| `connectors/` | 可选离线插件及其兼容清单。按[接入说明](../integrations/README.md)区分管理员配置、宿主插件安装和需要开发的接口。 |

```text
python deploy/offline_integrations.py pack stage release.zip --version r1
```

## 验证与安装

下例把 SHA256 替换为交接摘要。安装目录必须不存在，父目录须已存在且只允许实施人员写入。工具先核对整包，再对照包内 `manifest.json` 校验每个文件。失败时停在当前步骤，保留退出码和脱敏输出。离线校验、仅解包和一并启动的示例如下，后两行按需选一行。

```text
python deploy/offline_integrations.py verify release.zip --sha256 SHA256
python deploy/offline_integrations.py install release.zip site-r1 --sha256 SHA256
python deploy/offline_integrations.py install release.zip site-r1 --sha256 SHA256 --load-images --start --project eb-r1 --env-file /secure/r1.env
```

默认只解包。加 `--load-images` 会导入镜像，可能改变同名标签，必须先核对目标机为空或没有标签冲突。加 `--start` 才会启动服务，需新项目名和现场受限环境文件的绝对路径（Windows 示例 `D:\secure\r1.env`）。`--env-file` 用于变量替换，不能自动满足 Compose 中另写的服务级 `env_file` 路径。Docker 操作失败后保留已解包目录，先查当前项目资源和本地镜像，勿重复安装或直接删卷。

需人工准备模型、插件、私有卷或恢复数据时，先仅解包并按需加载镜像。核对 `versions.json` 与本地镜像 ID，隔离项目使用专属端口。在模型管理中导入本地 GGUF，或将已核验的模型目录只读挂入对应服务。按插件手册安装、确认权限，再授予最小授权。解包不执行插件、不写入业务卷、不自动恢复任何凭据。现场配置准备完成后可使用以下命令。

```text
docker compose -p eb-r1 --env-file /secure/r1.env -f site-r1/compose.yaml config --images
docker compose -p eb-r1 --env-file /secure/r1.env -f site-r1/compose.yaml up -d --pull never --no-build --wait
docker compose -p eb-r1 --env-file /secure/r1.env -f site-r1/compose.yaml ps
```

## 备份、恢复和回退

- 关闭外部入口、事件与同步，排空写入并记下未决回执。记录最新授权和撤销清单、审计位置、原业务单据、文件摘要、镜像 ID、迁移版本。备份和密钥只保存在客户现场不同的受保护位置，禁止放进发布包。
- 使用仓库标准拓扑时，在原部署根目录执行 `python scripts/delivery/recovery.py plan --project eb-r1 --backup-dir /secure/backup-r1`，核实项目和停机范围后按[交付指南第 6 节](delivery/README.md#6-备份与隔离恢复)的 `backup` 和 `restore` 命令操作。预载所需镜像、断开公网，指定目标自己的模型卷。
- 自定义 `compose.yaml` 需按实际卷清单操作。停写后由现场管理员对 PostgreSQL（含向量、角色）和文件卷（原文、应用登记、数据、生成物、日志）做同一恢复点的受控备份，记录每份摘要。另备外部业务系统、插件配置和撤销记录。只向全新隔离项目的空库与空卷恢复，使用兼容版本和新端口。Redis 使用新卷，对账后再决定未决任务，禁止回放旧队列。
- 回退先保留失败现场，按下列命令停止新项目。按上述步骤用上一版独立摘要验证旧包，换目录、项目、环境文件和端口。迁移不兼容时用对应恢复点重建隔离库与文件卷，再对账恢复点之后的变更。不得用旧镜像直接覆盖新库，禁止 `down -v`。
- 保持业务入口关闭，先补齐最新撤销、权限及审计记录，轮换凭据并确认旧令牌无法使用。核对源单、回执、权限、原件摘要、向量和生成文件。一项不符就继续隔离并记录第一处偏差。验收通过才切换流量。

```text
docker compose -p eb-r1 --env-file /secure/r1.env -f site-r1/compose.yaml stop
```

## 交付验收

由第二名实施人员独立记录环境准备、安装、授权、首笔成功各段耗时与求助次数。逐一记录版本、角色、脱敏请求号与单号，验证本地模型实答和依据、重启、撤权、恢复和回退后的拒绝结果、原业务单据与旧接口。核对防火墙、DNS 和代理日志中没有公网访问。分别标注链路、数据、内容、呈现通过／不通过／未验，并附脱敏日志与截图。仅解包、服务健康或本机演练不能替代目标机验收。


## 统一连接与工作流 1.1.0-rc3

本批为隔离验收候选版。参见[部署、授权和回退说明](README.workflows.md)。需独立的主密钥、网络策略、工作流进程和 0054～0058 迁移。不会修改已部署的 1.0.3。
