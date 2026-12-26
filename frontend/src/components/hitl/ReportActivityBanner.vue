<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { reportDownloadIds } from '../../lib/artifacts'
import { dismissReportActivity, reportActivity } from '../../lib/reportActivity'
import { activeId, hitl, messages } from '../../lib/sessions'
import { UiButton } from '../ui'

const route = useRoute()

const labels = {
  ready: '报告已生成，可在成果中心查看。',
  completed: '报告处理已结束，可返回对话核对结果。',
  review: '任务还有待确认的操作。',
  cancelled: '报告后续处理已取消。',
  failed: '报告处理失败，请返回对话查看原因。',
  unknown: '报告处理结果暂待核对，请返回原对话查看。',
}
const running = computed(() => reportActivity.value?.phase === 'running')
const message = computed(() => running.value
  ? `正在处理${reportActivity.value.count > 1 ? `${reportActivity.value.count} 份` : ''}报告，可以继续使用其他页面。`
  : labels[reportActivity.value?.phase])
const handledInChat = computed(() => {
  const activity = reportActivity.value
  if (route.name !== 'chat' || !activity || activity.sessionId !== activeId.value) return false
  if (hitl.value && ['running', 'unknown', 'review'].includes(activity.phase)) return true
  if (activity.phase !== 'ready') return false
  for (let index = messages.value.length - 1; index >= 0; index -= 1) {
    const message = messages.value[index]
    if (message.role === 'assistant') return !message.answer_withheld && reportDownloadIds(message.content).includes(activity.artifactId)
  }
  return false
})
const target = computed(() => {
  if (reportActivity.value?.phase === 'ready') return { name: 'artifacts', query: { artifact: reportActivity.value.artifactId } }
  if (reportActivity.value?.phase === 'review') return { name: 'approval' }
  return { name: 'chat', query: { session: reportActivity.value?.sessionId } }
})
</script>

<template>
  <div v-if="reportActivity && !handledInChat && !(route.name === 'artifacts' && reportActivity.artifactId && route.query.artifact === reportActivity.artifactId)" class="report-activity" role="status" data-testid="report-activity-status">
    <span>{{ message }}</span>
    <template v-if="!running">
      <RouterLink :to="target">{{ reportActivity.phase === 'ready' ? '查看成果' : reportActivity.phase === 'review' ? '查看待办' : '查看原对话' }}</RouterLink>
      <UiButton variant="ghost" size="sm" label="关闭提醒" @click="dismissReportActivity" />
    </template>
  </div>
</template>

<style scoped>
.report-activity {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 8px 12px;
  margin-block-end: 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
}
</style>
