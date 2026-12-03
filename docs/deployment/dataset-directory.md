# 从共享目录同步经营数据

使用有部门归属的企业智脑管理员账号。源目录只读，命令读取该目录第一层的 CSV 和 XLSX 文件。新增资料使用管理员所属部门的范围，密级为 2 级。更新沿用站内资料的负责人、部门和密级。

## 预览与执行

在已安装项目依赖的环境中，从项目目录运行以下命令。将示例站点、账号和路径换成自己的值。每个源目录用同一台机器执行。状态文件放在本机磁盘的源目录之外，后续同步继续使用这份文件。

```powershell
python -m scripts.sync_dataset_directory --site https://企业智脑内网域名 --username 资料管理员 --source "D:/共享/销售" --state "D:/同步记录/销售.json"
```

输入密码后，核对新增、更新、缺失和冲突的文件。确认无误，再在原命令末尾加 `--apply 扫描编号` 并运行。编号对应这次文件内容和站内版本。内容或版本变化时会拒绝旧编号，请重新预览。

同步后，在企业智脑的“资料中心 → 经营数据”打开目标资料，核对版本和记录。内容相同的文件会显示“无变化”。站内已有同名资料、其他人改过站内版本、网络中断导致结果未知时，请先在页面核对，再继续同步。

下次预览会显示上次同步时间和逐文件结果。显示“上次未完整结束”时，先在资料中心核对已提交的版本。状态文件也保存这份回执，时间使用 UTC。

## 源文件移除

看到“源文件缺失，待核对是否撤下”时，先确认共享目录正常、文件确已移除。需要停止提供该资料时，由有权限的管理员在“经营数据”选中相应文件，确认删除。站内删除会影响基于该资料的查看和下载，请提前核对。

这个入口由管理员手动执行。共享目录本身的权限变更仍需由管理员在企业智脑按现有账号和资料权限处理。

## 在离线 Linux 安装中执行

使用随包后端镜像运行同步工具。准备两个已存在的本机目录，源目录供当前运维账号读取，状态目录供该账号写入。将示例项目名、路径和业务账号改为实际值。

```bash
project=eb-customer
backend=$(docker ps -q --filter "label=com.docker.compose.project=$project" \
  --filter 'label=com.docker.compose.service=backend')
image=$(docker inspect --format '{{.Config.Image}}' "$backend")
docker run --pull never --rm -it --network "container:$backend" \
  --user "$(id -u):$(id -g)" \
  --mount 'type=bind,source=/srv/enterprise-source,target=/sync-source,readonly' \
  --mount 'type=bind,source=/srv/enterprise-sync,target=/sync-state' \
  --entrypoint python "$image" -m scripts.sync_dataset_directory \
  --site http://127.0.0.1:8001 --username 资料管理员 \
  --source /sync-source --state /sync-state/sales.json
```

先检查上一次回执和本次预览。要执行本次同步，在最后加上 `--apply 扫描编号` 再运行，密码在终端提示后输入。
