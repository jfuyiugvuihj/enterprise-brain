<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useExpenseReviewAccess } from '../../composables/useExpenseReviewAccess'
import { UiButton, UiTabs } from '../ui'
import ExpenseWorkflowPanel from './ExpenseWorkflowPanel.vue'

import ServiceFollowup from '../ServiceFollowup.vue'
import { ROLE_KEY } from '../../lib/http'
const isManager = typeof localStorage !== 'undefined' && localStorage.getItem(ROLE_KEY) === 'manager'
const isAdmin = typeof localStorage !== 'undefined' && localStorage.getItem(ROLE_KEY) === 'admin'
const { canReview, failed, loading, checkAccess } = useExpenseReviewAccess()
const router = useRouter()
const requested = computed(() => router?.currentRoute.value?.query?.tab === 'expense-review'
  && !router?.currentRoute.value?.query?.approval)
const targetRequestId = computed(() => {
  const target = router?.currentRoute.value?.query?.expense
  return typeof target === 'string' && /^[a-zA-Z0-9_-]{1,128}$/.test(target) ? target : ''
})
const active = ref(requested.value ? 'expense-review' : 'confirmation')
watch(requested, value => { active.value = value ? 'expense-review' : 'confirmation' })
function clearTarget() {
  const query = { ...router?.currentRoute.value.query }
  delete query.expense
  router?.replace({ query })
}

function selectTab(tab) {
  active.value = tab
  const query = { ...router?.currentRoute.value.query }
  delete query.expense
  if (tab === 'expense-review') {
    delete query.session
    delete query.approval
    query.tab = tab
  } else delete query.tab
  router?.replace({ query })
}
const tabs = [
  { id: 'confirmation', label: '待确认操作' },
  { id: 'expense-review', label: '费用审批' },
]

</script>

<template>
  <ServiceFollowup v-if="(isAdmin || isManager) && !requested" inspections :inspections-only="!isAdmin" />
  <p v-if="failed" class="access-retry" role="status">
    暂时无法确认你能否审批费用，其他待办仍可处理。
    <UiButton variant="secondary" size="sm" label="重新核对权限" :loading="loading" @click="checkAccess" />
  </p>
  <p v-else-if="requested && loading" role="status">正在核对审批权限…</p>
  <p v-else-if="requested && !canReview" role="status">当前账号没有费用审批权限。你仍然可以处理自己的待确认操作。</p>
  <!-- 保持待确认列表挂载。审批权限返回时只增减费用页签，保留已输入的搜索和正在处理的决定。 -->
  <UiTabs hide-single :model-value="active" @update:model-value="selectTab" :items="canReview ? tabs : tabs.slice(0, 1)" aria-label="待办类型">
    <template #label-expense-review>
      <span data-testid="expense-review-tab">费用审批</span>
    </template>
    <template #panel-confirmation><slot v-if="!requested || !loading" /></template>
    <template #panel-expense-review="{ active: reviewActive }">
      <ExpenseWorkflowPanel v-if="reviewActive" view="assigned" :target-request-id="targetRequestId"
        @target-closed="clearTarget" />
    </template>
  </UiTabs>
</template>
