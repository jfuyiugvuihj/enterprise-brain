<script setup>
import { useWorkspaceAccess } from '../../composables/useWorkspaceAccess'
const access = useWorkspaceAccess()
import { storeExpenseDraft, storedExpenseDraft } from '../../lib/expense-intake'
import { onBeforeRouteLeave, useRouter } from 'vue-router'
import { computed, inject, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, shallowRef, watch } from 'vue'
import { FileText } from 'lucide-vue-next'
import { USER_KEY, errorDetail, http } from '../../lib/http'
import {
  decimalAmount, expenseAmount, expenseFormBody, expenseStepLabel, handledStepLabel, readPendingExpense, requestDecisionBody, savePendingExpense, stateLabel,
} from '../../lib/expense-workflow'
import { UiButton, UiDialog, UiUpload } from '../ui'
import ExpenseRequestDetail from './ExpenseRequestDetail.vue'
import ExpenseTypeField from './ExpenseTypeField.vue'
import UiSearchSuggestions from '../ui/UiSearchSuggestions.vue'

const props = defineProps({ view: { type: String, default: 'own' }, targetRequestId: { type: String, default: '' } })
const emit = defineEmits(['target-closed'])
const reviewer = computed(() => props.view === 'assigned')
const listView = shallowRef(props.view)

const requests = shallowRef([])
const loading = shallowRef(false)
const listLoaded = shallowRef(false)
const listError = shallowRef('')
const creating = shallowRef(false)
const checkingSubmission = shallowRef(false)
const createError = shallowRef('')
const receipt = shallowRef('')
const receiptRegion = shallowRef(null)
const selectedId = shallowRef('')
const targetMessage = shallowRef('')
const username = globalThis.localStorage?.getItem(USER_KEY) || ''
const pendingSubmission = shallowRef(!reviewer.value && access.value.canUpload && username ? readPendingExpense(username) : null)
const formOpen = shallowRef(Boolean(pendingSubmission.value?.fields))
const filter = shallowRef('all')
const requestList = shallowRef(null)
const formElement = shallowRef(null)
const formTrigger = shallowRef(null)
const detailRegion = shallowRef(null)
const departmentLabel = shallowRef('')
const router = useRouter()
const assistantExpense = inject('assistantExpense', null)
const origin = shallowRef(null)
const fromChat = computed(() => Boolean(origin.value))
const emptyForm = { city: '', amount: '', expense_type: '', expense_date: '', description: '' }
const stored = !reviewer.value && access.value.canUpload && !pendingSubmission.value && storedExpenseDraft(username)
if (stored && stored.fromChat !== false) origin.value = { source: stored.source, session: null }
const saved = pendingSubmission.value?.fields || (stored ? { ...stored.fields, files: stored.files } : null)
const form = reactive({ ...emptyForm, ...saved })
const files = reactive(saved?.files || [])
const correction = shallowRef(stored?.correction || null)
const previewFile = shallowRef(null)
function releaseFiles() {
  previewFile.value = null
  for (const item of files) if (item.url) URL.revokeObjectURL(item.url)
}
onBeforeUnmount(() => { releaseFiles(); files.splice(0) })
onDeactivated(() => { previewFile.value = null })
const fileError = shallowRef('')
const fileBusy = computed(() => files.some(item => item.status === 'uploading'))
const hasDraft = computed(() => files.length > 0 || Object.keys(emptyForm).some(key => form[key]))
const filesLocked = computed(() => creating.value || Boolean(pendingSubmission.value))
async function upload(item) {
  if (!item || item.id || !item.file || item.status === 'uploading' || filesLocked.value) return
  Object.assign(item, { status: 'uploading', error: '', progress: 0 })
  const body = new FormData()
  body.append('file', item.file)
  try {
    const { data } = await http.post('/expense-workflows/attachments', body, {
      onUploadProgress: e => { if (e.total) item.progress = Math.min(99, Math.round(100 * e.loaded / e.total)) },
    })
    if (!data?.id) throw new Error()
    if (!files.includes(item)) return
    const url = URL.createObjectURL(item.file.slice(0, item.file.size, data.mime))
    Object.assign(item, { status: 'done', id: data.id, progress: 100, file: null, url, mime: data.mime })
  } catch (failure) {
    Object.assign(item, { status: 'failed', progress: 0, error: errorDetail(failure, '上传失败，请重试。') })
  }
}
function addFiles(chosen) {
  if (filesLocked.value) return
  fileError.value = ''
  if (files.length + chosen.length > 5) {
    fileError.value = '本次选择未添加。每张单据最多 5 份材料，请减少数量后再选。'
    return
  }
  for (const file of chosen) {
    const item = reactive({ file, name: file.name, size: file.size, status: 'ready' })
    files.push(item)
    void upload(item)
  }
}
async function removeFile(index) {
  const item = files[index]
  if (!item || filesLocked.value || fileBusy.value) return
  fileError.value = ''
  if (item.id) {
    item.status = 'uploading'
    try {
      await http.delete('/expense-workflows/attachments/' + encodeURIComponent(item.id))
    } catch (failure) {
      if (failure.response?.status !== 404) {
        item.status = 'done'
        fileError.value = '未能移除材料，请稍后再试。'
        return
      }
    }
  }
  if (item.url) URL.revokeObjectURL(item.url)
  files.splice(index, 1)
  const savedDraft = storedExpenseDraft(username)
  if (item.id && savedDraft?.files.some(savedFile => savedFile.id === item.id)) {
    storeExpenseDraft(username, { ...savedDraft, files: savedDraft.files.filter(file => file.id !== item.id) })
  }
}
function acceptDraft() {
  const task = assistantExpense?.value
  if (reviewer.value || !access.value.canUpload) return
  if (task?.browse && !task.viewing) {
    assistantExpense.value = { ...task, viewing: true }
    if (task.target) resetSearch()
    formOpen.value = false
    selectedId.value = ''
    return
  }
  if (!task?.open) return
  assistantExpense.value = { ...task, open: false }
  const prior = storedExpenseDraft(username)
  if (!pendingSubmission.value && !creating.value && (prior || origin.value)) {
    origin.value = { session: task.session, source: prior?.source ?? origin.value?.source ?? '' }
    createError.value = ''
    openForm()
    return
  }
  if (pendingSubmission.value || hasDraft.value || creating.value) {
    openForm()
    createError.value = '已有未完成的申请，已保留原内容。请先处理这张申请。'
    return
  }
  origin.value = task
  Object.assign(form, task.fields)
  createError.value = ''
  openForm()
}
function backToChat() {
  if (assistantExpense?.value?.browse) {
    assistantExpense.value = { session: assistantExpense.value.session, request: selected.value || assistantExpense.value.request }
  }
  router.push({ name: 'chat' })
}
function saveDraft() {
  if (files.some(item => item.status !== 'done' || !item.id)) {
    createError.value = '请先重试或移除未上传成功的材料。'
    return
  }
  const fields = Object.fromEntries(Object.keys(emptyForm).map(key => [key, form[key]]))
  if (!storeExpenseDraft(username, { fields, source: origin.value?.source || '',
    fromChat: fromChat.value, correction: correction.value,
    files: files.map(({ id, name, size }) => ({ id, name, size, status: 'done' })) })) {
    createError.value = '当前浏览器无法保存草稿，请保留本页。'
    return
  }
  if (fromChat.value && assistantExpense?.value) assistantExpense.value = { ...assistantExpense.value, open: false }
  createError.value = ''
  closeForm()
  if (fromChat.value) backToChat()
  else receipt.value = '草稿已保留。请在此标签页内点“继续填写草稿”，24 小时内有效。'
}
function cancelDraft() {
  if (files.length || filesLocked.value) return
  const returnToChat = fromChat.value
  storeExpenseDraft(username, null)
  Object.assign(form, emptyForm)
  origin.value = null
  correction.value = null
  createError.value = ''
  closeForm()
  if (returnToChat) backToChat()
}
const expenseCheckDraft = inject('expenseCheckDraft', null)
if (expenseCheckDraft) {
  onBeforeRouteLeave(to => {
    const copy = formOpen.value && !pendingSubmission.value && to.name === 'expense-selfcheck' && to.query.from === 'expense'
    expenseCheckDraft.value = copy ? {
      amount: decimalAmount(form.amount) ? Number(form.amount) : '',
      expense_type: form.expense_type,
      expense_date: form.expense_date,
      lodging_city: form.city,
    } : null
  })
}
const decisions = reactive({})
const blankDecision = { note: '', saving: false, conflict: false, error: '' }
let listRevision = 0

