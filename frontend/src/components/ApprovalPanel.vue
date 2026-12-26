<script setup>
import ReviewTasks from './integrations/ReviewTasks.vue'
import HistorySearch from './ui/HistorySearch.vue'
import HistoryPages from './ui/HistoryPages.vue'
import { useWorkspaceAccess } from '../composables/useWorkspaceAccess'
const access = useWorkspaceAccess()
import { computed, inject, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
const router = useRouter()
const returnPage = computed(() => {
  const origin = router?.currentRoute?.value?.query?.from
  if (origin === 'expense') return { name: 'expense-approval', label: '返回费用申请' }
  if (origin === 'chat') return { name: 'chat', label: '返回问答' }
  return { name: 'overview', label: '返回工作台' }
})
import { api } from '../lib/api'
import { errorDetail, isPermissionDenied } from '../lib/http'
import { errorCodeOf, isRetryable, normalizeError } from '../lib/errcodes'
import { UiButton, UiEmptyState, UiErrorState, UiSelect } from './ui'
import HitlPendingPanel from './hitl/HitlPendingPanel.vue'
import ExpenseReviewTasks from './expense/ExpenseReviewTasks.vue'
import ExpenseBatchCheck from './expense/ExpenseBatchCheck.vue'
import ExpenseTypeField from './expense/ExpenseTypeField.vue'

const props = defineProps({ mode: { type: String, default: 'all' } })
const showPending = computed(() => props.mode !== 'selfcheck')
const showSelfcheck = computed(() => props.mode !== 'pending')

// R40 判据③：比较用的标准不由这一屏持有。这枚值是发给后端的【口径】，不是一个数 ——
// 它要求服务端去知识库里把标准检索出来（app/approval/assistant.py 的
// resolve_standard_from_knowledge_base），取不到就回 null，由屏上如实说「未给出」。
// 本文件里从此不许再出现 standard 常量：那等于把客户的制度阈值抄死在界面里。
const STANDARD_SOURCE_AUTO = 'auto_from_knowledge_base'

// R247 判据②：知识库检索不到那一个标准时，后端不猜数，直接回 503 + 这一枚稳定码
// （app/api/v1/intelligence.py 的 approval_precheck）。它既不是「跑挂了」也不是「没有数据」，
// 是「此刻取不到比的那个数」—— 所以单独一张脸，与通用失败分开画（无权限 / 空 / 降级 / 错误）。
const KB_UNAVAILABLE_CODE = 'retrieval_unavailable'

// R277 判据①：部门那一格被拒时后端吐的是 DEPARTMENT_SELF_REPORT_DENIED（枚名见下），
// 出处 app/common/authorization.py::verify_department_self_report。R270 已把它收进字典并
// 折向 validation_error，所以它今天【不再是】isPermissionDenied 那一张脸：这是一次被拒的
// 请求，不是一格可计算的范围，也不是一句「你没权限」。
const DEPARTMENT_OVERRIDE_CODE = 'department_override_denied'

const isAdministrator = access.value.admin
const departmentName = ref('')
const departmentAvailable = ref(false)
const departments = ref(null)
const directoryUnavailable = ref(false)
const selectedDepartment = ref('')
const departmentOptions = computed(() => [
  { value: '', label: '本人部门' },
  ...(departments.value || []).map(({ key, name }) => ({ value: key, label: name })),
])

async function readOwnDepartment() {
  try {
    const { data } = await api.get('/profile')
    const profile = data?.profile
    if (typeof profile?.department !== 'string') return
    departmentAvailable.value = true
    departmentName.value = profile.department_name || profile.department
  } catch (_) {
    // The initial check can continue using the caller's current server-side identity.
  }
}

async function readDepartmentOptions() {
  try {
    const { data } = await api.get('/admin/departments')
    if (!Array.isArray(data?.departments)) throw new Error()
    departments.value = data.departments
    directoryUnavailable.value = false
  } catch (_) {
    departments.value = null
    selectedDepartment.value = ''
    directoryUnavailable.value = true
  }
}

async function enterSelfcheck() {
  if (isAdministrator) void readDepartmentOptions()
  await readOwnDepartment()
}

const expenseMaterials = {
  receipt: '原始凭证',
  business_purpose: '业务用途说明',
  approval: '批准材料',
}
const pendingCheck = inject('expenseCheckDraft', null)
const initialCheck = props.mode === 'selfcheck' && returnPage.value.name === 'expense-approval' ? pendingCheck?.value : null
if (pendingCheck) pendingCheck.value = null
const form = ref({ amount: '', expense_type: '', expense_date: '', materials: [], ...initialCheck })
const lodgingCity = ref('')
const perNight = ref(false)
const lodging = computed(() => /住宿|酒店|宾馆/.test(form.value.expense_type))
const cityFromType = computed(() => {
  const city = form.value.expense_type.trim().match(/^(.+?)(?:的)?(?:住宿费?|酒店费?|宾馆费?)$/)?.[1]
  return !city || /^(出差|差旅|酒店|因公出差|宾馆)$/.test(city) ? '' : city
})
const lodgingHint = computed(() => {
  if (!lodging.value) return ''
  if (!lodgingCity.value.trim()) return '请填住宿城市，以便查找当地标准。'
  if (!form.value.expense_date) return '请选择发生日期，以便核对当时的标准。'
  if (!perNight.value) return '请确认金额是一个人住一晚的费用。'
  return ''
})
watch(() => form.value.expense_type, () => {
  lodgingCity.value = cityFromType.value
  perNight.value = false
}, { immediate: true })
if (initialCheck?.lodging_city && lodging.value) lodgingCity.value = initialCheck.lodging_city
watch(() => form.value.amount, () => { perNight.value = false })
const result = ref(null)
const previousChecks = ref([])
const historyError = ref('')
const historyBusy = ref(false)
const showingHistory = ref(false)

const historyQuery = ref('')
const historyTerm = ref('')
const historyOffset = ref(0)
const historyNext = ref(null)
const historyOldest = ref(false)
const historySize = 5
const historyPanel = ref(null)
function receiptLabel(row) {
  const name = row.lodging_city ? row.lodging_city + '住宿费' : row.expense_type
  return String(name).replace(/^【验收补样】\s*/, '') + ' · ' + row.amount + ' ' +
    (row.currency === 'CNY' ? '元' : row.currency) + ' · ' + (row.expense_date || row.created_at || '').slice(0, 10)
}
async function suggestChecks(q, signal) {
  const { data } = await api.get('/approval/prechecks', { params: { q, limit: 6, oldest: historyOldest.value }, signal })
  return data.receipts.map(row => ({ id: row.receipt_id, label: receiptLabel(row), detail: '自查时间 ' + new Date(row.created_at).toLocaleString() }))
}
async function readPrechecks(offset = 0, q = historyTerm.value, oldest = historyOldest.value) {
  if (historyBusy.value) return
  historyBusy.value = true
  historyError.value = ''
  try {
    const { data } = await api.get('/approval/prechecks', { params: { q, offset, limit: historySize, oldest } })
    historyOffset.value = offset
    historyNext.value = data.next_offset
    historyTerm.value = q
    historyOldest.value = oldest
    if (!Array.isArray(data?.receipts)) throw new Error('自查记录返回不完整')
    previousChecks.value = data.receipts
  } catch (err) {
    previousChecks.value = []
    historyError.value = errorDetail(err, '自查记录读取失败')
  } finally {
    historyBusy.value = false
  }
}

async function showPrecheck(id) {
  if (loading.value || historyBusy.value) return
  historyBusy.value = true
  historyError.value = ''
  try {
    const { data } = await api.get('/approval/prechecks/' + encodeURIComponent(id))
    result.value = data
    showingHistory.value = true
    await nextTick()
    historyPanel.value?.parentElement?.querySelector('.result-card')?.scrollIntoView({ block: 'nearest' })
    error.value = ''
    failed.value = false
    readingAt.value = ''
  } catch (err) {
    historyError.value = errorDetail(err, '这条自查记录无法读取')
  } finally {
    historyBusy.value = false
  }
}
const loading = ref(false)
const error = ref('')
const failed = ref(false)
const denied = ref(false)
// R277 判据②之二：这颗「重新预审」的有无改吃字典那枚 retryable，不再跟 !denied 走。
// 跟 !denied 会说谎 —— 它断言「只要有权限，重发就有救」，而 department_override_denied
// 原样重发必然再被拒（字典明写 retryable:false），摆出来就是一枚死控件（G20 那一族）。
// 出口是 lib/errcodes.js::isRetryable；改回即红的钉在本单 r277 件 ②之二。
const failureRetryable = ref(true)
// R277 判据①：「部门填的不是你的」既不是没权限也不是跑挂了，单独一格，不与那两张脸共用。
const departmentRefused = ref(false)
// R247 判据②：降级（知识库此刻取不到标准）与错误（这一发压根没跑完）是两张脸，不共用一句话。
const degraded = ref(false)
const readingAt = ref('')

// 下面四枚都是【读响应】的派生值：界面无从知道标准是多少，所以只能说服务端回了什么。
// 服务端没回口径时不替它编出处 —— 那一格宁可说一句没回话，也不画一张像结论的脸。
const standardFromServer = computed(
  () => result.value !== null && result.value.standard_source === STANDARD_SOURCE_AUTO,
)
const standardGiven = computed(() => standardFromServer.value && result.value.standard != null)
const standardEvidence = computed(() => (standardFromServer.value && result.value.standard_evidence) || [])
const standardLabel = computed(() => {
  if (!standardFromServer.value) return '未确认制度来源'
  return standardGiven.value ? result.value.standard : '暂无适用标准'
})
const dateStatusText = computed(() => ({
  matched: '已按费用发生日期核对制度适用范围。',
  no_applicable_policy: '未找到适用于该日期的费用标准。',
  overlapping: '多份费用制度同时覆盖该日期，请核对适用版本。',
})[result.value?.policy_date_status] || (result.value?.expense_date ? '未记录该日期适用的制度，请重新核对。' : '未填写费用发生日期，尚未核对制度适用范围。'))

// 失败那一张脸的说法：部门被拒 / 无权限 / 降级 / 真失败各说各的，全部是人话，不带码名。
const failureTitle = computed(() => {
  if (departmentRefused.value) return '只能查询本人所属部门的费用标准'
  if (denied.value) return '当前账号无权进行费用自查'
  if (degraded.value) return '未能读取报销标准'
  return '未能完成自查'
})
const failureCopy = computed(() => {
  if (degraded.value) {
    return '暂时无法判断是否超标。请稍后重试，或联系管理员核对公司制度。'
  }
  return error.value
})

// 读数只报钟点：这一屏装不出秒级精度，报个大概时间比装作精确诚实。
const pad2 = value => String(value).padStart(2, '0')
const clockOf = stamp => {
  const date = new Date(stamp)
  return pad2(date.getHours()) + ':' + pad2(date.getMinutes())
}
const readingLine = computed(() => readingAt.value ? '自查时间 ' + readingAt.value : '')
const canCheck = computed(() => Number.isFinite(form.value.amount) && form.value.amount > 0
  && Boolean(form.value.expense_type.trim()) && !lodgingHint.value && !historyBusy.value && !loading.value)
watch([form, selectedDepartment, lodgingCity, perNight], () => {
  result.value = null
  failed.value = false
  showingHistory.value = false
  readingAt.value = ''
}, { deep: true })

const checkResult = ref(null)
async function submitCheck() {
  if (!canCheck.value) return
  const departmentKey = isAdministrator ? selectedDepartment.value : ''
  const payload = { ...form.value, expense_type: lodging.value ? '住宿费' : form.value.expense_type.trim(), department: '',
    ...(lodging.value ? { lodging_city: lodgingCity.value.trim(), amount_per_person_night: perNight.value } : {}),
    ...(departmentKey ? { department_key: departmentKey } : {}),
    expense_date: form.value.expense_date || null,
    materials: [...form.value.materials].sort(), standard_source: STANDARD_SOURCE_AUTO }
  showingHistory.value = false
  result.value = null
  loading.value = true
  error.value = ''
  failed.value = false
  denied.value = false
  failureRetryable.value = true
  departmentRefused.value = false
  degraded.value = false
  readingAt.value = ''
  try {
    const response = await api.post('/approval/precheck', { ...payload, retain_result: true })
    result.value = response.data
    if (response.data?.receipt_id) {
      if (historyPanel.value?.open) await readPrechecks()
    }
    const fetchedAt = Date.now()
    readingAt.value = clockOf(fetchedAt)
  } catch (err) {
    // 判据⑤：句子一律出自字典，这一屏不再自己编一句「当前账号没有做预审的权限」——
    // 同一枚 403 今天按权限维度与按部门维度各有说法（app/common/policy.py 那一族原因码经
    // lib/errcodes.js 分开讲），界面替它挑一种因由就是说半句真话。
    const verdict = normalizeError(err)
    denied.value = isPermissionDenied(err)
    // 能不能重发由字典说（denied 只管「这张脸叫什么」，它管不了「按了有没有用」）。
    failureRetryable.value = isRetryable(err)
    departmentRefused.value = !denied.value && verdict.rawCode === DEPARTMENT_OVERRIDE_CODE
    degraded.value = !denied.value && !departmentRefused.value && errorCodeOf(err) === KB_UNAVAILABLE_CODE
    failed.value = true
    result.value = null
    // 句子出处只有一处：R281 把「形状 2 的信封 message 占人话位」改判之后，errorDetail() 对
    // department_override_denied（LEGACY_ALIASES 在册）出的已经是字典那句中文，后端那句英文改走
    // rawMessage。原先这两行的三元是给那个洞打的现场补丁，今天补丁与 errorDetail 逐字同一
    // （等值性由 lib/__tests__/r281-dictionary-voice.test.js:155 钉着），留着就是给同一句话开第二条出口。
    // departmentRefused 本身照留：frontend/src/lib/__tests__/r281-dictionary-voice.test.js:174 它驱动失败卡那张脸（frontend/src/lib/__tests__/r281-dictionary-voice.test.js:89 的标题），管的是脸不是句子。
    error.value = errorDetail(err, '未能完成费用自查')
  } finally {
    loading.value = false
    await nextTick()
    if (typeof window !== 'undefined' && window.matchMedia?.('(max-width: 760px)').matches) {
      checkResult.value?.focus({ preventScroll: true })
      checkResult.value?.scrollIntoView({ block: 'start' })
    }
  }
}

onMounted(() => { if (showSelfcheck.value) void enterSelfcheck() })
watch(showSelfcheck, enabled => { if (enabled) void enterSelfcheck() })
</script>

<template>
  <div class="panel-shell" data-testid="approval-panel">
    <header class="panel-head" hidden>
      <div>
        <h3>{{ showPending ? '待办事项' : '费用制度自查' }}</h3>
      </div>
    </header>

    <!-- 这句话已经过时：R13 那半条端点早就落了地，R168 把「等你拍板」那一问从对话流里抽出来，
         接的就是 GET /hitl/pending + POST /approve 两条真端点 —— 也就是下面这一整块。 -->
    <ReviewTasks v-if="showPending"/>
    <ExpenseReviewTasks v-if="showPending">
      <HitlPendingPanel />
    </ExpenseReviewTasks>

    <template v-if="showSelfcheck">

    <aside class="scope-note" data-testid="approval-scope-note">
      <div class="check-links">
        <UiButton v-if="router" variant="ghost" size="sm" :label="returnPage.label"
          @click="router.push({ name: returnPage.name })" />
        <ExpenseBatchCheck :materials="expenseMaterials" :department-key="selectedDepartment" :can-export="access.canAnalyze" />
      </div>
      <p>按公司制度核对费用和材料。自查仅供参考，不会提交申请或改变审批进度。</p>
      <p v-if="initialCheck && Object.values(initialCheck).some(Boolean)">已带入申请草稿，修改自查信息不会更改申请。</p>
    </aside>

    <div class="panel-grid">
      <section class="panel-card">
        <div class="section-head"><h4>费用信息</h4></div>
        <div class="form-grid">
          <label><span>金额（元）</span><input v-model.number="form.amount" type="number" inputmode="decimal" min="0.01" step="0.01" placeholder="填写实际金额" :disabled="loading || historyBusy" required /></label>
          <UiSelect
            v-if="isAdministrator && departments"
            v-model="selectedDepartment" searchable
            label="部门"
            :options="departmentOptions"
            :disabled="loading || historyBusy"
            data-testid="selfcheck-department-select"
          />
          <div v-else>
            <span>部门</span>
            <p data-testid="selfcheck-department">{{ departmentAvailable ? (departmentName || '未分配部门') : '按本人所属部门自查' }}</p>
            <p v-if="isAdministrator && directoryUnavailable">部门目录暂时不可用，可继续按本人部门自查。</p>
          </div>
          <ExpenseTypeField v-model="form.expense_type" :disabled="loading || historyBusy" input-testid="selfcheck-expense-type" />
          <label><span>费用发生日期</span><input v-model="form.expense_date" type="date" :disabled="loading || historyBusy" /></label>
        </div>
        <section v-if="lodging" class="lodging-info">
          <label>住宿城市
            <input v-model="lodgingCity" data-testid="selfcheck-lodging-city" maxlength="40" placeholder="填写实际住宿城市"
              :disabled="loading || historyBusy" required />
          </label>
          <label class="night-confirm">
            <input type="checkbox" v-model="perNight" data-testid="selfcheck-lodging-nightly"
              :disabled="loading || historyBusy || !form.amount" />
            <span>我确认{{ form.amount ? ' ' + form.amount + ' 元' : '填写的金额' }}是每人每晚的费用</span>
          </label>
          <p>多人或多晚住宿，请按实际房费分别核对。</p>
          <p v-if="lodgingHint" role="status">{{ lodgingHint }}</p>
        </section>
        <fieldset class="material-checklist" :disabled="loading || historyBusy">
          <legend>手边已有的材料（选填）</legend>
          <p>勾选已准备好的材料，自查时会提醒你还缺什么。这里的勾选不会把材料交给审批人。</p>
          <label v-for="(label, key) in expenseMaterials" :key="key">
            <input v-model="form.materials" type="checkbox" :value="key" />
            <span>{{ label }}</span>
          </label>
        </fieldset>
        <p class="source-hint" data-testid="approval-standard-source-hint">
          报销标准与依据由系统从知识库查询，无法在此手动修改。
        </p>
        <div class="actions">
          <UiButton class="primary-btn" variant="primary" :loading="loading" :disabled="!canCheck" :label="loading ? '正在自查' : result ? '重新自查' : '开始自查'" data-testid="run-approval" @click="submitCheck" />
        </div>
      </section>

      <section ref="checkResult" class="panel-card" tabindex="-1" aria-label="自查结论">
        <div class="section-head"><h4>自查结论</h4></div>
        <UiErrorState
          v-if="failed"
          :title="failureTitle"
          :description="failureCopy"
          :retryable="failureRetryable"
          retry-text="重新自查"
          :busy="loading"
          dense
          @retry="submitCheck"
        />
        <p v-else-if="loading" role="status">正在核对费用标准…</p>
        <UiEmptyState v-else-if="!result" :title="lodgingHint || '填写费用信息后，点击「开始自查」'" dense />
        <div v-else class="result-card">
          <div class="result-top">
            <strong>{{ result.status }}</strong>
            <span class="badge">{{ showingHistory ? '历史自查' : '自查结果' }}</span>
          </div>
          <p v-if="result.lodging_notice" class="lodging-notice" role="status">{{ result.lodging_notice }}</p>
          <p v-if="readingLine" class="reading-age" data-testid="approval-reading-age">{{ readingLine }}</p>
          <div class="result-grid">
            <span v-if="result.lodging_city">住宿城市 {{ result.lodging_city }}</span>
            <span v-if="result.amount_per_person_night">按每人每晚核对</span>
            <span v-if="result.department_name || result.department">部门 {{ result.department_name || result.department }}</span>
            <span>金额：{{ result.amount }}</span>
            <span data-testid="approval-standard">标准：{{ standardLabel }}</span>
            <span v-if="standardGiven && !result.lodging_notice" data-testid="approval-excess">超出：{{ result.excess_amount == null ? '无法判断' : result.excess_amount }}</span>
            <span v-if="standardGiven && !result.lodging_notice" data-testid="approval-ratio">超出比例：{{ result.excess_ratio == null ? '无法判断' : (Math.max(0, Number(result.excess_ratio)) * 100).toFixed(1) + '%' }}</span>
          </div>
          <p v-if="!result.lodging_notice" class="source-line" data-testid="approval-standard-source" :data-standard-source="result.standard_source || ''">
            {{ standardGiven ? '标准来自知识库。' : '未从知识库取得可用标准，不能判断是否超标。' }}
          </p>
          <div v-if="standardEvidence.length && !result.policy_documents?.length" class="chips" data-testid="approval-standard-evidence">
            <span v-for="item in standardEvidence" :key="item" class="chip">{{ item }}</span>
          </div>
          <p data-testid="approval-policy-date">
            <span v-if="result.expense_date">费用发生日期 {{ result.expense_date }}。 </span>{{ dateStatusText }}
          </p>
          <p v-if="Array.isArray(result.missing_materials)" data-testid="approval-missing-materials">
            {{ result.missing_materials.length
              ? '按勾选仍需补齐：' + result.missing_materials.map(key => expenseMaterials[key]).join('、')
              : '已勾选全部自查材料，内容仍需核对。' }}
          </p>
          <ul v-if="result.policy_documents?.length" data-testid="precheck-policy-versions">
            <li v-for="source in result.policy_documents" :key="source.filename + ':' + source.version">
              <a target="_blank" rel="noopener noreferrer" :href="'/docs?document=' + encodeURIComponent(source.filename) + '&version=' + source.version">
                {{ source.filename }} · 版本 {{ source.version }}
              </a>
            </li>
          </ul>
          <p v-if="result.policy_deadline" class="policy-deadline" data-testid="precheck-deadline"><strong>提交期限</strong><br />{{ result.policy_deadline.replace(/^>\s*/gm, '') }}</p>
          <p v-if="result.history_status === 'saved'" role="status">已保存到历史自查。</p>
          <p v-if="result.history_status === 'unavailable'" role="status">本次结果未能保存到历史。</p>
          <p v-if="!result.lodging_notice" class="recommendation">{{ result.recommendation }}</p>
        </div>
        <details class="precheck-history" data-testid="precheck-history" ref="historyPanel" @toggle="$event.target.open && readPrechecks(historyOffset)">
          <summary>历史自查</summary>
          <HistorySearch v-model="historyQuery" label="查找历史自查" placeholder="城市、金额、费用日期" :pending="historyBusy || loading" :applied="historyTerm"
            :suggest="suggestChecks" :context="String(historyOldest)" @search="readPrechecks(0, $event)" @select="showPrecheck($event.id)" />
          <HistoryPages label="自查记录翻页" :offset="historyOffset" :size="historySize" :next="historyNext" :busy="historyBusy || loading"
            :oldest="historyOldest" @move="readPrechecks($event)" @sort="readPrechecks(0, historyTerm, $event)" />
          <p v-if="historyTerm && historyQuery !== historyTerm">当前结果 · {{ historyTerm }}</p>
          <p v-if="historyBusy" role="status">正在读取自查记录…</p>
          <p v-else-if="historyError" role="status">{{ historyError }}</p>
          <p v-else-if="!previousChecks.length">{{ historyTerm ? '没有匹配的自查记录。' : '没有已保存的自查记录。' }}</p>
          <ul v-if="previousChecks.length">
            <li v-for="row in previousChecks" :key="row.receipt_id">
              <UiButton
                variant="ghost" :disabled="historyBusy"
                :label="receiptLabel(row)"
                @click="showPrecheck(row.receipt_id)"
              />
            </li>
          </ul>
        </details>
      </section>
    </div>
    </template>
  </div>
</template>

<style scoped>
.lodging-info { display: grid; gap: 10px; padding: 14px; margin-top: 12px; border-radius: 12px; background: var(--surface-3); }
.lodging-info input:not([type]) { display: block; box-sizing: border-box; width: 100%; min-width: 0; margin-top: 5px; padding: 10px 12px; font-size: 16px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface-1); color: var(--ink); }
.lodging-info p { margin: 0; color: var(--ink-soft); font-size: 14px; }
.lodging-info [role="status"] { color: var(--accent); }
.lodging-info .night-confirm { display: flex; align-items: center; gap: 8px; font-size: 15px; }
.lodging-info .night-confirm input { flex: none; margin: 0; width: 19px; height: 19px; accent-color: var(--accent); }
.panel-head[hidden] { display: none; }

