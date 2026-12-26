<script setup>
import { computed, ref } from 'vue'
import { UiButton, UiEmptyState } from './ui'
import { durationText } from '../lib/traces'
import { taskStates } from '../lib/trace-task'

const props = defineProps({
  items: { type: Array, required: true },
  picked: { type: String, default: '' },
  remote: Boolean,
  loadingMore: Boolean,
  more: Boolean,
})
const emit = defineEmits(['pick', 'more'])
const filter = ref('all')
const choices = [
  { id: 'all', label: '全部' }, { id: 'failed', label: '失败' },
  { id: 'pending', label: '未见结果' }, { id: 'completed', label: '已完成' },
  { id: 'cancelled', label: '已取消' },
]
const visible = computed(() => props.items.filter(item => filter.value === 'all' || item.summary?.state === filter.value))
</script>

<template>
  <div class="trace-list">
    <div v-if="!remote" class="trace-list__filters" role="group" aria-label="按任务状态筛选">
      <UiButton v-for="choice in choices" :key="choice.id" :label="choice.label" size="sm" type="button"
        :variant="choice.id === filter ? 'secondary' : 'ghost'"
        :aria-pressed="choice.id === filter" @click="filter = choice.id" />
    </div>
    <ul v-if="visible.length" class="trace-list__items">
      <li v-for="item in visible" :key="item.traceId" :data-testid="'task-card-' + item.traceId">
        <UiButton custom-layout class="trace-list__row" type="button" :aria-pressed="picked === item.traceId"
          :aria-label="'查看任务 ' + (item.summary?.title || '任务记录') + ' ' + item.traceId" @click="emit('pick', item.traceId)">
          <span class="trace-list__identity">
            <strong>{{ item.summary?.title || '任务记录' }}</strong>
            <span v-if="item.summary?.owner">发起人 {{ item.summary.owner }}</span>
            <span>{{ item.summary?.startedAt || item.traceId }}</span>
            <span v-if="item.endToEndMs !== null">用时 {{ durationText(item.endToEndMs) }}</span>
          </span>
          <span class="trace-list__state" :data-state="item.summary?.state">{{ item.summary ? taskStates[item.summary.state] : '正在读取状态' }}</span>
        </UiButton>
      </li>
    </ul>
    <UiEmptyState v-else-if="!loadingMore" title="已读取的任务里没有这一状态"
      description="可以换个状态，或者继续读取更多记录。" dense />
    <UiButton v-if="more || loadingMore" label="继续读取记录" variant="secondary" size="sm" :loading="loadingMore" @click="emit('more')" />
  </div>
</template>

<style scoped>
.trace-list, .trace-list__items { display: grid; gap: 10px; min-width: 0; }
.trace-list__items { list-style: none; padding: 0; margin: 0; }
.trace-list__filters { display: flex; gap: 4px; flex-wrap: wrap; }
.trace-list__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 71px;
  padding: 10px 12px;
  text-align: start;
  font: inherit;
  color: var(--text-1);
  background: var(--surface-1);
  border: 1px solid var(--border-1);
  border-radius: 8px;
  cursor: pointer;
}
.trace-list__row:hover { background: var(--surface-3); }
.trace-list__row[aria-pressed='true'] { background: #eaf2ff; border-color: var(--accent); box-shadow: inset 3px 0 var(--accent); }
.trace-list__row:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.trace-list__identity { display: grid; gap: 4px; overflow-wrap: anywhere; }
.trace-list__identity > span { font-size: 12px; color: var(--text-2); }
.trace-list__state { padding: 4px 7px; border-radius: 6px; color: var(--text-2); background: var(--surface-2); font-size: 12px; }
.trace-list__state[data-state='failed'] { color: var(--danger); }
.trace-list__state[data-state='completed'] { color: var(--success); }
@media (max-width: 700px) {
  .trace-list__filters .ui-button { min-height: 44px; }
}
</style>