const canSubmit = computed(() => access.value.canUpload && !checkingSubmission.value
  && files.every(item => item.id && item.status === 'done') && Boolean(expenseFormBody(form, '')))
const submissionUncertain = '暂时无法确认是否提交成功。可以先核对结果，或用原内容重试。'
const search = shallowRef('')
const oldest = shallowRef(false)
const since = shallowRef('')
const until = shallowRef('')
const pageNumber = shallowRef(1)
const media = globalThis.window?.matchMedia?.('(max-width: 760px)')
const phone = shallowRef(Boolean(media?.matches))
const invalidDates = computed(() => Boolean(since.value && until.value && since.value > until.value))
const hasConditions = computed(() => Boolean(search.value.trim() || since.value || until.value || oldest.value || filter.value !== 'all'))
const pageSize = 20
const total = shallowRef(0)
const jump = shallowRef(1)
const pages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const directRow = shallowRef(null)
const selected = computed(() => requests.value.find(row => row.id === selectedId.value)
  || (directRow.value?.id === selectedId.value ? directRow.value : null))
const suggestions = computed(() => loading.value ? [] : requests.value.slice(0, 5).map(row => ({
  row, label: [row.expense_type, '¥' + expenseAmount(row.amount), row.description].filter(Boolean).join(' · '),
  detail: row.applicant + ' · ' + row.expense_date + ' · 单号 ' + row.id,
})))
let resetting = false
let timer
let pendingList
function cancelList() {
  listRevision++
  clearTimeout(timer)
  pendingList?.abort()
  loading.value = false
}
function resetSearch(refreshList = false) {
  resetting = true
  search.value = since.value = until.value = ''
  oldest.value = false
  filter.value = 'all'
  resetting = false
  pageNumber.value = jump.value = 1
  if (refreshList) queryChanged()
}
function queryChanged() {
  if (resetting) return
  cancelList()
  total.value = 0
  pageNumber.value = jump.value = 1
  requests.value = []
  selectedId.value = targetMessage.value = receipt.value = listError.value = ''
  directRow.value = null
  listLoaded.value = false
  if (invalidDates.value) return
  loading.value = true
  timer = setTimeout(() => reload(), 200)
}
watch([search, since, until, oldest, filter], queryChanged, { flush: 'sync' })
function resizeList(event) {
  phone.value = event.matches
  if (pageNumber.value > 1 && !acting.value) void reload()
}
onMounted(() => media?.addEventListener?.('change', resizeList))
onBeforeUnmount(() => {
  cancelList()
  media?.removeEventListener?.('change', resizeList)
})
const acting = computed(() => Object.values(decisions).some(item => item.saving))
const ownFilters = [{ id: 'all', label: '全部' }, { id: 'pending', label: '审批中' }, { id: 'closed', label: '已结束' }]

