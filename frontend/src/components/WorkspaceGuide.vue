<script setup>
import { computed } from 'vue'
import { CalendarDays, ArrowRight, Star, BookOpen, ChartColumn, History, Inbox, ReceiptText, Search, TrendingUp, ShieldCheck, MessagesSquare, Users } from 'lucide-vue-next'
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
import { useRouter } from 'vue-router'
import { useExpenseReviewAccess } from '../composables/useExpenseReviewAccess'
import { UiButton } from './ui'

const props = defineProps({ resuming: Boolean, resumeMessage: String })
defineEmits(['goto', 'resume'])
const access = useWorkspaceAccess()
const router = useRouter()
const { canReview } = useExpenseReviewAccess()
const entries = {
  docs: ['查阅文档', BookOpen],
  data: ['分析数据', ChartColumn],
  approval: ['查看待办', Inbox],
  'expense-approval': ['费用申请', ReceiptText],
  'expense-selfcheck': ['费用制度自查', Search],
  resume: ['继续上次对话', History],
}
const guide = computed(() => {
  if (access.value.role === 'auditor') return {
    icon: ShieldCheck, title: '核对操作记录', note: '查看谁在什么时间做了什么，再对照相关资料。', action: '查看操作记录', to: 'audit-events',
    links: ['docs', 'expense-selfcheck', 'approval'],
  }
  if (access.value.admin) return {
    icon: Users, title: '管理账号与权限', note: '为同事设置部门、角色，核对可用功能。', action: '管理账号', to: 'admin',
    links: ['approval', 'docs', 'resume'],
  }
  if (access.value.canManageAlerts) return {
    icon: TrendingUp, title: '跟进团队异常', note: '核对异常记录，安排负责人并跟进处理结果。', action: '查看异常提醒', to: 'insights',
    links: ['approval', 'data', 'resume'],
  }
  return {
    icon: MessagesSquare, title: '从一个问题开始', note: '询问公司制度，查找原文，或用经营数据生成报告。', action: '打开智能助手', to: 'chat',
    links: ['approval', 'docs', 'expense-approval', 'resume'],
  }
})
</script>

<template>
  <section class="start-strip" aria-label="常用操作" data-testid="workspace-modules">
    <div class="start-primary">
      <span class="start-symbol"><component :is="guide.icon" aria-hidden="true" :size="30" /></span>
      <div>
        <h2>{{ guide.title }}</h2>
        <p>{{ guide.note }}</p>
      </div>
      <UiButton variant="primary" data-testid="dashboard-primary" @click="$emit('goto', guide.to)">{{ guide.action }} <ArrowRight :size="16" aria-hidden="true" /></UiButton>
    </div>
    <div class="start-links">
      <UiButton variant="ghost" type="button" data-testid="dashboard-brief"
        @click="router.push({name:'overview',query:{brief:'todo'}})">
        <CalendarDays :size="20" aria-hidden="true" />今日简报
      </UiButton>
      <UiButton variant="ghost" v-if="canReview" type="button" data-testid="dashboard-expense-review"
        @click="router.push({ name: 'approval', query: { tab: 'expense-review' } })">
        <ReceiptText :size="20" aria-hidden="true" />费用审批
      </UiButton>
      <UiButton variant="ghost" type="button" data-testid="dashboard-stars"
        @click="router.push({ name: 'project-graph', query: { tab: 'stars', from: 'overview' } })">
        <Star :size="20" aria-hidden="true" />我的关注
      </UiButton>
      <UiButton variant="ghost" v-for="key in guide.links" :key="key" type="button"
        :disabled="key === 'resume' && props.resuming"
        :data-testid="key === 'resume' ? 'dashboard-resume' : 'shortcut-' + key"
        @click="key === 'resume' ? $emit('resume') : $emit('goto', key)">
        <component :is="entries[key][1]" :size="18" aria-hidden="true" />
        {{ key === 'resume' && props.resuming ? '正在打开…' : entries[key][0] }}
      </UiButton>
    </div>
    <p v-if="props.resumeMessage" role="status">{{ props.resumeMessage }}</p>
  </section>
</template>

<style scoped>
.start-symbol { width: 58px; height: 58px; display: grid; place-items: center; background: var(--surface-3); color: var(--accent); border-radius: 12px; flex: none; }
.start-primary > div { flex: 1; }
@media (min-width: 761px) {
  .start-strip .start-links { gap: 0; }
  .start-strip .start-links button { flex: 1; font-weight: 550; font-size: 15px; position: relative; }
  .start-strip .start-links button + button::before { position: absolute; inset: 10px auto 10px 0; content: ''; width: 1px; background: var(--border-1); }
}
@media (max-width: 760px) { .start-symbol { display: none; } }

.start-strip { min-width: 0; padding: 22px 24px 10px; background: var(--surface-1); border-radius: 14px; border: 1px solid var(--border-1); }
.start-primary { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding-bottom: 18px; }
.start-primary h2 { margin: 0; font-size: 22px; color: var(--text-1); line-height: 1.4; }
.start-strip p { margin: 6px 0 0; font-size: 14px; color: var(--text-2); line-height: 1.65; }
.start-primary :deep(.ui-button__label) { display: inline-flex; align-items: center; gap: 12px; }
.start-links { display: flex; flex-wrap: wrap; gap: 4px 16px; border-top: 1px solid var(--border-1); padding-top: 8px; }
.start-links button { display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 0 10px; min-height: 42px; border-radius: 8px; color: var(--text-1); background: transparent; border: 0; font-size: 14px; cursor: pointer; }
.start-links :deep(.ui-button__label) { display: inline-flex; align-items: center; justify-content: center; gap: 8px; }
.start-links svg { color: var(--accent); }
.start-links button:hover { color: var(--accent); background: var(--surface-3); }
@media (max-width: 760px) {
  .start-strip { padding: 16px 16px 8px; }
  .start-primary { align-items: stretch; flex-direction: column; gap: 12px; padding-bottom: 12px; }
  .start-primary h2 { font-size: 19px; }
  .start-links { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; }
  .start-links:has(> :nth-child(4)) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .start-links:has(> :nth-child(5)) { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .start-links :deep(.ui-button__label) { flex-direction: column; gap: 5px; }
  .start-links button { font-size: 13px; padding: 5px 0; flex-direction: column; gap: 6px; }
}
</style>
