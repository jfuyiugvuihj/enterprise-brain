<!--
  R316 · 「账号与角色」屏壳：读服务端名册，并按那四枚早已在树的后端出口写它

  读的是 app/api/v1/auth.py:90 那一枚 GET /users（:106 回 {"users": users}）。
  R316 当年把同文件里的四枚写出口按派工原样留着不接，并在结案时把这笔边界登记在自己的注释里；
  R360 接的就是那一笔：:98 POST /users、:113 DELETE /users/{user_id}、:123 PUT /users/password、
  :139 PUT /users/department。后端零改动——四枚的语义、状态码、请求体一个字符没动，前端也不替
  它们补能力：后端只有「删除」没有「停用」，屏上就只说删除；改密码那一枚要先验现用密码，
  屏上就照它说这一格要知道当前密码，不造一枚假的「一键重置」。四枚各自真会回哪些码，见
  src/lib/__tests__/r360-user-writes.test.js 那张取证表（本单对契约的唯一交代）。

  三条屏壳级纪律：
  ① 不乐观（判据乙）：每一次写之后都重新发那一枚 GET，屏上那几行永远只可能来自后端回包；
     本文件不提供、也不允许任何「本地把那一行改掉」的写法（手法同 lib/notifications.js 的全部已读）。
     回执随后端两次回包对表：名册重新读回来如果不支持「成了」这句话，两句同时摆在屏上。
  ② 失败脸逐枚分开、各有出处（判据丙）：没权限 / 登录失效 / 冲突 / 找不到 / 没收下这一发 / 存储
     没就绪 六张脸，加一张「200 但读不出结论」，判据只在 lib/errcodes.js 那本字典与 HTTP status
     两枚出处上，本文件不判码。存储那一张不挂重试按钮（三条理由逐字抄在 lib/users.js 写层开头，
     出自 lib/errcodes.js:99-107）；写失败一律不挂重试。
  ③ 动作条只在名册真的读回来（ready / empty）那两张脸上出现：没权限 / 登录失效 / 存储没就绪 /
     回包读不出行那几张脸上一个写控件都不画——那些场合后端连名册都没答应过，摆一枚写了删的按钮
     就是假控件。这一屏也不猜权限：GET 与那三枚 manage 出口过的是同一道闸（auth.py:93 / :101 /
     :116 / :155），所以「名册读回来了」是后端的回话说你有这道闸，不是前端自己判了一遍角色。

  零统计量、列只认后端那五枚键、无新色值（屏壳不带样式块，排版只用 theme.css 既有类）、
  零枚裸 <button>、动作全部走 ui 原语且在 script setup 块内 import —— R316 钉过的那一族一字未退，
  反向钉在 src/components/__tests__/r360-admin-panel-writes.test.js。
-->
<script>
export default { name: 'AdminPanel' }
</script>

<script setup>
import { inject } from 'vue'
import { routerKey } from 'vue-router'
import { Users, Network, BriefcaseBusiness, ShieldCheck, Settings2 } from 'lucide-vue-next'
import { jobOptionLabel } from '../lib/users'
import RetrievalConfigPanel from './RetrievalConfigPanel.vue'
import DepartmentDirectory from './DepartmentDirectory.vue'
import DepartmentMembershipDialog from './DepartmentMembershipDialog.vue'
import JobRoleAssignment from './JobRoleAssignment.vue'
import JobRoleDirectory from './JobRoleDirectory.vue'
import { http } from '../lib/http'
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import {
  USER_COLUMNS,
  USER_CREATE_DEFAULTS,
  USER_CREATABLE_ROLES,
  USER_FORM_FIELDS,
  USER_RULE_HINTS,
  USERS_FACE_EMPTY,
  USERS_FACE_LOADING,
  USERS_FACE_READY,
  USERS_FACE_WRITE_OK,
  USERS_LOADING_TEXT,
  USERS_UNADDRESSABLE_MESSAGE,
  USERS_UNADDRESSABLE_TITLE,
  USER_WRITE_CREATE,
  USER_WRITE_DELETE,
  USER_WRITE_DEPARTMENT,
  USER_WRITE_PASSWORD,
  USER_WRITE_ROLE,
  USER_WRITE_RESET_PASSWORD,
  USER_WRITE_STATUS,
  createBody,
  departmentBody,
  departmentText,
  loadUsers,
  passwordBody,
  resetPasswordBody,
  roleBody,
  submitCreateUser,
  submitDeleteUser,
  submitDepartmentChange,
  submitPasswordChange,
  submitPasswordReset,
  submitUserStatus,
  submitRoleChange,
  userDeletePath,
  userFormRuleViolations,
  userRoleLabel,
  userWriteReadback,
  usersBlankView,
  usersFailureFace,
} from '../lib/users'
import { UiButton, UiDialog, UiEmptyState, UiErrorState, UiField, UiLoadingState, UiSelect, UiTable } from './ui'
import './AccountWorkspace.css'

/**
 * token 闸门：沿用 R314 / R341 那枚手法，不发明第二套。
 * 每一次取数领一枚号；重新加载与离开这一屏都把旧号作废。迟到的那一发既不上屏，
 * 也不会把上一份名册挂在新读数的位置上——那正是「切屏离开再回来还看着上一份」的成因。
 */
let usersToken = 0

const view = ref(usersBlankView())

const loading = computed(() => view.value.face === USERS_FACE_LOADING)
const failure = computed(() => (usersFailureFace(view.value) ? view.value : null))
const isEmpty = computed(() => view.value.face === USERS_FACE_EMPTY)
// 只有 ready 那张脸才把行交给表格：失败与空态一律是空数组，屏上因此不可能同时出现
// 「一句没读到」与「半截名册」。
const rows = computed(() => (view.value.face === USERS_FACE_READY ? view.value.rows : []))
// 动作条的两张许可脸：ready 与 empty 都是「后端真的答了这枚 GET」；剩下几张没答应过。
const canAct = computed(() => view.value.face === USERS_FACE_READY || view.value.face === USERS_FACE_EMPTY)