function stateFor(id) {
  if (!decisions[id]) decisions[id] = { ...blankDecision }
  return decisions[id]
}

function selectRequest(id) {
  receipt.value = ''
  targetMessage.value = ''
  selectedId.value = id
  nextTick(() => {
    const back = detailRegion.value?.querySelector('.expense-detail__back')
    const target = back || detailRegion.value
    target?.focus({ preventScroll: true })
    target?.scrollIntoView({ block: 'nearest' })
  })
}

function focusRow(index) {
  const rows = requestList.value?.querySelectorAll('[data-expense-request-id]')
  const target = rows?.[Math.min(index, rows.length - 1)] || requestList.value
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: 'nearest' })
}
function returnToList() {
  receipt.value = ''
  const id = selectedId.value
  selectedId.value = ''
  directRow.value = null
  if (id && id === props.targetRequestId) emit('target-closed')
  nextTick(() => {
    const options = requestList.value?.querySelectorAll('[data-expense-request-id]') || []
    const previous = Array.from(options).find(button => button.dataset.expenseRequestId === id)
    const target = previous || requestList.value
    target?.focus({ preventScroll: true })
    target?.scrollIntoView({ block: 'nearest' })
  })
}

async function readDepartmentLabel() {
  departmentLabel.value = ''
  try {
    const { data } = await http.get('/profile')
    const profile = data?.profile
    if (typeof profile?.department === 'string') {
      departmentLabel.value = profile.department_name || profile.department || '未分配部门'
    }
  } catch {
    // Submission still uses the department on the authenticated account.
  }
}

function openForm() {
  receipt.value = ''
  formOpen.value = true
  selectedId.value = ''
  void readDepartmentLabel()
  nextTick(() => formElement.value?.querySelector('input')?.focus())
}

const copyBlocked = computed(() => Boolean(pendingSubmission.value) || hasDraft.value || creating.value || checkingSubmission.value)
function copyRejectedRequest(request) {
  if (request.status !== 'rejected' || reviewer.value || !access.value.canUpload || copyBlocked.value) return false
  if (assistantExpense?.value?.browse && assistantExpense.value.request?.id === request.id) {
    origin.value = { session: assistantExpense.value.session, source: '' }
  }
  const step = request.steps.find(item => item.status === 'rejected')
  correction.value = { stage: step ? expenseStepLabel(step) : '审批', note: step?.note || '未填写意见' }
  receipt.value = ''
  Object.assign(form, {
    amount: Number(request.amount).toFixed(2),
    expense_type: request.expense_type,
    expense_date: request.expense_date,
    description: request.description,
  })
  openForm()
  return true
}

function closeForm() {
  formOpen.value = false
  nextTick(() => formTrigger.value?.querySelector('button')?.focus())
}

function editNote(id, note) {
  const state = stateFor(id)
  state.note = note
  if (!state.conflict) state.error = ''
}

function changeView(view) {
  if (view === listView.value || acting.value) return
  listView.value = view
  resetSearch()
  selectedId.value = ''
  targetMessage.value = ''
  requests.value = []
  listLoaded.value = false
  reload()
}

function listStatus(row) {
  if (listView.value === 'handled') {
    const step = row.steps.find(item => item.sequence === row.handled_step)
    if (step) return handledStepLabel(step)
  }
  if (row.blocked) return '审批暂停'
  if (row.status === 'pending') {
    const step = row.steps.find(item => item.sequence === row.current_step)
    if (step) return `待${expenseStepLabel(step)}`
  }
  return stateLabel(row.status)
}
function readRequests(rows) {
  if (!Array.isArray(rows)) throw new Error('单据列表返回不完整')
  const refreshed = new Map(rows.map(row => [row.id, row]))
  if (directRow.value) refreshed.set(directRow.value.id, directRow.value)
  requests.value = rows
  for (const id of Object.keys(decisions)) {
    if (!refreshed.has(id)) delete decisions[id]
    else if (refreshed.has(id) && decisions[id].conflict) Object.assign(decisions[id], { conflict: false, error: '' })
  }
}

