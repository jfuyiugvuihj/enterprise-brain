<script setup>
import { onMounted, shallowRef } from 'vue'
import { http } from '../../lib/http'
import { UiTabs } from '../ui'
import ExpenseWorkflowPanel from './ExpenseWorkflowPanel.vue'

const canReview = shallowRef(false)
const active = shallowRef('confirmation')
const tabs = [
  { id: 'confirmation', label: '待确认操作' },
  { id: 'expense-review', label: '费用审批' },
]

onMounted(async () => {
  try {
    const { data } = await http.get('/expense-workflows/access')
    canReview.value = data.can_review === true
  } catch {
    canReview.value = false
  }
})
</script>

<template>
  <UiTabs v-if="canReview" v-model="active" :items="tabs" aria-label="待办类型">
    <template #label-expense-review>
      <span data-testid="expense-review-tab">费用审批</span>
    </template>
    <template #panel-confirmation><slot /></template>
    <template #panel-expense-review="{ active: reviewActive }">
      <ExpenseWorkflowPanel v-if="reviewActive" view="assigned" />
    </template>
  </UiTabs>
  <slot v-else />
</template>