.policy-deadline {
  white-space: pre-line;
}

.precheck-history {
  margin-block: var(--s-3);
}

.check-links { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; width:100%; }
.scope-note { justify-items: start; }
.scope-note .check-links > .ui-button:first-child { color: var(--accent); padding-inline: 0 8px; }
.form-grid input { box-sizing: border-box; width: 100%; min-width: 0; padding: 10px 12px; border: 1px solid var(--border-2); border-radius: 9px; color: var(--text-1); background: var(--surface-1); font-size: 16px; }
.form-grid label { min-width: 0; font-size: 14px; }
.scope-note {
  display: grid;
  gap: var(--s-1);
  margin-top: var(--s-2);
  padding: var(--s-3);
  border: 1px solid var(--line);
  border-left: 3px solid var(--cyan);
  border-radius: var(--radius-sm);
}

.scope-note strong {
  color: var(--text);
  font-size: var(--t-sm);
  font-weight: 600;
}

.scope-note p {
  margin: 0;
  color: var(--muted);
  font-size: var(--t-xs);
  line-height: 1.6;
}

.panel-grid {
  display: grid;
  grid-template-columns: .95fr 1.05fr;
  gap: 16px;
}

.form-grid,
.result-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

label {
  display: grid;
  gap: 6px;
  color: var(--muted);
  font-size: 12px;
}