async function reload({ page = pageNumber.value, append = false, target = '', navigate = false } = {}) {
  cancelList()
  if (invalidDates.value) return
  const revision = listRevision
  pendingList = new AbortController()
  const signal = pendingList.signal
  const view = listView.value
  const params = { view, limit: pageSize, state: filter.value, oldest: oldest.value,
    search: search.value.trim(), since: since.value || undefined, until: until.value || undefined }
  const previousSize = requests.value.length
  listError.value = ''
  loading.value = true
  try {
    // A phone refresh restores only the part the user has opened.
    const accumulated = append ? requests.value.slice() : []
    let offset = phone.value && !append ? 0 : (page - 1) * pageSize
    let result
    do {
      const { data } = await http.get('/expense-workflows/requests', { params: { ...params, offset }, signal })
      if (revision !== listRevision) return
      if (!Array.isArray(data?.requests) || !Number.isInteger(data.total) || !Number.isInteger(data.offset)) {
        throw new Error('单据列表返回不完整')
      }
      result = data
      if (data.offset < offset && append) return reload({ page: Math.floor(data.offset / pageSize) + 1 })
      accumulated.push(...data.requests)
      offset = data.next_offset
    } while (phone.value && !append && offset != null && offset < page * pageSize)
    const task = assistantExpense?.value
    const ownTarget = !reviewer.value && task?.browse && task.viewing && task.target
    const id = target || ownTarget || (navigate ? '' : selectedId.value)
    let extra = null
    if (id && !accumulated.some(row => row.id === id)) {
      const lookup = view === 'assigned' ? { request_id: id } : { search: id }
      const { data } = await http.get('/expense-workflows/requests', { params: { view, limit: 1, ...lookup }, signal })
      if (revision !== listRevision) return
      extra = data.requests.find(row => row.id === id) || null
    }
    directRow.value = extra
    readRequests([...new Map(accumulated.map(row => [row.id, row])).values()])
    total.value = result.total
    pageNumber.value = jump.value = Math.floor(result.offset / pageSize) + 1
    listLoaded.value = true
    if (ownTarget && assistantExpense.value === task) assistantExpense.value = { ...task, target: '' }
    if (id && !extra && !requests.value.some(row => row.id === id)) {
      selectedId.value = ''
      targetMessage.value = view === 'assigned' ? '这份费用单已不在你的待审批列表，请核对最新状态。' : '这张申请已不可用，请核对最新列表。'
    } else if (target || ownTarget) selectRequest(id)
    else if (navigate) {
      selectedId.value = receipt.value = ''
      await nextTick()
      if (revision === listRevision) focusRow(append ? previousSize : 0)
    }
  } catch (failure) {
    if (revision !== listRevision) return
    if ([401, 403].includes(failure.response?.status)) {
      directRow.value = null
      total.value = 0
      readRequests([])
      selectedId.value = ''
    }
    listError.value = errorDetail(failure, '暂时无法读取费用单据。')
  } finally {
    if (revision === listRevision) loading.value = false
  }
}

function turnPage(page) {
  if (!Number.isInteger(page) || page < 1 || page > pages.value || acting.value || loading.value) return
  return reload({ page, append: phone.value, navigate: true })
}

function showReceipt(data) {
  if (!data?.id) throw new Error('单据回执缺少编号')
  const seen = requests.value.some(row => row.id === data.id)
  if (seen) requests.value = requests.value.map(row => row.id === data.id ? data : row)
  else directRow.value = data
}

function setPendingSubmission(value) {
  pendingSubmission.value = value
  if (username) savePendingExpense(username, value)
}

function finishSubmission(data, message) {
  showReceipt(data)
  storeExpenseDraft(username, null)
  if (origin.value?.session && data?.id && assistantExpense?.value?.session === origin.value.session) {
    assistantExpense.value = { session: origin.value.session, request: data, source: origin.value.source }
  }
  origin.value = null
  setPendingSubmission(null)
  createError.value = ''
  Object.assign(form, emptyForm)
  correction.value = null
  releaseFiles()
  files.splice(0)
  fileError.value = ''
  formOpen.value = false
  resetSearch()
  selectRequest(data.id)
  receipt.value = message
}

async function reconcileSubmission() {
  const pending = pendingSubmission.value
  if (!pending || checkingSubmission.value) return
  checkingSubmission.value = true
  try {
    const { data } = await http.get(`/expense-workflows/requests/submissions/${encodeURIComponent(pending.key)}`)
    finishSubmission(data, '已找到上次提交的费用申请，请核对单据。')
    await reload()
  } catch (failure) {
    createError.value = failure.response?.status === 404 ? submissionUncertain : '暂时无法核对上次提交，请稍后重试。'
  } finally {
    checkingSubmission.value = false
  }
}

async function submit() {
  if (creating.value || !canSubmit.value) return
  const retrying = Boolean(pendingSubmission.value)
  createError.value = ''
  receipt.value = ''
  creating.value = true
  try {
    if (!pendingSubmission.value?.fields) {
      const bytes = globalThis.crypto.getRandomValues(new Uint8Array(16))
      const key = pendingSubmission.value?.key || Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
      setPendingSubmission({ key, fields: { ...form, files: files.map(({ id, name, size }) => ({ id, name, size, status: 'done' })) } })
    }
    const { key, fields } = pendingSubmission.value
    const { data } = await http.post('/expense-workflows/requests', {
      ...expenseFormBody(fields, key), attachment_ids: (fields.files || []).map(item => item.id),
    })
    finishSubmission(data, '费用申请已提交。')
    await reload()
  } catch (failure) {
    const status = failure.response?.status
    // An initial access denial occurs before the workflow accepts a request.
    // A denied retry says nothing about an earlier lost response.
    const detail = failure.response?.data?.detail
    if (status === 409 && detail?.code === 'expense_approval_unavailable') {
      // The service checks for an existing submission before resolving approvers.
      setPendingSubmission(null)
      createError.value = '申请未提交。' + detail.message + ' 你可以先保留草稿。'
      await nextTick()
      formElement.value?.querySelector('[role="alert"]')?.scrollIntoView?.({ block: 'nearest' })
    } else if (!retrying && (status === 401 || status === 403)) {
      setPendingSubmission(null)
      createError.value = '未提交。请核对当前账号的部门和费用申请权限。'
    } else if ([400, 422].includes(status)) {
      setPendingSubmission(null)
      createError.value = errorDetail(failure, '请核对费用申请后重新提交。')
    } else {
      createError.value = submissionUncertain
      if (status !== 401 && status !== 403) await reconcileSubmission()
    }
  } finally {
    creating.value = false
  }
}

