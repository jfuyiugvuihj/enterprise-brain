<script setup>
import { auditActorName, auditOperationName, auditOperationResult, auditResourceLabel } from '../lib/auditEvents'
import { diagnosticTime } from '../lib/diagnostic-time'

defineProps({ rows: { type: Array, required: true } })

const reasons = {
  authentication_required: '登录后才能进行这项操作。',
  clearance_insufficient: '当前账号权限不足',
  permission_denied: '当前账号权限不足',
  source_scope_denied: '当前账号无法访问相关来源',
  expense_approval_reviewer_denied: '当前账号未被授权处理这张单据',
}

function explanation(row) {
  if (row.reason === 'authentication_required' && row.credential === 'invalid') {
    return '登录状态无法验证，请重新登录。'
  }
  if (row.outcomeRaw === 'confirmed') return '这次操作已确认。执行结果会单独记录。'
  if (Object.hasOwn(reasons, row.reason)) return reasons[row.reason]
  if (['denied', 'failed', 'failure'].includes(row.outcomeRaw)) return '这条记录没有说明具体原因。'
  return ''
}
</script>

<template>
  <ul class="audit-list" aria-label="操作记录" data-testid="audit-events-table">
    <li v-for="(row, index) in rows" :key="row.eventId || index" class="audit-list__item" data-testid="audit-record">
      <details>
        <summary class="audit-list__summary">
          <div class="audit-list__activity">
            <strong>{{ auditActorName(row.username, row.role) }} · {{ auditOperationName(row) }}</strong>
            <span v-if="auditResourceLabel(row.resource) && !auditOperationName(row).includes(auditResourceLabel(row.resource))">{{ auditResourceLabel(row.resource) }}</span>
          </div>
          <time class="audit-list__time" :datetime="row.timestamp || undefined">{{ diagnosticTime(row.timestamp, '未记录时间') }}</time>
          <span class="audit-list__status" :data-outcome="row.outcomeRaw">{{ auditOperationResult(row) }}</span>
          <span class="audit-list__disclosure">
            <span class="audit-list__open">查看详情</span>
            <span class="audit-list__close">收起详情</span>
          </span>
        </summary>
        <dl class="audit-list__details">
          <div v-if="explanation(row)">
            <dt>{{ row.outcomeRaw === 'confirmed' ? '说明' : '原因' }}</dt>
            <dd>{{ explanation(row) }}</dd>
          </div>
          <div v-if="row.eventId"><dt>记录编号</dt><dd>{{ row.eventId }}</dd></div>
        </dl>
      </details>
    </li>
  </ul>
</template>

<style scoped>
.audit-list { display: grid; gap: 6px; padding: 0; margin: 0; list-style: none; }
.audit-list__item { min-width: 0; border: 1px solid var(--border-1); border-radius: 10px; }
.audit-list__summary {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(120px, auto) auto auto;
  align-items: center;
  gap: 10px 16px;
  min-height: 58px;
  padding: 12px 16px;
  cursor: pointer;
  list-style: none;
}
.audit-list__summary::-webkit-details-marker { display: none; }
.audit-list__summary:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; border-radius: 10px; }
.audit-list__summary:hover { background: var(--surface-3); border-radius: 10px; }
.audit-list__activity { display: grid; gap: 4px; overflow-wrap: anywhere; }
.audit-list__activity span, .audit-list__time { color: var(--text-2); font-size: 13px; }
.audit-list__status { justify-self: start; padding: 4px 9px; border-radius: 6px; color: var(--text-2); background: var(--surface-3); font-size: 12px; }
.audit-list__status:is([data-outcome="denied"], [data-outcome="failure"], [data-outcome="failed"]) { color: var(--danger); }
.audit-list__disclosure { color: var(--accent); font-size: 13px; font-weight: 600; white-space: nowrap; }
.audit-list__close, details[open] .audit-list__open { display: none; }
details[open] .audit-list__close { display: inline; }
.audit-list__details {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 18px;
  margin: 0;
  padding: 14px 16px;
  border-top: 1px solid var(--border-1);
}
.audit-list__details dt { color: var(--text-2); font-size: 12px; }
.audit-list__details dd { margin: 4px 0 0; color: var(--text-1); overflow-wrap: anywhere; }
@media (max-width: 760px) {
  .audit-list__summary { grid-template-columns: minmax(0, 1fr) auto; gap: 9px 10px; padding: 10px 12px; }
  .audit-list__activity { grid-column: 1 / -1; }
  .audit-list__disclosure { grid-column: 1 / -1; }
  .audit-list__details { grid-template-columns: minmax(0, 1fr); }
}
</style>