.material-checklist {
  margin: var(--s-3) 0 0;
  min-inline-size: 0;
  padding: 12px 16px;
  border-radius: 10px;
  border: 1px solid var(--border-1);
}

.material-checklist p {
  margin: 0;
  font-size: var(--t-xs);
}

.material-checklist label {
  display: flex;
  align-items: center;
  min-height: 44px;
  cursor: pointer;
}

.material-checklist input[type='checkbox'] {
  flex: none;
  width: 18px;
  height: 18px;
  min-height: 0;
  margin: 0;
  padding: 0;
}

.material-checklist input[type='checkbox']:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}

.source-hint,
.source-line {
  margin: var(--s-2) 0 0;
  color: var(--muted);
  font-size: var(--t-xs);
  line-height: 1.6;
}

.source-line {
  padding: var(--s-2);
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-sm);
}

.reading-age {
  margin: 0;
  padding: var(--s-2);
  color: var(--muted);
  font-size: var(--t-xs);
  line-height: 1.6;
  border-left: 2px solid var(--line-strong);
}

.actions {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
}

.result-card {
  display: grid;
  gap: 12px;
  padding: 14px;
}
.result-card > p, .result-card > ul { margin: 0; font-size: 14px; line-height: 1.65; }
.result-card > ul { padding-left: 20px; overflow-wrap: anywhere; }
.result-card .lodging-notice { background: var(--surface-3); padding: 12px; border-radius: 10px; }
.result-card [data-testid="approval-standard"], .result-card [data-testid="approval-excess"] {
  color: var(--ink); font-size: 16px; font-weight: 650;
}

.result-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.result-grid {
  color: var(--ink-soft);
  font-size: 14px;
  gap: 8px;
}

.recommendation {
  margin: 0;
  padding: 14px;
  color: var(--text);
  background: rgba(255, 255, 255, .05);
  border-radius: 12px;
  font-size: 12px;
  line-height: 1.7;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

@media (max-width: 760px) {
  .actions > .ui-button { width: 100%; min-height: 44px; }
  .panel-grid,
  .form-grid,
  .result-grid {
    grid-template-columns: 1fr;
  }
}
</style>