async function decide(request, decision) {
  const requiredView = decision === 'withdraw' ? 'own' : 'assigned'
  if (listView.value !== requiredView || (decision === 'withdraw' && !access.value.canUpload)) return
  const state = stateFor(request.id)
  if (state.saving || state.conflict || loading.value || (request.blocked && decision !== 'withdraw')) return
  const body = requestDecisionBody(request, decision, state.note)
  if (!body) {
    state.error = decision === 'reject' ? '请填写驳回理由。' : '单据状态有变化，请重新读取。'
    return
  }
  state.error = ''
  state.saving = true
  receipt.value = ''
  const action = decision === 'withdraw' ? 'withdraw' : 'decision'
  try {
    const { data } = await http.put(`/expense-workflows/requests/${encodeURIComponent(request.id)}/${action}`, body)
    if (requiredView === 'assigned' && !data.can_decide) {
      const position = Math.max(0, requests.value.findIndex(row => row.id === data.id))
      requests.value = requests.value.filter(row => row.id !== data.id)
      returnToList()
      const stage = expenseStepLabel(request.steps.find(step => step.sequence === request.current_step))
      const nextStage = expenseStepLabel(data.steps.find(step => step.sequence === data.current_step))
      receipt.value = decision === 'approve' && data.status === 'pending' && nextStage
        ? `已批准${stage}，单据已转${nextStage}。`
        : decision === 'approve' ? '已批准该单据。' : '已驳回该单据。'
      receipt.value += ' 单号尾号 ' + request.id.slice(-8) + '，可在“已处理”查看。'
      await reload()
      state.note = ''
      await nextTick()
      focusRow(position)
      return
    } else {
      showReceipt(data)
      if (decision === 'withdraw') {
        await reload()
        receipt.value = '费用申请已撤回。'
      }
    }
    state.note = ''
    await nextTick()
    receiptRegion.value?.focus({ preventScroll: true })
    receiptRegion.value?.scrollIntoView({ block: 'nearest' })
  } catch (failure) {
    const status = failure.response?.status
    state.conflict = !status || status >= 500 || [403, 404, 409].includes(status)
    state.error = errorDetail(failure, '处理结果未确认，请刷新单据。')
  } finally {
    state.saving = false
  }
}

async function refresh() {
  await reload()
  if (!reviewer.value && !creating.value) await reconcileSubmission()
}
defineExpose({ refresh, copyRejectedRequest, copyBlocked })

async function openTarget(target) {
  if (!reviewer.value || !target) return
  resetSearch()
  listView.value = 'assigned'
  selectedId.value = ''
  targetMessage.value = ''
  await reload({ target })
}

onMounted(() => {
  if (formOpen.value) void readDepartmentLabel()
  acceptDraft()
  return props.targetRequestId ? openTarget(props.targetRequestId) : refresh()
})
watch(() => props.targetRequestId, (target, previous) => {
  if (target) return openTarget(target)
  targetMessage.value = ''
  if (previous && selectedId.value === previous) returnToList()
})
let returning = false
onDeactivated(() => { returning = true })
onActivated(() => {
  if (returning) acceptDraft()
  if (returning && !loading.value && !creating.value && !acting.value) void refresh()
  returning = false
})
</script>

