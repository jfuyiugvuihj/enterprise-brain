<script setup>
import { computed, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { http } from '../../lib/http'
import { UiButton } from '../ui'
import ExpenseRequestDetail from './ExpenseRequestDetail.vue'
import ExpenseWorkflowPanel from './ExpenseWorkflowPanel.vue'

const route = useRoute()
const router = useRouter()
function returnToGraph() {
  const back = window.history.state?.back
  if (typeof back === 'string' && /^\/project-graph(?:\?|$)/.test(back)) router.back()
  else router.replace({ name: 'project-graph' })
}
const requestId = computed(() => route?.name === 'expense-approval' && typeof route.query.request === 'string' ? route.query.request : '')
const requestRow = shallowRef(null)
const state = shallowRef('')
const workspace = shallowRef(null)

// A reviewer can decide while the author is looking at the old application.
watch(requestId, (id, old) => {
  if (old && !id && route?.name === 'expense-approval') workspace.value?.refresh()
})

watch(() => route?.query, async (_, previous, onCleanup) => {
  const id = requestId.value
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
  <ExpenseWorkflowPanel ref="workspace" v-show="!requestId" />
  <section v-if="requestId" class="expense-record">
    <RouterLink v-if="route.query.from === 'chat'" :to="{ name: 'chat' }">返回智能助手</RouterLink>
    <UiButton v-else-if="route.query.via === 'project-graph'" class="return-graph" variant="ghost" label="返回关系探索" @click="returnToGraph" />
    <RouterLink v-else :to="{ name: 'expense-approval' }">返回费用申请</RouterLink>
    <p v-if="state === 'loading'" role="status">正在读取费用单据…</p>
    <p v-else-if="state === 'unavailable'" role="alert">无法查看这份费用单据。</p>
    <p v-else-if="state === 'error'" role="alert">暂时无法读取费用单据，请刷新后重试。</p>
    <ExpenseRequestDetail v-else-if="requestRow" :request="requestRow" view="read" :decision="{}" />
  </section>
</template>

<style scoped>
.expense-record { display: grid; gap: 14px; max-width: 54rem; }
.expense-record > a, .return-graph { width: fit-content; }
</style>