async function loadRoster() {
  const mine = ++usersToken
  view.value = usersBlankView(USERS_FACE_LOADING)
  const next = await loadUsers()
  if (mine !== usersToken) return
  view.value = next
  if (jobRoleStatus.value === 'ready') await loadJobRoles()
}

function invalidateRoster() {
  usersToken += 1
}

const departmentStatus = ref('legacy')
const departments = ref([])
let directoryToken = 0

async function loadDepartments() {
  const token = ++directoryToken
  departmentStatus.value = 'loading'
  try {
    const { data } = await http.get('/admin/departments')
    if (token !== directoryToken) return
    if (!Array.isArray(data?.departments)) {
      departmentStatus.value = 'unavailable'
      return
    }
    departments.value = data.departments
    departmentStatus.value = 'ready'
  } catch (error) {
    if (token !== directoryToken) return
    departmentStatus.value = error.response?.status === 404 ? 'legacy' : 'unavailable'
  }
}

const jobRoleStatus = ref('legacy')
const jobRoles = ref([])
const assignments = ref([])
const createJobRoleId = ref('')
const jobRoleTarget = ref(null)
const jobRoleReceipt = ref('')
let jobRoleToken = 0

async function loadJobRoles() {
  const token = ++jobRoleToken
  jobRoleStatus.value = 'loading'
  try {
    const { data } = await http.get('/admin/job-roles')
    if (token !== jobRoleToken) return
    if (!Array.isArray(data?.job_roles) || !Array.isArray(data?.assignments)) {
      jobRoleStatus.value = 'unavailable'
      return
    }
    jobRoles.value = data.job_roles
    assignments.value = data.assignments
    jobRoleStatus.value = 'ready'
  } catch (error) {
    if (token !== jobRoleToken) return
    jobRoleStatus.value = error.response?.status === 404 ? 'legacy' : 'unavailable'
  }
}

onMounted(() => {
  loadRoster()
  loadDepartments()
  loadJobRoles()
})
onUnmounted(() => {
  invalidateRoster()
  directoryToken += 1
  jobRoleToken += 1
})

// ── 写：对话框与表单状态 ────────────────────────────────────────────────────
const dlgCreate = ref(false)
const dlgPassword = ref(false)
const dlgResetPassword = ref(false)
const dlgStatus = ref(false)
const dlgDepartment = ref(false)
const dlgRole = ref(false)
const dlgDelete = ref(false)
const targetName = ref('')
const rosterSearch = ref('')
const targetHeading = ref(null)
const membershipUsername = ref('')
const membershipReceipt = ref('')
const busyKind = ref('')
const fieldErrors = ref({})
const receipt = ref(null)

const form = reactive({
  [USER_FORM_FIELDS.username]: '',
  [USER_FORM_FIELDS.password]: '',
  [USER_FORM_FIELDS.role]: '',
  [USER_FORM_FIELDS.department]: '',
  [USER_FORM_FIELDS.oldPassword]: '',
  [USER_FORM_FIELDS.newPassword]: '',
  [USER_FORM_FIELDS.resetPassword]: '',
  [USER_FORM_FIELDS.resetPasswordConfirm]: '',
})

/** 能创建的角色只有后端那三枚（lib 的账对 app/common/auth.py:606 的 CREATABLE_ROLES 闸）；标签仍走 userRoleLabel 这一处。 */
const roleOptions = USER_CREATABLE_ROLES.map(role => ({ value: role, label: userRoleLabel(role) }))
/** 操作对象只从名册那几行里长出来：一行回包一个选项，前端不补名单、也不替后端猜谁存在。 */
const departmentLabels = computed(() => new Map(departments.value.map(({ key, name }) => [key, name])))
const departmentLabel = key => departmentLabels.value.get(key?.trim()) ?? key
const jobRolesById = computed(() => new Map(jobRoles.value.map(job => [job.id, job])))
const assignmentsByUser = computed(() => new Map(assignments.value.map(row => [row.username, row])))
const createJobRole = computed(() => jobRolesById.value.get(createJobRoleId.value))
const jobRoleOptions = computed(() => [
  { value: '', label: '暂不分配岗位' },
  ...jobRoles.value.map(job => ({ value: job.id, label: `${jobOptionLabel(job.name)} · ${userRoleLabel(job.role)}` })),
])
const rosterColumns = computed(() => jobRoleStatus.value === 'ready'
  ? [...USER_COLUMNS, { key: 'jobRole', label: '岗位' }]
  : USER_COLUMNS)
const displayRows = computed(() => rows.value.map(row => ({
  ...row,
  department: departmentLabel(row.department),
  jobRole: assignmentsByUser.value.has(row.username)
    ? jobOptionLabel(jobRolesById.value.get(assignmentsByUser.value.get(row.username).job_role_id)?.name) || '未分配'
    : '未读取',
})))
import UiSearchSuggestions from './ui/UiSearchSuggestions.vue'
import { sortSuggestions } from '../composables/useSearchSuggestions'
const searchTerm = computed(() => rosterSearch.value.trim().toLocaleLowerCase('zh-CN'))
const scopedRows = computed(() => {
  if (!departmentFilter.value) return displayRows.value
  return displayRows.value.filter((row, index) =>
    (!activeOnly.value || row.status === 'active') &&
    (rows.value[index].department === departmentFilter.value || secondaryMembers.value.has(row.username)))
})
const filteredRows = computed(() => {
  if (!searchTerm.value) return scopedRows.value
  return scopedRows.value.filter(row =>
    [row.username, departmentText(row.department), row.jobRole, userRoleLabel(row.role)]
      .some(value => String(value ?? '').toLocaleLowerCase('zh-CN').includes(searchTerm.value)))
})