<template>
  <section class="expense-workspace" :data-testid="reviewer ? 'expense-review-panel' : 'expense-workflow-panel'"
    :aria-label="reviewer ? '费用审批' : '费用申请'">
    <p v-if="targetMessage" class="workspace-message" role="status">{{ targetMessage }}</p>
    <header v-if="!reviewer" class="workspace-toolbar">
      <h2>我的费用申请</h2>
      <UiButton v-if="fromChat || assistantExpense?.browse || (assistantExpense?.request?.id && selectedId === assistantExpense.request.id)"
        label="返回智能助手" variant="ghost" :disabled="creating" @click="backToChat" />
      <div v-if="access.canUpload && !formOpen" ref="formTrigger" class="workspace-actions">
        <UiButton :label="pendingSubmission ? '继续核对上次提交' : hasDraft ? '继续填写草稿' : '新建费用申请'" variant="primary" @click="openForm" />
      </div>
    </header>
    <form v-if="!reviewer && access.canUpload" v-show="formOpen && !selected" ref="formElement" class="expense-form" data-testid="expense-request-form" @submit.prevent="submit">
      <header class="workspace-toolbar">
        <h3>{{ pendingSubmission ? '核对费用申请' : correction ? '补充材料并重新申请' : '新建费用申请' }}</h3>
        <UiButton label="收起表单" variant="ghost" :disabled="creating" @click="closeForm" />
      </header>
      <div v-if="correction" class="expense-correction" role="status">
        <strong>{{ correction.stage }}驳回原因</strong>
        <p>{{ correction.note }}</p>
        <p>已带入原单的费用信息。请重新上传所需材料，提交后会生成新单，原单和原件仍保留。</p>
      </div>
      <fieldset class="expense-form__fields" :disabled="creating || Boolean(pendingSubmission?.fields)">
        <label>金额（元）<input v-model="form.amount" placeholder="最多两位小数" inputmode="decimal" required data-testid="expense-request-amount" /></label>
        <ExpenseTypeField v-model="form.expense_type" input-testid="expense-request-type" />
        <label>发生日期<input v-model="form.expense_date" type="date" required data-testid="expense-request-date" /></label>
        <label v-if="fromChat || form.city">发生城市（选填）<input v-model.trim="form.city" maxlength="40" data-testid="expense-city" /></label>
        <label class="expense-form__full">费用用途<textarea v-model="form.description" placeholder="填写业务事由和支出明细" rows="3" maxlength="1000" required data-testid="expense-request-description" /></label>
      </fieldset>
      <div class="expense-check">
        <RouterLink :to="{ name: 'expense-selfcheck', query: { from: 'expense' } }">核对报销标准</RouterLink>
        <span>可选。查看标准、所需材料和自查记录，返回后继续填写。</span>
      </div>
      <UiUpload label="票据和费用明细" accept=".jpg,.jpeg,.png,.pdf" :max-size-mb="10"
        hint="最多 5 份。提交前保留 24 小时，提交后审批人可查看。"
        pick-label="添加票据或明细"
        :items="files" :busy="fileBusy" :disabled="filesLocked" :error="fileError"
        @select="addFiles" @remove="removeFile" @retry="upload(files[$event])">
        <template #file="{ item }">
          <UiButton v-if="item.url" variant="ghost" class="expense-preview-link" :aria-label="'预览 ' + item.name" @click="previewFile = item">
            <img v-if="item.mime.startsWith('image/')" :src="item.url" alt="" />
            <FileText v-else :size="20" aria-hidden="true" />
            <span>{{ item.name }}</span>
          </UiButton>
          <template v-else>{{ item.name }}</template>
        </template>
      </UiUpload>
      <UiDialog :model-value="!!previewFile" :title="previewFile?.name" size="lg" @update:model-value="previewFile = null">
        <template v-if="previewFile">
          <iframe v-if="previewFile.mime === 'application/pdf'" :src="previewFile.url" :title="previewFile.name" class="expense-preview-pdf" />
          <img v-else :src="previewFile.url" :alt="previewFile.name" class="expense-preview-image" />
        </template>
        <template #footer><UiButton label="继续填写" @click="previewFile = null" /></template>
      </UiDialog>
      <small v-if="files.some(item => item.error)" role="status">请重试失败的材料，或移除后重新选择。</small>
      <p v-if="form.city && form.city.length + form.description.length + 6 > 1000" role="alert">城市和用途合计过长，请精简费用用途。</p>
      <p v-if="form.amount && !decimalAmount(form.amount)" role="alert">请输入大于零的金额，最多 12 位整数、2 位小数。</p>
      <p data-testid="expense-request-department">{{ departmentLabel ? '申请部门：' + departmentLabel : '按你的主部门提交' }}。提交后由该部门一审，再由财务复核。</p>
      <p v-if="createError" role="alert">{{ createError }}</p>
      <div class="workspace-actions">
        <template v-if="!pendingSubmission && (fromChat || hasDraft)">
          <UiButton variant="ghost" :disabled="creating || !!files.length" label="取消草稿" @click="cancelDraft" />
          <UiButton variant="secondary" :disabled="creating || fileBusy" :label="fromChat ? '保留草稿并返回' : '保留草稿'" @click="saveDraft" />
          <small>保存后本标签页可继续填写，最长 24 小时，退出登录后清除。{{ files.length ? '取消前请先移除附件。' : '' }}</small>
        </template>
        <UiButton v-if="pendingSubmission" label="核对上次提交" variant="secondary"
          :loading="checkingSubmission" :disabled="creating" @click="reconcileSubmission" />
        <UiButton type="submit" :label="pendingSubmission?.fields ? '用原内容重试' : '提交费用申请'"
          variant="primary" :loading="creating" :disabled="!canSubmit"
          data-testid="expense-request-submit" />
      </div>
    </form>

    <p v-if="selected && listError" role="alert">{{ listError }} <UiButton label="重新读取" :loading="loading" @click="refresh" /></p>
    <p v-if="receipt" ref="receiptRegion" class="workspace-message" role="status" tabindex="-1">{{ receipt }}</p>
    <div class="workspace-panes" :class="{ 'workspace-panes--detail': selected }">
      <section v-show="!selected && !formOpen" ref="requestList" class="expense-list" tabindex="-1" aria-label="费用单据列表" data-testid="expense-request-list">
        <header class="expense-list__toolbar">
          <div v-if="reviewer" role="group" aria-label="审批列表">
            <UiButton label="待我审批" size="sm" :variant="listView === 'assigned' ? 'secondary' : 'ghost'"
              :aria-pressed="listView === 'assigned'" :disabled="acting" @click="changeView('assigned')" />
            <UiButton label="已处理" size="sm" :variant="listView === 'handled' ? 'secondary' : 'ghost'"
              :aria-pressed="listView === 'handled'" :disabled="acting" @click="changeView('handled')" />
          </div>
          <div v-else role="group" aria-label="申请状态">
            <UiButton v-for="item in ownFilters" :key="item.id" :label="item.label" size="sm"
              :variant="filter === item.id ? 'secondary' : 'ghost'" :disabled="acting" :aria-pressed="filter === item.id" @click="filter = item.id" />
          </div>
          <UiButton label="刷新" variant="ghost" size="sm" :loading="loading" :disabled="acting" data-testid="expense-request-refresh" @click="refresh" />
        </header>
        <div class="expense-search">
          <UiSearchSuggestions v-model="search" label="查找费用单" placeholder="搜索申请人、用途、类型或单号"
            :items="suggestions" :more-available="total > 5" :disabled="acting" :maxlength="120"
            input-testid="expense-list-search" @select="selectRequest($event.row.id)"
            :status="loading ? '正在读取单据…' : listError" />
          <div class="expense-filters">
            <UiButton variant="ghost" size="sm" :disabled="acting" @click="oldest = !oldest">{{ oldest ? '最早在前 ↑' : '最新在前 ↓' }}</UiButton>
            <details><summary>费用日期{{ since || until ? '（已筛选）' : '' }}</summary>
              <label>从 <input type="date" v-model="since" :disabled="acting" /></label>
              <label>至 <input type="date" v-model="until" :disabled="acting" /></label>
            </details>
            <UiButton v-if="hasConditions" variant="ghost" size="sm" :disabled="acting" @click="resetSearch(true)">重置筛选</UiButton>
          </div>
          <span role="status" v-if="invalidDates">结束日期不能早于开始日期</span>
          <span v-else-if="listLoaded && !loading && !listError" role="status">共 {{ total }} 张单据</span>
        </div>
        <p v-if="listError" class="expense-list__empty" role="alert">{{ listError }}</p>
        <p v-else-if="loading && !requests.length" class="expense-list__empty" role="status">正在读取费用单据…</p>
        <p v-else-if="listLoaded && !requests.length" class="expense-list__empty">
          {{ hasConditions ? '没有符合条件的单据，请调整筛选条件。' : listView === 'assigned' ? '暂无分配给你的待审批单据。' : listView === 'handled' ? '暂无已处理的费用单据。' : '暂无费用申请。' }}
        </p>
        <ul v-if="requests.length" class="expense-list__rows">
          <li v-for="request in requests" :key="request.id">
            <UiButton custom-layout type="button" class="expense-list__row" data-testid="expense-request-row"
              :aria-pressed="selectedId === request.id" :data-expense-request-id="request.id" @click="selectRequest(request.id)">
              <span class="expense-list__name">{{ request.expense_type }} <small>尾号 {{ request.id.slice(-8) }}</small></span>
              <strong class="expense-list__amount">¥{{ expenseAmount(request.amount) }}</strong>
              <span class="expense-list__context">
                {{ reviewer ? request.applicant + ' · ' : '' }}{{ request.department_name || request.department }} · {{ request.expense_date }}
              </span>
              <span class="expense-list__status">{{ listStatus(request) }}</span>
              <span v-if="request.description" class="expense-summary">{{ request.description }}</span>
            </UiButton>
          </li>
        </ul>
        <nav v-if="pages > 1" class="expense-filters" aria-label="费用单分页">
          <UiButton v-if="phone && pageNumber < pages" label="加载更多单据" :disabled="loading" @click="turnPage(pageNumber + 1)" />
          <template v-else-if="!phone">
            <UiButton size="sm" label="上一页" :disabled="pageNumber === 1 || loading" @click="turnPage(pageNumber - 1)" />
            <span>{{ pageNumber }} / {{ pages }}</span>
            <UiButton size="sm" label="下一页" :disabled="pageNumber >= pages || loading" @click="turnPage(pageNumber + 1)" />
            <input v-model.number="jump" type="number" min="1" :max="pages" aria-label="要去的页码" @keydown.enter.prevent="turnPage(jump)" />
            <UiButton size="sm" label="跳转" :disabled="loading || !Number.isInteger(jump) || jump < 1 || jump > pages" @click="turnPage(jump)" />
          </template>
        </nav>
      </section>
      <div v-if="selected" ref="detailRegion" tabindex="-1" class="expense-workspace__detail">
        <ExpenseRequestDetail :request="selected" :view="listView" :decision="decisions[selected.id] || blankDecision"
          :loading="loading" :copy-blocked="copyBlocked"
          @back="returnToList" @copy="copyRejectedRequest(selected)" @note="editNote(selected.id, $event)"
          @refresh="refresh" @decide="decide(selected, $event)" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.expense-workspace { display: grid; gap: 16px; min-width: 0; margin-block: 16px; color: var(--text-1); container: expenses / inline-size; }
