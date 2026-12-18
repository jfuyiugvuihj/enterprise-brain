<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { http } from '../lib/http'
import { UiButton } from './ui'

const props = defineProps({ session: String, turn: String, face: Object, receipt: Object, unavailable: Boolean })
const emit = defineEmits(['refresh'])
const available = computed(() => {
  const rows = props.face?.rows || []
  return props.face?.kind === 'visible' && !props.face.hidden && rows.length &&
    rows.every(r => r.filename === rows[0].filename && r.versionId && r.versionId === rows[0].versionId &&
      /\.(txt|md|docx|pdf)$/i.test(r.filename))
})
const open = ref(false), reason = ref(''), busy = ref(false), error = ref('')
const state = computed(() => ({ pending: '待核实', published: '已发布', stale: '需重新核实' })[props.receipt?.state])
const form = ref(null)
watch(form, (el, _, cleanup) => {
  if (!el || typeof ResizeObserver === 'undefined') return
  let previousWidth = el.clientWidth
  const observer = new ResizeObserver(() => {
    const width = el.clientWidth
    if (width && (previousWidth !== width || el.contains(document.activeElement))) {
      el.scrollIntoView({ block: 'center', behavior: 'instant' })
    }
    previousWidth = width
  })
  observer.observe(el)
  cleanup(() => observer.disconnect())
})
async function showForm() {
  open.value = true
  await nextTick()
  form.value?.querySelector('textarea')?.focus({ preventScroll: true })
  form.value?.scrollIntoView({ block: 'nearest', behavior: 'instant' })
}
async function submit() {
  if (busy.value || !reason.value.trim()) return
  busy.value = true
  error.value = ''
  try {
    await http.post('/feedback/answers', { session_id: props.session, turn_id: props.turn, reason: reason.value.trim() })
    open.value = false
    reason.value = ''
    emit('refresh', props.turn)
  } catch (e) {
    error.value = ({ 404: '原回答或资料已不可用，请重新打开对话核对。', 409: '暂时只能核实引用一份资料的回答。', 422: '请检查问题和反馈长度，原问题最多 500 字。' })[e.response?.status] || '未能确认是否提交成功，说明已保留。可以再次提交，不会重复登记。'
  } finally { busy.value = false }
}
</script>

<template>
  <section v-if="receipt || available" class="correction" data-testid="answer-feedback">
    <UiButton v-if="unavailable" size="sm" variant="ghost" @click="emit('refresh')">反馈进度读取失败，重新获取</UiButton>
    <div v-else-if="receipt" class="receipt" role="status">
      <strong>我的反馈 · {{ state }}</strong>
      <span v-if="receipt.answer">第 {{ receipt.version }} 版</span>
      <p v-if="receipt.answer">{{ receipt.answer }}</p>
      <p v-if="receipt.state === 'stale'">资料已换版，之前的核实结果已停用。</p>
      <UiButton variant="ghost" size="sm" @click="emit('refresh')">刷新进度</UiButton>
    </div>
    <UiButton v-else-if="!open" size="sm" variant="secondary" @click="showForm">反馈回答有误</UiButton>
    <form v-else ref="form" @submit.prevent="submit">
      <strong>反馈回答有误</strong>
      <label>问题说明<textarea v-model="reason" :disabled="busy" maxlength="300" rows="3" placeholder="哪句话不准确？请说明需要核对的地方。" /></label>
      <small>{{ reason.length }} / 300</small>
      <p>将把本轮问题、回答、引用资料和说明交给管理员核实。请勿填写个人隐私。</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <footer>
        <UiButton type="button" variant="secondary" :disabled="busy" @click="open = false; error = ''">取消</UiButton>
        <UiButton variant="primary" type="submit" :disabled="busy || !reason.trim()">{{ busy ? '正在提交…' : '提交反馈' }}</UiButton>
      </footer>
    </form>
  </section>
</template>
<style scoped>
.correction { margin: 8px 0; font-size: 14px; color: #243451; }
form,.receipt { padding: 16px; background: #f8faff; border: 1px solid #d7e3fb; border-radius: 12px; }
label,textarea,small { display: block; margin-top: 6px; }
textarea { width: 100%; padding: 10px; border: 1px solid #c9d6ed; background: white; border-radius: 8px; box-sizing: border-box; color: inherit; font: inherit; resize: vertical; }
small { text-align: right; }
small,p { font-size: 13px; line-height: 1.6; color: #526585; margin-bottom: 8px; }
.receipt { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.receipt p { flex-basis: 100%; white-space: pre-wrap; font-size: 14px; color: #233550; }
span { margin-left: 10px; color: #08734a; }
footer { display: flex; justify-content: flex-end; gap: 10px; }
[role=alert] { color: #b01d36; }
</style>