const rosterChoices = computed(() => searchTerm.value ? sortSuggestions(filteredRows.value.map(row => ({
  label: row.username, category: userRoleLabel(row.role),
  detail: [departmentText(row.department), row.jobRole].filter(Boolean).join(' · '),
})), searchTerm.value) : [])
async function selectRosterAccount(username) {
  targetName.value = username
  await nextTick()
  targetHeading.value?.focus()
}

const unassignedLabel = '移除部门归属（未分配）'
const departmentOptions = computed(() => [
  { value: '', label: unassignedLabel },
  ...departments.value.map(({ key, name }) => ({
    value: key,
    label: name === unassignedLabel ? `${name}（已有部门）` : name,
  })),
])
const canSetDepartment = computed(() => ['ready', 'legacy'].includes(departmentStatus.value))
const targetOptions = computed(() => scopedRows.value.map(row => ({
  value: row.username,
  label: `${row.username} · ${userRoleLabel(row.role)} · ${departmentText(row.department)}`,
})))
const tabs = [
  ['accounts', '员工账号', Users], ['departments', '部门管理', Network],
  ['jobs', '岗位管理', BriefcaseBusiness], ['roles', '角色权限', ShieldCheck], ['ai', 'AI 设置', Settings2],
]
const roles = [
  ['staff', '查看、上传和下载有权使用的资料，提问、分析数据和导出报告。'],
  ['manager', '除员工常用功能外，还能处理异常提醒、核对资料关系。'],
  ['admin', '管理账号、部门和系统设置，查看审计记录，维护审批规则。'],
  ['auditor', '查看和下载获准的资料，核对操作记录。不能上传资料或修改账号。'],
]
const router = inject(routerKey, null)
const localQuery = ref({})
const query = computed(() => router?.currentRoute.value.query ?? localQuery.value)
const section = computed(() => tabs.find(([key]) => key === query.value.section)?.[0] || 'accounts')
const fromApprovals = computed(() => section.value === 'accounts' && typeof query.value.expenseDepartment === 'string'
  ? query.value.expenseDepartment : '')
const allDepartments = ref(false)
const activeOnly = ref(true)
const departmentFilter = computed(() => allDepartments.value ? '' : fromApprovals.value)
const secondaryMembers = ref(new Set())
const membershipState = ref('')
watch(fromApprovals, () => {
  allDepartments.value = false
  activeOnly.value = true
  rosterSearch.value = ''
  targetName.value = ''
})
watch([departmentFilter, rows], async ([key, accounts], _, onCleanup) => {
  secondaryMembers.value = new Set()
  membershipState.value = ''
  if (!key || !accounts.length) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  membershipState.value = 'loading'
  try {
    const { data } = await http.get('/admin/department-memberships', { signal: controller.signal })
    if (controller.signal.aborted) return
    secondaryMembers.value = new Set(data.assignments.filter(item => item.department_ids?.includes(key)).map(item => item.username))
    membershipState.value = 'ready'
  } catch {
    if (!controller.signal.aborted) membershipState.value = 'unavailable'
  }
})
const jobFilter = ref('')
const fromJob = computed(() => section.value === 'accounts' && typeof query.value.fromJob === 'string'
  && query.value.fromJob)
const fromRole = computed(() => section.value === 'accounts' && roles.some(([key]) => key === query.value.fromRole))
const member = computed(() => (fromJob.value || fromRole.value) && typeof query.value.member === 'string' && query.value.member)
function go(next, params = {}) {
  const location = { section: next, ...params }
  if (router) router.push({ name: 'admin', query: location })
  else localQuery.value = location
}
watch([member, canAct], ([name, ready], old) => {
  if (name && ready) targetName.value = name
  else if (!name && old?.[0]) targetName.value = ''
}, { immediate: true })
const departmentMembers = computed(() => assignments.value.map(row => ({
  ...row, department: departmentText(departmentLabel(row.department)),
})))
const chosenRow = computed(() => {
  if (departmentFilter.value && !scopedRows.value.some(row => row.username === targetName.value)) return null
  return rows.value.find(row => row.username === targetName.value) || null
})
const hasTarget = computed(() => Boolean(chosenRow.value))
const currentAssignment = computed(() => jobRoleStatus.value === 'ready'
  ? assignmentsByUser.value.get(targetName.value)
  : null)

function openMembership() {
  jobRoleReceipt.value = ''
  receipt.value = null
  membershipReceipt.value = ''
  membershipUsername.value = targetName.value
}
function openJobRole() {
  membershipReceipt.value = ''
  receipt.value = null
  if (!currentAssignment.value) return
  jobRoleReceipt.value = ''
  jobRoleTarget.value = { ...currentAssignment.value }
}

watch([targetName, section], () => {
  membershipReceipt.value = ''
  jobRoleReceipt.value = ''
  receipt.value = null
})
async function readBackJobRole(result) {
  jobRoleTarget.value = null
  await loadRoster()
  if (section.value !== 'accounts' || targetName.value !== result.username) return
  const persisted = jobRoleStatus.value === 'ready'
    ? assignmentsByUser.value.get(result.username)
    : null
  if (persisted?.username !== result.username || persisted.job_role_id !== result.job_role_id
      || persisted.role !== result.role || persisted.auth_version !== result.auth_version) {
    jobRoleReceipt.value = '岗位分配已返回，请重新读取名册核对。'
  } else {
    jobRoleReceipt.value = result.changed ? '岗位已分配。' : '该账号已属于所选岗位。'
  }
}