.workspace-toolbar, .workspace-actions { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px; }
.workspace-toolbar h2, .workspace-toolbar h3 { margin: 0; }
.workspace-toolbar h2 { font-size: clamp(1.25rem, 2.5vw, 1.65rem); }
.workspace-toolbar h3 { font-size: 1.125rem; }
.workspace-actions { justify-content: flex-end; }
.workspace-panes { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; align-items: start; }
.expense-list { min-width: 0; border: 1px solid var(--border-1); border-radius: var(--r-md); background: var(--surface-1); }
.expense-workspace__detail { min-width: 0; scroll-margin-block: 12px 84px; }
.expense-list__toolbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; padding: 8px; border-bottom: 1px solid var(--border-1); }
.expense-list__toolbar [role='group'] { display: flex; flex-wrap: wrap; gap: 2px; }
.expense-list__rows { list-style: none; margin: 0; padding: 0; }
.expense-search { display: grid; gap: 8px; padding: 12px; font-size: 14px; color: var(--text-2); }
.expense-filters, .expense-check { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.expense-filters summary { cursor: pointer; padding-block: 8px; }
.expense-filters details[open] { width: 100%; }
.expense-filters input { border: 1px solid var(--border-2); border-radius: 8px; padding: 6px; font: inherit; color: var(--text); }
.expense-check { padding: 10px 12px; border-radius: 10px; background: var(--surface-3); font-size: 14px; color: var(--text-2); }
.expense-check a { color: var(--accent); font-weight: 600; text-decoration: none; }
.expense-check a:hover { text-decoration: underline; }
.expense-filters input[type=number] { width: 4.5em; }
.expense-summary { grid-column: 1 / -1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); font-size: 14px; }
.expense-list__rows li + li { border-top: 1px solid var(--border-1); }
.expense-list__row { scroll-margin-block: 16px calc(84px + env(safe-area-inset-bottom)); width: 100%; display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 6px 8px; background: transparent; border: 0; border-inline-start: 3px solid transparent; padding: 14px 12px; font: inherit; color: inherit; text-align: start; cursor: pointer; }
.expense-list__row:hover { background: var(--surface-2); }
.expense-list__row[aria-pressed='true'] { background: color-mix(in srgb, var(--accent) 8%, var(--surface-2)); border-inline-start-color: var(--accent); }
.expense-list__row:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.expense-list__name { font-weight: 650; overflow-wrap: anywhere; }
.expense-list__name small { display: inline-block; color: var(--text-2); font-weight: 400; font-size: .78rem; }
.expense-list__amount { font-size: .92rem; font-variant-numeric: tabular-nums; }
.expense-list__context, .expense-list__status { font-size: .78rem; color: var(--text-2); overflow-wrap: anywhere; }
.expense-list__status { text-align: end; }
.expense-list__empty { margin: 0; padding: 18px 12px; color: var(--text-2); }
.expense-list__more { margin: 10px 12px; }
.expense-form { display: grid; gap: 16px; padding: clamp(16px, 3vw, 24px); border-radius: var(--r-md); border: 1px solid var(--border-1); background: var(--surface-1); }
.expense-form__fields { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 16px; border: 0; padding: 0; margin: 0; min-width: 0; }
.expense-form { grid-template-columns: minmax(0,1fr); padding-bottom: max(16px, env(safe-area-inset-bottom)); }
.expense-form :deep(.ui-upload) { padding: 0; border: 0; border-radius: 0; background: transparent; gap: 8px; }
.expense-form :deep(.ui-upload__dropzone) { justify-content: flex-start; flex-wrap: wrap; min-height: 44px; padding: 8px 14px; background: var(--surface-2); }
.expense-form :deep(.ui-upload__item) { gap: 8px; padding: 6px 12px; border-radius: 10px; border: 1px solid var(--border-1); grid-template-columns: minmax(0, 1fr) auto minmax(0, auto) auto; }
.expense-form :deep(.ui-upload__bar) { display: none; }
.expense-form :deep(.ui-upload__status), .expense-form :deep(.ui-upload__name) { white-space: normal; overflow-wrap: anywhere; font-family: inherit; }
.expense-form :deep(.ui-upload__name) { font-size: 14px; font-weight: 600; }
.expense-form :deep(.ui-upload__action), .expense-form :deep(.ui-upload__pick) { min-height: 40px; color: var(--accent); }
.expense-form :deep(.ui-upload__status:not(.ui-upload__status--failed)) { color: var(--success); }
.expense-form__full { grid-column: 1 / -1; }
.expense-correction { display: grid; gap: 6px; padding: 14px; background: #fff7eb; color: #804516; border-radius: 10px; overflow-wrap: anywhere; }
.expense-preview-link { display: flex; padding: 4px; max-width: 100%; white-space: normal; text-align: left; color: var(--accent); }
.expense-preview-link span { overflow-wrap: anywhere; }
.expense-preview-link :deep(.ui-button__label) { display: flex; align-items: center; gap: 8px; min-width: 0; white-space: normal; }
.expense-preview-link :deep(.ui-button__label > :first-child) { flex-shrink: 0; }
.expense-preview-link img { width: 52px; height: 38px; object-fit: cover; border-radius: 5px; border: 1px solid var(--border-1); }
.expense-preview-image { display: block; max-width: 100%; max-height: 60dvh; margin: auto; }
.expense-preview-pdf { border: 0; width: 100%; height: 60dvh; }
.expense-form label { display: grid; gap: 8px; min-width: 0; font-weight: 600; }
.expense-form input, .expense-form textarea { inline-size: 100%; box-sizing: border-box; min-inline-size: 0; padding: 10px 12px; border-radius: var(--r-sm); border: 1px solid var(--border-2); color: inherit; background: var(--surface-1); font: inherit; font-weight: 400; }
.expense-form textarea { resize: vertical; }
.expense-form p { margin: 0; color: var(--text-2); }
.expense-form [role='alert'], .expense-list__empty[role='alert'] { color: var(--danger); }
.workspace-message { margin: 0; padding: 10px 14px; color: var(--text-1); background: var(--surface-2); border-inline-start: 3px solid var(--success); border-radius: var(--r-sm); }
@container expenses (width < 43rem) {
  .expense-form__fields { grid-template-columns: minmax(0,1fr); gap: 12px; }
  .expense-form :deep(.ui-upload__item) { grid-template-columns: minmax(0,1fr) minmax(0,1fr) auto; gap: 2px 8px; }
  .expense-form :deep(.ui-upload__name) { grid-column: 1 / -1; }
  .expense-form :deep(.ui-upload__item-actions) { justify-self: end; white-space: nowrap; }
  .expense-form :deep(.ui-upload__item:has(.ui-upload__status--failed)) { grid-template-columns: minmax(0,1fr) auto; }
  .expense-form :deep(.ui-upload__status--failed) { grid-row: 2; grid-column: 1 / -1; line-height: 1.5; margin-top: 4px; }
  .expense-form :deep(.ui-upload__dropzone) { justify-content: center; gap: 4px; padding: 6px; }
  .expense-form :deep(.ui-upload__icon), .expense-form :deep(.ui-upload__tip) { display: none; }
  .expense-form :deep(.ui-upload__pick) { width: 100%; border: 0; background: transparent; }
  .expense-form :deep(.ui-upload__hint) { font-size: 13px; }
  .expense-form :deep(.ui-upload__action), .expense-form :deep(.ui-upload__pick) { min-height: 44px; }
  .expense-form .workspace-actions { scroll-margin-bottom: calc(88px + env(safe-area-inset-bottom)); }
  .expense-form .workspace-actions .ui-button { width: 100%; }
}
</style>
