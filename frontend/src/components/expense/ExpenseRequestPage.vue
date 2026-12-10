<script setup>
import { computed, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { http } from '../../lib/http'
import ExpenseRequestDetail from './ExpenseRequestDetail.vue'
import ExpenseWorkflowPanel from './ExpenseWorkflowPanel.vue'

const route = useRoute()
const requestId = computed(() => typeof route?.query.request === 'string' ? route.query.request : '')
const requestRow = shallowRef(null)
const state = shallowRef('')

watch(requestId, async (id, _, onCleanup) => {
  requestRow.value = null
  state.value = ''
  if (!id) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  state.value = 'loading'
  try {
    const { data } = await http.get('/expense-workflows/requests/' + encodeURIComponent(id), { signal: controller.signal })
    if (!controller.signal.aborted) {
      if (data?.id !== id) throw new Error('Unexpected expense response')
      requestRow.value = data
      state.value = 'loaded'
    }
  } catch (error) {
    if (!controller.signal.aborted) {
      state.value = [403, 404, 422].includes(error.response?.status) ? 'unavailable' : 'error'
    }
  }
}, { immediate: true })
</script>

<template>
  <ExpenseWorkflowPanel v-if="!requestId" />
  <section v-else class="expense-record">
    <RouterLink :to="{ name: 'expense-approval' }">返回费用申请</RouterLink>
    <p v-if="state === 'loading'" role="status">正在读取费用单据…</p>
    <p v-else-if="state === 'unavailable'" role="alert">无法查看这份费用单据。</p>
    <p v-else-if="state === 'error'" role="alert">暂时无法读取费用单据，请刷新后重试。</p>
    <ExpenseRequestDetail v-else-if="requestRow" :request="requestRow" view="read" :decision="{}" />
  </section>
</template>

<style scoped>
.expense-record { display: grid; gap: 14px; max-width: 54rem; }
.expense-record > a { width: fit-content; }
</style>
