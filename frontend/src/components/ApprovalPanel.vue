<script>
// R247 判据①：员工在面板间来回切时 Vue 会反复 unmount/mount，而每一发预审在背后都是
// 一次真知识库检索（app/approval/assistant.py 的 resolve_standard_from_knowledge_base），
// 知识库不在线时那一发直接回 503。所以这里放一枚模块级的一次性缓存：同一组自查参数在
// 同一枚 app（= 一次页面会话）里只真发一次，后来的挂载直接复用那一次的读数。
// 键挂 app 而不是纯全局：刷新页面是一枚新 app，本来就该重取新鲜数 —— 把上一次会话的
// 读数端给员工才是假话。参数改了是另一组问题，照实重取；失败的读数不进缓存，没有可复用的数。
const precheckMemo = new WeakMap()
</script>

<script setup>
import { computed, getCurrentInstance, onMounted, ref, watch } from 'vue'
import { api } from '../lib/api'
import { DEPARTMENT_KEY, ROLE_KEY, errorDetail, isPermissionDenied } from '../lib/http'
import { errorCodeOf, isRetryable, normalizeError } from '../lib/errcodes'
import { demoForm } from '../devFixtures/approval-demo'
import { UiButton, UiEmptyState, UiErrorState, UiSelect } from './ui'
import HitlPendingPanel from './hitl/HitlPendingPanel.vue'
import ExpenseWorkflowPanel from './expense/ExpenseWorkflowPanel.vue'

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

function storedAccountValue(key) {
  try {
    return localStorage.getItem(key) || ''
  } catch (_) {
    return ''
  }
}

const isAdministrator = storedAccountValue(ROLE_KEY) === 'admin'
const ownDepartment = ref(storedAccountValue(DEPARTMENT_KEY))
const departmentName = ref(ownDepartment.value)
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
    ownDepartment.value = profile.department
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
  if (showSelfcheck.value) void submitCheck()
}

const expenseMaterials = {
  receipt: '原始凭证',
  business_purpose: '业务用途说明',
  approval: '批准材料',
}
const form = ref({ ...demoForm, expense_date: '', materials: [] })
const result = ref(null)
const previousChecks = ref([])
const historyError = ref('')
const historyBusy = ref(false)
const showingHistory = ref(false)