function selectCreateJobRole(id) {
  createJobRoleId.value = id
  form[USER_FORM_FIELDS.role] = createJobRole.value?.role ?? USER_CREATE_DEFAULTS.role
  fieldErrors.value = {}
}
const knownTargetStatus = computed(() => chosenRow.value?.status === 'active' || chosenRow.value?.status === 'disabled')
/** 删除按编号走（app/api/v1/auth.py:131 的路径参数就是编号）；这一行没编号就如实说删不了，不替它猜一个。 */
const deletePath = computed(() => (chosenRow.value ? userDeletePath(chosenRow.value) : ''))
const busy = computed(() => busyKind.value !== '')

function closeDialogs() {
  dlgCreate.value = false
  dlgPassword.value = false
  dlgResetPassword.value = false
  dlgStatus.value = false
  dlgDepartment.value = false
  dlgRole.value = false
  dlgDelete.value = false
  fieldErrors.value = {}
  form[USER_FORM_FIELDS.resetPassword] = ''
  form[USER_FORM_FIELDS.resetPasswordConfirm] = ''
}

/**
 * 打开一枚对话框：表单起点全部取后端默认值或后端已记的值（app/api/v1/auth.py:28-29 给 role / department
 * 定的默认就是 staff 与空串），一个字符都不自己加工；预检错误位与上一次的回执一起清空。
 */
function openDialog(kind) {
  membershipReceipt.value = ''
  closeDialogs()
  receipt.value = null
  jobRoleReceipt.value = ''
  busyKind.value = ''
  const row = chosenRow.value
  form[USER_FORM_FIELDS.role] = USER_CREATE_DEFAULTS.role
  form[USER_FORM_FIELDS.password] = ''
  form[USER_FORM_FIELDS.newPassword] = ''
  form[USER_FORM_FIELDS.oldPassword] = ''
  form[USER_FORM_FIELDS.resetPassword] = ''
  form[USER_FORM_FIELDS.resetPasswordConfirm] = ''
  if (kind === USER_WRITE_CREATE) {
    createJobRoleId.value = ''
    form[USER_FORM_FIELDS.username] = ''
    form[USER_FORM_FIELDS.department] = USER_CREATE_DEFAULTS.department
    dlgCreate.value = true
    return
  }
  form[USER_FORM_FIELDS.username] = row ? row.username : ''
  form[USER_FORM_FIELDS.department] = row && kind === USER_WRITE_DEPARTMENT ? row.department : ''
  form[USER_FORM_FIELDS.role] = row && kind === USER_WRITE_ROLE ? row.role : USER_CREATE_DEFAULTS.role
  if (kind === USER_WRITE_PASSWORD) dlgPassword.value = true
  else if (kind === USER_WRITE_RESET_PASSWORD) dlgResetPassword.value = true
  else if (kind === USER_WRITE_STATUS) dlgStatus.value = true
  else if (kind === USER_WRITE_DEPARTMENT) dlgDepartment.value = true
  else if (kind === USER_WRITE_ROLE) dlgRole.value = true
  else dlgDelete.value = true
}

watch(dlgResetPassword, (open) => {
  if (!open) {
    form[USER_FORM_FIELDS.resetPassword] = ''
    form[USER_FORM_FIELDS.resetPasswordConfirm] = ''
  }
})

/** 名册换了就清一次：账号不在了就把操作对象收回空，绝不让屏上留一个名册里没有的「选中的人」。 */
watch(rows, (next) => {
  if (loading.value) return
  if (targetName.value && !next.some(row => row.username === targetName.value)) targetName.value = ''
})

/**
 * 一次写：预检（只读后端那本账）→ 发那一枚出口 → 🔴 无论如何都重新读一次名册 → 拿两次回包对表。
 * 预检没过时一发都不发：那一句「至少要几位」说的就是后端那一条，发出去只是让后端再拒一次，
 * 而屏上会先闪一帧「正在提交」——那一帧正是乐观更新的雏形，不要。
 */
async function runWrite(kind, body, send) {
  const errors = userFormRuleViolations(kind, form)
  if (Object.keys(errors).length) {
    fieldErrors.value = errors
    receipt.value = null
    return
  }
  if (busyKind.value) return
  fieldErrors.value = {}
  busyKind.value = kind
  const out = await send()
  await loadRoster()
  busyKind.value = ''
  const back = userWriteReadback(out.kind, out.target, view.value, { ...body, accountStatus: out.accountStatus })
  receipt.value = { ...out, consistent: back.consistent, note: back.note }
  if (out.face === USERS_FACE_WRITE_OK) closeDialogs()
}

/** 四枚出口的四个提交点：每一枚只发自己那一枚，路径与请求体都在 lib 那层定死。 */
function submitCreate() {
  if (!canSetDepartment.value) return
  if (createJobRoleId.value && (jobRoleStatus.value !== 'ready' || !createJobRole.value)) {
    fieldErrors.value = { jobRoleId: '请重新读取岗位目录并选择岗位。' }
    return
  }
  if (createJobRole.value?.role === 'manager' && !form[USER_FORM_FIELDS.department].trim()) {
    fieldErrors.value = { [USER_FORM_FIELDS.department]: '请为部门负责人选择部门。' }
    return
  }
  const createForm = { ...form, jobRoleId: createJobRoleId.value }
  return runWrite(USER_WRITE_CREATE, createBody(createForm), () => submitCreateUser(createForm))
}

function submitPassword() {
  return runWrite(USER_WRITE_PASSWORD, passwordBody(form), () => submitPasswordChange(form))
}

