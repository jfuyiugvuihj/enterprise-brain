# 企业智脑隔离验收

24 项浏览器验收使用虚构企业「澄川工业服务」的资料和账号。下图来自实际操作。同一笔 91.38 元费用先发给项目交付部一审，批准后由系统通知财务复核。

- [部门一审收到消息](department-notification.png)
- [财务复核收到消息](finance-notification.png)
- [申请人回看两级意见](applicant-both-opinions.png)

## 在本机复现

启动一套独立数据库的本机预览，用自己的隔离站管理员账号运行。示例使用 18640 端口，实际运行时按本机预览修改地址。脚本通过交互读取管理员密码，并在工作区外写入为本次演练生成的账号密码文件。

```powershell
$demoState = Join-Path $env:LOCALAPPDATA 'enterprise-brain-demo-logins.json'
.\.venv\Scripts\python.exe -B scripts/seed_enterprise_demo.py --manifest scripts/enterprise_demo_corpus/synthetic-only.json --base-url http://127.0.0.1:18640 --username checklist-admin --state-file $demoState
```

首轮优先验费用流程。用 `qa-chengchuan-delivery-staff` 新建一笔住宿费申请。用 `qa-chengchuan-delivery-lead` 在「消息」进入部门一审并批准。用 `qa-chengchuan-finance-review` 从自己的消息进入财务复核。申请人回看同一张单，审计员 `qa-chengchuan-auditor` 按单号核对提交和两次审批。

销售分析账号 `qa-chengchuan-sales-analyst` 用于问答、经营数据、关系探索和成果下载。`qa-chengchuan-purchasing-lead` 用于验证其他部门无法审批交付部的单据。各身份适合使用独立的浏览器配置。

验收步骤见[项目待办的逐项清单](../../backlog.md)，其他合成数据的准备方法见[演练脚本说明](../../../scripts/seed_enterprise_demo.md)。