async function readPrechecks(event) {
  if (!event.target.open || historyBusy.value) return
  historyBusy.value = true
  historyError.value = ''
  try {
    const { data } = await api.get('/approval/prechecks')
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
// 面板 onMounted 自己发那一发预审（R247 之后是「一次页面会话里最多真发一次」，见上面那枚缓存）。
// failed 把「跑失败了」与「还没跑」分开（R1c 同一判据）：失败不许画成空态那张脸。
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
// R247 判据①：这一屏的读数取于何时、是不是复用来的 —— 两格都要上屏，不许含糊。
const readingAt = ref('')
const reusedReading = ref(false)

// 下面四枚都是【读响应】的派生值：界面无从知道标准是多少，所以只能说服务端回了什么。
// 服务端没回口径时不替它编出处 —— 那一格宁可说一句没回话，也不画一张像结论的脸。
const standardFromServer = computed(
  () => result.value !== null && result.value.standard_source === STANDARD_SOURCE_AUTO,
)
const standardGiven = computed(() => standardFromServer.value && result.value.standard != null)
const standardEvidence = computed(() => (standardFromServer.value && result.value.standard_evidence) || [])
const standardLabel = computed(() => {
  if (!standardFromServer.value) return '服务端没回取用口径'
  return standardGiven.value ? result.value.standard : '服务端未给出'
})
const dateStatusText = computed(() => ({
  matched: '已按费用发生日期核对制度适用范围。',
  no_applicable_policy: '未找到适用于该日期的费用标准。',
  overlapping: '多份费用制度同时覆盖该日期，请核对适用版本。',
})[result.value?.policy_date_status] || '未填写费用发生日期，尚未核对制度适用范围。')

// 失败那一张脸的说法：部门被拒 / 无权限 / 降级 / 真失败各说各的，全部是人话，不带码名。
const failureTitle = computed(() => {
  if (departmentRefused.value) return '部门那一格填的不是你的部门'
  if (denied.value) return '没有权限做审批预审'
  if (degraded.value) return '知识库取不到报销标准'
  return '预审没有跑完'
})
const failureCopy = computed(() => {
  if (degraded.value) {
    return '这一屏没有拿到比的那个数，所以说不出超没超标。它不是「没有超标」，也不是「还在跑」，是此刻取不到；取到那个数之后再点「重新预审」，那一发才是新读数。'
  }
  return error.value
})

// 读数只报钟点：这一屏装不出秒级精度，报个大概时间比装作精确诚实。
const pad2 = value => String(value).padStart(2, '0')
const clockOf = stamp => {
  const date = new Date(stamp)
  return pad2(date.getHours()) + ':' + pad2(date.getMinutes())
}
const readingLine = computed(() => {
  if (!readingAt.value) return ''
  if (reusedReading.value) {
    return '这是上次自查留下的读数，取于 ' + readingAt.value + ' —— 切回这一屏没有重新问知识库。要新鲜的数就点「重新自查」。'
  }
  return '这是刚查出来的读数，取于 ' + readingAt.value + '。'
})

// 缓存归这一枚 app：一次页面会话一份，挂在这枚实例所属的 app 对象上。
const ownerApp = getCurrentInstance()?.appContext.app
function memoBucket() {
  if (!ownerApp) return null
  let bucket = precheckMemo.get(ownerApp)
  if (!bucket) {
    bucket = new Map()
    precheckMemo.set(ownerApp, bucket)
  }
  return bucket
}

function applyReusedReading(hit) {
  result.value = hit.result
  error.value = ''
  failed.value = false
  denied.value = false
  failureRetryable.value = true
  departmentRefused.value = false
  degraded.value = false
  loading.value = false
  readingAt.value = clockOf(hit.fetchedAt)
  reusedReading.value = true
}

async function submitCheck(force = false) {
  if (loading.value) return
  const departmentKey = isAdministrator ? selectedDepartment.value : ''
  const payload = { ...form.value, department: '',
    ...(departmentKey ? { department_key: departmentKey } : {}),
    expense_date: form.value.expense_date || null,
    materials: [...form.value.materials].sort(), standard_source: STANDARD_SOURCE_AUTO }
  showingHistory.value = false
  const signature = JSON.stringify([ownDepartment.value, departmentName.value, payload])
  if (force !== true) {
    const hit = memoBucket()?.get(signature)
    if (hit) {
      // 复用上次读数，不再打知识库：上屏的是「上次结果 + 取其时间」，不是新鲜结论。
      applyReusedReading(hit)
      return
    }
  }
  loading.value = true
  error.value = ''
  failed.value = false
  denied.value = false
  failureRetryable.value = true
  departmentRefused.value = false
  degraded.value = false
  readingAt.value = ''
  reusedReading.value = false
  try {
    const response = await api.post('/approval/precheck', force === true ? { ...payload, retain_result: true } : payload)
    result.value = response.data
    if (response.data?.receipt_id) {
      previousChecks.value = [{
        receipt_id: response.data.receipt_id, expense_type: response.data.expense_type,
        amount: response.data.amount, currency: response.data.currency, created_at: response.data.created_at,
      }, ...previousChecks.value]
    }
    const fetchedAt = Date.now()
    if (force !== true) memoBucket()?.set(signature, { result: response.data, fetchedAt })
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
    error.value = errorDetail(err, '审批预审失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => { if (showSelfcheck.value) void enterSelfcheck() })
watch(showSelfcheck, enabled => { if (enabled) void enterSelfcheck() })
</script>

<template>
  <div class="panel-shell" data-testid="approval-panel" :data-demo="showSelfcheck ? 'fixtures' : undefined">
    <header class="panel-head">
      <div>
        <h3>{{ showPending ? '待办事项' : '费用制度自查' }}</h3>
      </div>
    </header>

    <!-- 这句话已经过时：R13 那半条端点早就落了地，R168 把「等你拍板」那一问从对话流里抽出来，
         接的就是 GET /hitl/pending + POST /approve 两条真端点 —— 也就是下面这一整块。 -->
    <a v-if="showPending" href="/tools/expense-selfcheck#expense-workflow-title"
      data-testid="expense-workflow-entry">费用审批</a>
    <HitlPendingPanel v-if="showPending" />

    <template v-if="showSelfcheck">

    <!-- 这一行以下才是一台拿演示初始值预演的计算器：上方那一块待办不是它的一部分。 -->
    <aside class="demo-flag-row" data-testid="approval-demo-flag">
      <span class="demo-flag">演示数据</span>
      <span class="demo-note">请把示例金额和费用类型改为实际值。</span>
    </aside>

    <!-- F4（checklist L111）当年裁定：这一屏只做「自查」，工单模型 C-1 没建，所以这里既没有
         待办列表，也不许出现批准与驳回按钮——放了就是假审批。人工确认只有一个入口，在对话页的 HITL 卡片上。
         R168 更正它的前提：C-1 说的「工单模型」根本没打算建，因为这件事后端已经用另一条路交付了 ——
         挂起账本（GET /hitl/pending）与唯一的 resolver（POST /approve）。于是上方那一块确实带着
         批准与驳回按钮：它们按的是对话页那张卡片同一个端点、同一个判定，不是这里另造的第二套结论。
         下面「自查参数 / 自查结论」那一块仍然不办理审批，F4 那半条裁定照旧有效。 -->
    <aside class="scope-note" data-testid="approval-scope-note">
      <strong>自查范围</strong>
      <p>按知识库标准检查费用是否超标。结果仅供参考，单据状态不变。请在「待办事项」处理需要确认的操作。正式申请可在本页的“费用审批”提交。</p>
    </aside>

    <div class="panel-grid">
      <section class="panel-card">
        <div class="section-head"><h4>自查参数</h4></div>
        <div class="form-grid">
          <label><span>金额</span><input v-model.number="form.amount" type="number" /></label>
          <UiSelect
            v-if="isAdministrator && departments"
            v-model="selectedDepartment"
            label="部门"
            :options="departmentOptions"
            :disabled="loading"
            data-testid="selfcheck-department-select"
          />
          <div v-else>
            <span>部门</span>
            <p data-testid="selfcheck-department">{{ departmentName || '未分配部门' }}</p>
            <p v-if="isAdministrator && directoryUnavailable">部门目录暂时不可用，可继续按本人部门自查。</p>
          </div>
          <label><span>费用类型</span><input v-model="form.expense_type" /></label>
          <label><span>费用发生日期</span><input v-model="form.expense_date" type="date" /></label>
        </div>
        <fieldset class="material-checklist">
          <legend>已备齐的通用材料</legend>
          <p>具体材料要求请查看适用制度。</p>
          <label v-for="(label, key) in expenseMaterials" :key="key">
            <input v-model="form.materials" type="checkbox" :value="key" />
            <span>{{ label }}</span>
          </label>
        </fieldset>
        <p class="source-hint" data-testid="approval-standard-source-hint">
          报销标准与依据由系统从知识库查询，无法在此手动修改。
        </p>
        <div class="actions">
          <UiButton class="primary-btn" variant="primary" :loading="loading" :label="loading ? '正在自查' : '重新自查'" data-testid="run-approval" @click="submitCheck(true)" />
        </div>
      </section>

      <section class="panel-card">
        <div class="section-head"><h4>自查结论</h4></div>
        <!-- R277 判据②之二已结清（总控落笔，同批改口 panel-states.test.js 钉的表达式）：这颗
             「重新预审」的有无改吃字典那枚 retryable，不再跟 !denied 走。面板底部那颗「重新自查」
             是员工自己发起的动作，与字典无关，一直可用。 -->
        <UiErrorState
          v-if="failed"
          :title="failureTitle"
          :description="failureCopy"
          :retryable="failureRetryable"
          retry-text="重新预审"
          :busy="loading"
          dense
          @retry="submitCheck"
        />
        <UiEmptyState v-else-if="!result" title="等待分析" dense />
        <div v-else class="result-card">
          <div class="result-top">
            <strong>{{ result.status }}</strong>
            <span class="badge">{{ showingHistory ? '历史自查' : '自查结果' }}</span>
          </div>
          <p v-if="readingLine" class="reading-age" data-testid="approval-reading-age">{{ readingLine }}</p>
          <div class="result-grid">
            <span v-if="result.department_name || result.department">部门 {{ result.department_name || result.department }}</span>
            <span>金额：{{ result.amount }}</span>
            <span data-testid="approval-standard">标准：{{ standardLabel }}</span>
            <span data-testid="approval-excess">超出：{{ result.excess_amount == null ? '算不出' : result.excess_amount }}</span>
            <span data-testid="approval-ratio">超比：{{ result.excess_ratio == null ? '算不出' : (Number(result.excess_ratio) * 100).toFixed(1) + '%' }}</span>
          </div>
          <p class="source-line" data-testid="approval-standard-source" :data-standard-source="result.standard_source || ''">
            {{ standardGiven ? '标准来自知识库。' : '未从知识库取得可用标准，不能判断是否超标。' }}
          </p>
          <div v-if="standardEvidence.length" class="chips" data-testid="approval-standard-evidence">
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
              <a :href="'/docs?document=' + encodeURIComponent(source.filename) + '&version=' + source.version">
                {{ source.filename }} · 版本 {{ source.version }}
              </a>
            </li>
          </ul>
          <p v-if="result.policy_deadline" class="policy-deadline" data-testid="precheck-deadline">{{ result.policy_deadline.replace(/^>\s*/gm, '') }}</p>
          <p v-if="result.history_status === 'saved'" role="status">已保存到历史自查。</p>
          <p v-if="result.history_status === 'unavailable'" role="status">本次结果未能保存到历史。</p>
          <p class="recommendation">{{ result.recommendation }}</p>
        </div>
        <details class="precheck-history" data-testid="precheck-history" @toggle="readPrechecks">
          <summary>历史自查</summary>
          <p v-if="historyBusy" role="status">正在读取自查记录…</p>
          <p v-else-if="historyError" role="status">{{ historyError }}</p>
          <p v-else-if="!previousChecks.length">没有已保存的自查记录。</p>
          <ul v-if="previousChecks.length">
            <li v-for="row in previousChecks" :key="row.receipt_id">
              <UiButton
                variant="ghost" :disabled="historyBusy"
                :label="row.expense_type + ' · ' + row.amount + ' ' + row.currency + ' · ' + (row.created_at || '').slice(0, 10)"
                @click="showPrecheck(row.receipt_id)"
              />
            </li>
          </ul>
        </details>
      </section>
    </div>
    </template>
    <ExpenseWorkflowPanel v-if="!showPending" />
  </div>
</template>

<style scoped>

.policy-deadline {
  white-space: pre-line;
}

.precheck-history {
  margin-block: var(--s-3);
}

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
  padding: var(--s-2);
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
  gap: 14px;
  padding: 14px;
}

.result-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.result-grid {
  color: var(--ink-soft);
  font-size: 12px;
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
  .panel-grid,
  .form-grid,
  .result-grid {
    grid-template-columns: 1fr;
  }
}
</style>