function submitResetPassword() {
  const body = resetPasswordBody(form)
  return runWrite(USER_WRITE_RESET_PASSWORD, body, () => submitPasswordReset(form))
}

function submitStatus(status) {
  if (!knownTargetStatus.value || !['active', 'disabled'].includes(status)) return
  return runWrite(USER_WRITE_STATUS, { status }, () => submitUserStatus(targetName.value, status))
}

function submitDepartment() {
  if (!canSetDepartment.value) return
  return runWrite(USER_WRITE_DEPARTMENT, departmentBody(form), () => submitDepartmentChange(form, undefined, departmentLabel))
}

function submitRole() {
  return runWrite(USER_WRITE_ROLE, roleBody(form), () => submitRoleChange(form))
}

/** 删除这一枚只有确认后才会被调用：确认步就是那枚对话框本身（判据丁）。 */
function confirmDelete() {
  return runWrite(USER_WRITE_DELETE, {}, () => submitDeleteUser(chosenRow.value))
}

</script>

<template>
  <div class="panel-shell admin-workspace accounts-workspace" data-testid="admin-panel" :data-face="view.face">
    <nav class="organization-tabs" aria-label="账号与组织">
      <UiButton custom-layout v-for="[key, label, icon] in tabs" :key="key" type="button" :data-testid="'org-' + key"
        :aria-current="section === key ? 'page' : undefined" @click="go(key)">
        <component :is="icon" :size="19" aria-hidden="true" />{{ label }}
      </UiButton>
    </nav>
    <template v-if="section === 'accounts'">
    <div v-if="fromApprovals" class="accounts-workspace__header-actions">
      <UiButton label="返回费用审批设置" variant="ghost"
        @click="router.push({ name: 'expense-approval-settings', query: { department: fromApprovals } })" />
      <template v-if="canAct">
        <strong v-if="departmentFilter">{{ departmentLabels.get(departmentFilter) || '所选部门' }}</strong>
        <UiButton v-if="departmentFilter" :label="activeOnly ? '显示全部状态' : '仅看启用账号'" size="sm"
          @click="activeOnly = !activeOnly; targetName = ''" />
        <UiButton :label="allDepartments ? '返回所选部门' : '查看全部部门'" size="sm"
          @click="allDepartments = !allDepartments; targetName = ''" />
      </template>
    </div>
    <UiButton v-if="fromRole" class="organization-back" label="返回角色权限" variant="ghost" @click="go('roles', { role: query.fromRole })" />
    <UiButton v-if="fromJob" class="organization-back" label="返回岗位详情" variant="ghost" @click="go('jobs', { job: fromJob })" />
    <header v-if="!member || !canAct" class="admin-page-intro">
      <div>
        <h2>管理企业账号</h2>
        <p>开通账号，分配部门与角色，或处理停用和密码重置。</p>
      </div>
      <div class="accounts-workspace__header-actions">
        <UiButton
          size="sm"
          variant="secondary"
          :loading="loading"
          label="刷新名册"
          data-testid="reload-users"
          @click="loadRoster"
        />
        <UiButton
          v-if="canAct"
          variant="primary"
          size="sm"
          label="开通账号"
          data-testid="open-create"
          @click="openDialog(USER_WRITE_CREATE)"
        />
      </div>
    </header>

    <div class="accounts-workspace__body" :class="{ 'accounts-workspace__body--with-actions': canAct && !member }">
      <section v-if="!member || !canAct" class="panel-card accounts-workspace__roster" data-testid="admin-users-card" :data-face="view.face">
        <div class="accounts-workspace__roster-head">
          <div>
            <h2>账号名册</h2>
            <p v-if="departmentFilter && canAct" role="status">
              {{ activeOnly ? '启用账号' : '全部状态' }} · {{ filteredRows.length }} 人。
              {{ membershipState === 'loading' ? '正在核对兼任部门…' :
                membershipState === 'unavailable' ? '暂时只能查看主部门成员，请刷新名册核对兼任成员。' :
                '包含兼任人员，是否可一审请回审批设置确认。' }}
            </p>
            <p v-else-if="searchTerm" role="status">匹配 {{ filteredRows.length }} 个账号</p>
            <p v-else-if="canAct && !isEmpty">点击账号名查看可用操作。</p>
          </div>
          <UiSearchSuggestions v-if="canAct && !isEmpty" v-model="rosterSearch" label="搜索账号"
            placeholder="输入账号、部门、岗位或角色" data-testid="admin-search-users" :items="rosterChoices"
            @select="selectRosterAccount($event.label)"
            @submit="rosterChoices.length === 1 && selectRosterAccount(rosterChoices[0].label)" />
        </div>
        <UiLoadingState v-if="loading" :label="USERS_LOADING_TEXT" dense />
        <div v-else-if="failure" data-testid="admin-users-failure">
          <UiErrorState
            :title="failure.title"
            :description="failure.description"
            :code-label="failure.codeLabel"
            :retryable="failure.retryable"
            retry-text="重新加载"
            dense
            @retry="loadRoster"
          />
        </div>
        <div v-else-if="isEmpty" data-testid="admin-users-empty">
          <UiEmptyState :title="view.title" :description="view.description" dense />
        </div>
        <UiLoadingState v-else-if="membershipState === 'loading' && !filteredRows.length" label="正在核对部门成员…" dense />
        <UiEmptyState v-else-if="!filteredRows.length" title="没有匹配的账号"
          :description="departmentFilter ? '请核对部门和账号状态，或查看全部部门。' : '换一个关键词，或清空搜索查看全部账号。'" dense />
        <div v-else data-testid="admin-users-rows">
          <UiTable :columns="rosterColumns" :rows="filteredRows" row-key="id" aria-label="账号名册" dense>
            <template #cell-status="{ value, column }">
              <span class="accounts-workspace__status" :data-state="value">{{ column.formatter(value) }}</span>
            </template>
            <template #cell-username="{ row, value, column }">
              <UiButton v-if="row.username" size="sm" variant="ghost" class="accounts-workspace__user"
                :label="value" :aria-label="`管理 ${row.username}`" :aria-pressed="targetName === row.username"
                @click="selectRosterAccount(row.username)" />
              <template v-else>{{ column.formatter(value) }}</template>
            </template>
          </UiTable>
        </div>
      </section>

      <section v-if="canAct" class="panel-card accounts-workspace__actions" data-testid="admin-user-actions">
        <h2 ref="targetHeading" tabindex="-1">{{ member || '账号操作' }}</h2>
        <p v-if="member && !chosenRow" role="alert">名册中没有找到该账号，请返回岗位重新核对。</p>
        <p v-if="member && chosenRow" class="organization-summary">
          {{ departmentText(departmentLabel(chosenRow.department)) }} · {{ userRoleLabel(chosenRow.role) }} ·
          {{ displayRows.find(row => row.username === member)?.jobRole }}
        </p>
        <UiSelect
          v-if="!isEmpty && !member && targetOptions.length"
          v-model="targetName" searchable
          label="操作对象"
          :options="targetOptions"
          placeholder="请选择账号"
          data-testid="pick-target"
        />
        <div v-if="hasTarget" class="accounts-workspace__target" data-testid="target-actions">
          <p class="demo-note accounts-workspace__target-status" data-testid="target-status-note">当前账号状态：{{ chosenRow.status === 'active' ? '启用' : chosenRow.status === 'disabled' ? '已停用' : '未记录，无法停用或恢复' }}</p>
          <UiButton
            v-if="knownTargetStatus"
            size="sm"
            :loading="busyKind === USER_WRITE_STATUS"
            :label="chosenRow.status === 'active' ? '停用账号' : '恢复账号'"
            data-testid="open-status"
            @click="openDialog(USER_WRITE_STATUS)"
          />
          <UiButton
            size="sm"
            :loading="busyKind === USER_WRITE_PASSWORD"
            label="修改密码"
            data-testid="open-password"
            @click="openDialog(USER_WRITE_PASSWORD)"
          />
          <UiButton
            size="sm"
            :loading="busyKind === USER_WRITE_RESET_PASSWORD"
            label="重置密码"
            data-testid="open-reset-password"
            @click="openDialog(USER_WRITE_RESET_PASSWORD)"
          />
          <UiButton
            size="sm"
            :loading="busyKind === USER_WRITE_DEPARTMENT"
            label="调整部门"
            data-testid="open-department"
            @click="openDialog(USER_WRITE_DEPARTMENT)"
          />
          <UiButton v-if="currentAssignment && jobRoles.length" size="sm" label="分配岗位"
            data-testid="open-job-role" @click="openJobRole" />
          <UiButton v-if="departmentStatus === 'ready'" size="sm" label="兼任部门"
            data-testid="open-membership-dialog" @click="openMembership" />
          <UiButton
            size="sm"
            :loading="busyKind === USER_WRITE_ROLE"
            label="调整角色"
            data-testid="open-role"
            @click="openDialog(USER_WRITE_ROLE)"
          />
          <UiButton
            size="sm"
            variant="danger"
            :loading="busyKind === USER_WRITE_DELETE"
            label="删除账号"
            data-testid="open-delete"
            @click="openDialog(USER_WRITE_DELETE)"
          />
        </div>
        <p v-else class="accounts-workspace__hint">{{ isEmpty ? '开通账号后即可管理部门、角色和登录状态。' : '从名册或上方选择一个账号。' }}</p>
        <p v-if="membershipReceipt" role="status" data-testid="membership-receipt">{{ membershipReceipt }}</p>
        <p v-if="jobRoleReceipt" class="demo-note" role="status">{{ jobRoleReceipt }}</p>
        <p v-if="chosenRow?.must_change_password" class="demo-note">此账号下次登录后必须先更改临时密码。</p>

        <!-- 回执：成功那一支是名册旁边一句话，失败那一支是一张独立的脸（判据丙），都不挂重试。 -->
        <div v-if="receipt && receipt.face !== USERS_FACE_WRITE_OK" data-testid="write-failure">
          <UiErrorState
            :title="receipt.title"
            :description="receipt.description"
            :code-label="receipt.codeLabel"
            :retryable="false"
            dense
          />
        </div>
        <p v-if="receipt && receipt.note" class="demo-note" data-testid="write-readback">{{ receipt.note }}</p>
        <p v-if="receipt && receipt.face === USERS_FACE_WRITE_OK" class="demo-note" data-testid="write-receipt">
          {{ receipt.title }}：{{ receipt.description }}
        </p>
      </section>
    </div>

    </template>
    <section v-else-if="section === 'departments'" class="panel-card accounts-workspace__organization">
      <p v-if="departmentStatus === 'legacy'">当前服务不支持维护部门，请联系系统管理员。</p>
      <DepartmentDirectory :status="departmentStatus" :departments="departments" @reload="loadDepartments" />
    </section>
    <JobRoleDirectory v-else-if="section === 'jobs'" v-model:filter="jobFilter" :status="jobRoleStatus"
      :job-roles="jobRoles" :members="departmentMembers" :selected-id="query.job"
      @reload="loadJobRoles" @choose="id => go('jobs', id ? { job: id } : {})"
      @account="(id, username) => go('accounts', { fromJob: id, member: username })" />
    <section v-else-if="section === 'roles'" class="organization-roles">
      <p>角色决定能用哪些功能。部门决定资料范围，岗位用于分配角色。费用审批需要单独授权并指派到本人。</p>
      <article v-for="[role, description] in roles" :key="role" class="panel-card">
        <h2>{{ userRoleLabel(role) }} <small v-if="canAct">{{ rows.filter(row => row.role === role).length }} 人</small></h2>
        <p>{{ description }}</p>
        <details :open="query.role === role" v-if="canAct && rows.some(row => row.role === role)">
          <summary>查看成员</summary>
          <UiButton custom-layout v-for="row in displayRows.filter(r => r.role === role)" :key="row.username" type="button"
            @click="go('accounts', { fromRole: role, member: row.username })">{{ row.username }} · {{ departmentText(row.department) }}</UiButton>
        </details>
      </article>
      <UiButton v-if="!canAct && !loading" label="重新读取成员" @click="loadRoster" />
    </section>
    <RetrievalConfigPanel v-else />

    <!--
      四枚对话框：每一枚只对应一枚后端出口，提交点各发各的那一发。
      删除那一枚的确认步就是对话框本身（判据丁）：确认句里点名被操作的是谁，不用 window.confirm，
      也不自造遮罩——叠层、焦点循环、Esc 收起都由 UiDialog 那一枚原语负责。
    -->
    <DepartmentMembershipDialog :username="membershipUsername" :departments="departments"
      @close="membershipUsername = ''" @saved="membershipReceipt = '已保存部门归属。'; loadRoster()" />
    <JobRoleAssignment :target="jobRoleTarget" :job-roles="jobRoles"
      @close="jobRoleTarget = null" @reload="loadJobRoles" @saved="readBackJobRole" />

    <UiDialog
      v-model="dlgCreate"
      title="开通新账号"
      description="填写账号信息并设置初始密码。"
      :busy="busyKind === USER_WRITE_CREATE"
    >
      <div class="panel-shell">
        <UiField
          v-model="form[USER_FORM_FIELDS.username]"
          label="账号名"
          required
          :error="fieldErrors[USER_FORM_FIELDS.username]"
          hint="请输入账号名。"
          data-testid="create-username"
        />
        <UiField
          v-model="form[USER_FORM_FIELDS.password]"
          type="password"
          label="初始密码"
          required
          :error="fieldErrors[USER_FORM_FIELDS.password]"
          :hint="USER_RULE_HINTS.passwordTooShort"
          data-testid="create-password"
        />
        <UiSelect
          v-if="(jobRoleStatus === 'ready' && jobRoles.length) || createJobRoleId"
          :model-value="createJobRoleId"
          label="岗位"
          :options="jobRoleOptions" searchable
          :disabled="jobRoleStatus !== 'ready'"
          :error="fieldErrors.jobRoleId"
          data-testid="create-job-role"
          @update:model-value="selectCreateJobRole"
        />
        <p v-if="createJobRole" class="demo-note">该岗位使用{{ userRoleLabel(createJobRole.role) }}权限。</p>
        <UiSelect
          v-else
          v-model="form[USER_FORM_FIELDS.role]"
          label="角色"
          :options="roleOptions"
          :error="fieldErrors[USER_FORM_FIELDS.role]"
          data-testid="create-role"
        />
        <UiField
          v-if="departmentStatus === 'legacy'"
          v-model="form[USER_FORM_FIELDS.department]"
          label="部门归属"
          :error="fieldErrors[USER_FORM_FIELDS.department]"
          hint="可留空，表示暂未分配部门。"
          data-testid="create-department"
        />
        <UiSelect
          v-else
          v-model="form[USER_FORM_FIELDS.department]"
          label="部门归属"
          :options="[{ value: '', label: '暂不分配部门' }, ...departmentOptions.slice(1)]" searchable
          :disabled="!canSetDepartment"
          :error="fieldErrors[USER_FORM_FIELDS.department]"
          data-testid="create-department"
        />
        <p v-if="!canSetDepartment" class="demo-note">部门目录就绪后可保存。</p>
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-create" @click="close" />
        <UiButton
          variant="primary"
          :loading="busyKind === USER_WRITE_CREATE"
          :disabled="!canSetDepartment"
          label="开通账号"
          data-testid="submit-create"
          @click="submitCreate"
        />
      </template>
    </UiDialog>

    <UiDialog
      v-model="dlgResetPassword"
      title="重置密码"
      description="重置后，原登录会失效。用户需重新登录并修改临时密码。"
      :busy="busyKind === USER_WRITE_RESET_PASSWORD"
    >
      <div class="panel-shell">
        <UiField :model-value="targetName" label="账号名" readonly data-testid="reset-password-username" />
        <UiField
          v-model="form[USER_FORM_FIELDS.resetPassword]"
          type="password"
          label="临时密码"
          required
          :error="fieldErrors[USER_FORM_FIELDS.resetPassword]"
          :hint="USER_RULE_HINTS.newPasswordTooShort"
          data-testid="reset-password-value"
        />
        <UiField
          v-model="form[USER_FORM_FIELDS.resetPasswordConfirm]"
          type="password"
          label="重复临时密码"
          required
          :error="fieldErrors[USER_FORM_FIELDS.resetPasswordConfirm]"
          data-testid="reset-password-confirm"
        />
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-reset-password" @click="close" />
        <UiButton
          variant="primary"
          :loading="busyKind === USER_WRITE_RESET_PASSWORD"
          label="确认重置"
          data-testid="submit-reset-password"
          @click="submitResetPassword"
        />
      </template>
    </UiDialog>

    <UiDialog
      v-model="dlgStatus"
      :title="chosenRow?.status === 'active' ? '停用账号' : '恢复账号'"
      :description="chosenRow?.status === 'active'
        ? '停用后，原登录立即失效。已有资料、任务、成果和审计记录会保留。'
        : '恢复后，用户需重新登录。权限按当前角色和部门生效，旧任务不会自动重启。'"
      :busy="busyKind === USER_WRITE_STATUS"
    >
      <div class="panel-shell">
        <UiField :model-value="targetName" label="操作账号" readonly data-testid="status-username" />
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-status" @click="close" />
        <UiButton
          variant="primary"
          :loading="busyKind === USER_WRITE_STATUS"
          :label="chosenRow?.status === 'active' ? '确认停用' : '确认恢复'"
          data-testid="submit-status"
          @click="submitStatus(chosenRow?.status === 'active' ? 'disabled' : 'active')"
        />
      </template>
    </UiDialog>

    <UiDialog
      v-model="dlgPassword"
      title="修改密码"
      description="输入此账号的当前密码，再设置新密码。"
      :busy="busyKind === USER_WRITE_PASSWORD"
    >
      <div class="panel-shell">
        <UiField
          :model-value="form[USER_FORM_FIELDS.username]"
          label="账号名"
          readonly
          hint="当前选择的账号，无法在此修改。"
          data-testid="password-username"
        />
        <UiField
          v-model="form[USER_FORM_FIELDS.oldPassword]"
          type="password"
          label="当前密码"
          :hint="USER_RULE_HINTS.passwordTooShort"
          :error="fieldErrors[USER_FORM_FIELDS.oldPassword]"
          data-testid="password-old"
        />
        <UiField
          v-model="form[USER_FORM_FIELDS.newPassword]"
          type="password"
          label="新密码"
          :hint="USER_RULE_HINTS.newPasswordTooShort"
          :error="fieldErrors[USER_FORM_FIELDS.newPassword]"
          data-testid="password-new"
        />
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-password" @click="close" />
        <UiButton
          variant="primary"
          :loading="busyKind === USER_WRITE_PASSWORD"
          label="保存密码"
          data-testid="submit-password"
          @click="submitPassword"
        />
      </template>
    </UiDialog>

    <UiDialog
      v-model="dlgDepartment"
      title="调整部门归属"
      description="为此账号调整部门，留空表示取消部门归属。"
      :busy="busyKind === USER_WRITE_DEPARTMENT"
    >
      <div class="panel-shell">
        <UiField
          :model-value="form[USER_FORM_FIELDS.username]"
          label="账号名"
          readonly
          hint="当前选择的账号，无法在此修改。"
          data-testid="department-username"
        />
        <UiField
          v-if="departmentStatus === 'legacy'"
          v-model="form[USER_FORM_FIELDS.department]"
          label="部门归属"
          :error="fieldErrors[USER_FORM_FIELDS.department]"
          hint="未分配部门的非管理员账号无法检索文档或访问成果。"
          data-testid="department-value"
        />
        <UiSelect
          v-else
          v-model="form[USER_FORM_FIELDS.department]"
          label="部门归属"
          :options="departmentOptions" searchable
          :disabled="!canSetDepartment"
          :error="fieldErrors[USER_FORM_FIELDS.department]"
          data-testid="department-value"
        />
        <p v-if="!canSetDepartment" class="demo-note">部门目录就绪后可保存。</p>
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-department" @click="close" />
        <UiButton
          variant="primary"
          :loading="busyKind === USER_WRITE_DEPARTMENT"
          :disabled="!canSetDepartment"
          label="保存部门"
          data-testid="submit-department"
          @click="submitDepartment"
        />
      </template>
    </UiDialog>

    <UiDialog
      v-model="dlgRole"
      title="调整角色"
      description="可读密级上限：员工 1 级，负责人 2 级，管理员和审计员 3 级。保存后即生效。"
      :busy="busyKind === USER_WRITE_ROLE"
    >
      <div class="panel-shell">
        <p v-if="currentAssignment?.job_role_id" class="demo-note">直接调整角色会解除现有岗位归属。</p>
        <UiField
          :model-value="form[USER_FORM_FIELDS.username]"
          label="账号名"
          readonly
          hint="当前选择的账号，无法在此修改。"
          data-testid="role-username"
        />
        <UiSelect
          v-model="form[USER_FORM_FIELDS.role]"
          label="角色"
          :options="roleOptions"
          :error="fieldErrors[USER_FORM_FIELDS.role]"
          data-testid="role-value"
        />
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-role" @click="close" />
        <UiButton
          variant="primary"
          :loading="busyKind === USER_WRITE_ROLE"
          label="保存角色"
          data-testid="submit-role"
          @click="submitRole"
        />
      </template>
    </UiDialog>

    <UiDialog
      v-model="dlgDelete"
      title="删除账号"
      description="请核对账号信息。删除后无法恢复。"
      :busy="busyKind === USER_WRITE_DELETE"
      size="sm"
    >
      <div class="panel-shell">
        <UiErrorState
          v-if="!deletePath"
          :title="USERS_UNADDRESSABLE_TITLE"
          :description="USERS_UNADDRESSABLE_MESSAGE"
          :retryable="false"
          dense
        />
        <p v-else>
          即将删除账号
          <strong>{{ chosenRow ? chosenRow.username : '' }}</strong>
          （名册编号 {{ chosenRow ? chosenRow.id : '' }}），并接受这一步不可逆。
        </p>
      </div>
      <template #footer="{ close }">
        <UiButton variant="ghost" label="取消" data-testid="cancel-delete" @click="close" />
        <UiButton
          v-if="deletePath"
          variant="danger"
          :loading="busyKind === USER_WRITE_DELETE"
          label="确认删除"
          data-testid="confirm-delete"
          @click="confirmDelete"
        />
      </template>
    </UiDialog>
  </div>
</template>
