<script setup>
import { taskStates } from '../lib/trace-task'
import { durationText } from '../lib/traces'

defineProps({
  task: { type: Object, required: true },
  elapsed: { type: Number, default: null },
})
</script>

<template>
  <div class="trace-overview">
    <div class="trace-overview__title">
      <strong>{{ task.title }}</strong>
      <span class="trace-overview__state" :data-state="task.state" data-testid="trace-task-outcome">{{ taskStates[task.state] }}</span>
    </div>
    <p v-if="task.owner" class="trace-overview__meta">发起人 {{ task.owner }}</p>
    <p v-if="task.startedAt || elapsed !== null" class="trace-overview__meta">
      {{ [task.startedAt, elapsed === null ? '' : '用时 ' + durationText(elapsed)].filter(Boolean).join(' · ') }}
    </p>
    <section v-if="task.failure" class="trace-overview__issue">
      <strong>{{ task.failure.step ? '出错步骤 · ' + task.failure.step : '这次任务未完成' }}</strong>
      <p>{{ task.failure.reason || '保存的记录里没有失败原因。可以打开完整记录进一步核对。' }}</p>
    </section>
    <div>
      <h4>任务经过</h4>
      <ol v-if="task.timeline.length" class="trace-overview__timeline" data-testid="trace-task-timeline">
        <li v-for="(event, i) in task.timeline" :key="i" :data-state="event.statusRaw">
          <span>{{ event.label }}<template v-if="event.statusRaw === 'failed' && event.eventRaw !== 'request.failed'">失败{{ task.state === 'completed' ? '，后续任务已完成' : '' }}</template></span>
          <time>{{ event.stampText || '时间未记录' }}</time>
        </li>
      </ol>
      <p v-else>这条记录没有可显示的步骤。</p>
      <p v-if="task.moreSteps" class="trace-overview__meta">其余步骤可在完整记录中查看。</p>
    </div>
  </div>
</template>

<style scoped>
.trace-overview { display: grid; gap: 15px; min-width: 0; }
.trace-overview__title { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 1.3rem; }
.trace-overview__state { border-radius: 7px; background: var(--surface-3); color: var(--text-2); padding: 5px 9px; font-size: 13px; font-weight: 600; }
.trace-overview__state[data-state='failed'] { color: var(--danger); }
.trace-overview__state[data-state='completed'] { color: var(--success); }
.trace-overview__meta { color: var(--text-2); }
.trace-overview__meta, .trace-overview h4, .trace-overview__issue p { margin: 0; }
.trace-overview__issue { padding: 12px 14px; border-radius: 8px; border: 1px solid var(--border-1); border-left: 3px solid var(--danger); background: var(--surface-2); }
.trace-overview__issue strong { color: var(--danger); }
.trace-overview__issue p { margin-top: 5px; }
.trace-overview__timeline { display: grid; list-style: none; padding: 0; margin: 8px 0 0; }
.trace-overview__timeline li { position: relative; min-height: 38px; display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; padding: 5px 0 9px 21px; border-inline-start: 1px solid var(--border-1); }
.trace-overview__timeline li:last-child { border-color: transparent; }
.trace-overview__timeline li::before { content: ''; position: absolute; inset: 11px auto auto -5px; width: 9px; height: 9px; border-radius: 50%; background: var(--accent); }
.trace-overview__timeline li[data-state='failed']::before { background: var(--danger); }
.trace-overview__timeline li[data-state='completed']::before { background: var(--success); }
.trace-overview__timeline time { color: var(--text-2); font-size: 12px; }
</style>
