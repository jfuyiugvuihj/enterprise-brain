import axios from 'axios'
import { FALLBACK_MESSAGE, errorCodeOf, normalizeError } from './errcodes'

// 全站唯一的 HTTP 入口：一个 axios 实例、一个 token 来源、一条 401 处理路径。
// 需要流式读取的地方（SSE）走 authedFetch，但它取的是同一个 token。

export const API_BASE = '/api/v1'
export const TOKEN_KEY = 'eb_token'
export const USER_KEY = 'eb_user'
export const ROLE_KEY = 'eb_role'
export const DEPARTMENT_KEY = 'eb_department'
export const EXPIRES_KEY = 'eb_token_expires_at'
export const EXPIRY_REMINDER_MS = 5 * 60 * 1000

export const http = axios.create({ baseURL: API_BASE, timeout: 30000 })

let listener = null
let tabToken = null
let lastUnauthorizedAt = 0

function emit(event) {
  if (!listener) return
  try {
    listener(event)
  } catch (_) { /* 界面订阅者出错不能影响请求链 */ }
}

// App.vue 订阅这里，Toast 与回登录都由它统一呈现。
export function subscribeAuth(handler, readTabToken = null) {
  listener = handler
  tabToken = readTabToken
  return () => { listener = null; tabToken = null }
}

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || ''
  } catch (_) {
    return ''
  }
}

export function hasSession() {
  return !!getToken()
}

export function saveSession(payload = {}) {
  const token = payload.token || ''
  if (!token) return
  const expiresIn = Number(payload.expires_in ?? payload.expiresIn ?? 0)
  try {
    localStorage.setItem(TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, payload.username || '')
    localStorage.setItem(ROLE_KEY, payload.role || 'staff')
    localStorage.setItem(DEPARTMENT_KEY, payload.department || '')
    if (Number.isFinite(expiresIn) && expiresIn > 0) {
      localStorage.setItem(EXPIRES_KEY, String(Date.now() + expiresIn * 1000))
    } else {
      localStorage.removeItem(EXPIRES_KEY)
    }
  } catch (_) { /* 隐私模式下内存态仍然可用 */ }
}

export function clearSession() {
  try {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    localStorage.removeItem(ROLE_KEY)
    localStorage.removeItem(DEPARTMENT_KEY)
    localStorage.removeItem(EXPIRES_KEY)
  } catch (_) { /* 同上 */ }
}

export function msUntilExpiry() {
  let raw = null
  try {
    raw = localStorage.getItem(EXPIRES_KEY)
  } catch (_) {
    return Infinity
  }
  if (!raw) return Infinity // 服务端没给有效期就不猜
  const at = Number(raw)
  if (!Number.isFinite(at)) return Infinity
  return at - Date.now()
}

function isLoginRequest(target) {
  return String(target || '').includes('/login')
}

function handleUnauthorized(message = '登录状态已失效，请重新登录。') {
  if (!hasSession()) return
  const now = Date.now()
  if (now - lastUnauthorizedAt < 3000) return // 并发请求只提示一次
  lastUnauthorizedAt = now
  clearSession()
  emit({ type: 'unauthorized', message })
}

// An old tab must not borrow a new login, or sign it out when its own late
// request returns 401. Keep request identity out of serialized error objects.
const requestTokens = new WeakMap()
function assertCurrent(token) {
  if (token !== getToken() || (tabToken && tabToken() !== token)) {
    throw new axios.CanceledError('登录状态已变化，请重新打开页面。')
  }
}
function checkResponse(config) {
  if (requestTokens.has(config)) assertCurrent(requestTokens.get(config))
}

http.interceptors.request.use(config => {
  if (isLoginRequest(config.url)) return config
  const token = getToken()
  assertCurrent(token)
  requestTokens.set(config, token)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  response => {
    checkResponse(response.config)
    return response
  },
  error => {
    checkResponse(error?.config)
    const status = error?.response?.status
    if (status === 401 && !isLoginRequest(error?.config?.url)) handleUnauthorized()
    if (status === 403 && error?.response?.data?.detail === 'account_unavailable') {
      handleUnauthorized('账号已停用，请联系管理员。')
    }
    if (status === 403 && error?.response?.data?.detail === 'password_change_required') {
      emit({ type: 'password_change_required' })
    }
    return Promise.reject(error)
  },
)

// 到期前提醒；真的过期了就与 401 走同一条收尾路径。
export function startExpiryWatch(intervalMs = 20000) {
  const watched = getToken()
  let reminded = false
  const tick = () => {
    if (watched !== getToken()) {
      clearInterval(timer)
      return
    }
    const remaining = msUntilExpiry()
    if (remaining === Infinity) return
    if (remaining <= 0) {
      clearInterval(timer)
      handleUnauthorized()
      return
    }
    if (!reminded && remaining <= EXPIRY_REMINDER_MS) {
      reminded = true
      const minutes = Math.max(1, Math.round(remaining / 60000))
      emit({ type: 'expiring', message: `登录状态将在约 ${minutes} 分钟后过期，请提前重新登录。` })
    }
  }
  const timer = setInterval(tick, intervalMs)
  tick()
  return () => clearInterval(timer)
}

export async function authedFetch(path, { headers, ...options } = {}) {
  const merged = { ...(headers || {}) }
  const token = getToken()
  assertCurrent(token)
  if (token) merged.Authorization = `Bearer ${token}`
  const url = String(path).startsWith('http') ? path : `${API_BASE}${path}`
  const response = await fetch(url, { ...options, headers: merged })
  assertCurrent(token)
  if (response.status === 401 && !isLoginRequest(path)) handleUnauthorized()
  if (response.status === 403) {
    const body = await response.clone().json().catch(() => null)
    assertCurrent(token)
    if (body?.detail === 'account_unavailable') handleUnauthorized('账号已停用，请联系管理员。')
    if (body?.detail === 'password_change_required') emit({ type: 'password_change_required' })
  }
  return response
}

// 取码与文案映射只有一份实现：lib/errcodes.js（A-4-2 在此收口，原先这个文件里另有两套）。
// 请求层只留两条薄通道：errorCodeOf 判脸、normalizeError 取句子。
export const PERMISSION_DENIED = 'permission_denied'

/**
 * true = 这一步是「没权限」，不是「没数据」，也不是「服务坏了」：给无权限卡，且不给重试按钮。
 * 判据仍是 canonical 稳定码（app/common/policy.py:157-158 产出 permission_denied）；
 * 空列表是 200 响应、压根走不到这里，所以「403 与空列表分开渲染」两条路径天然成立。
 * 比合并前多认两种形状：FastAPI 422 列表、以及只有 data.error_code 的裸体（老那份会漏）。
 * 同时放宽一种：403 且响应体里的码没登记进字典（或没有响应体）时，errcodes 按
 * STATUS_CODES[403] 归成 permission_denied（errcodes.js:151），老那份回空串。
 * 已登记的码不受影响：resource_scope_missing 经 LEGACY_ALIASES 归 authorization_unavailable，
 * 不会被误判成没权限——负例钉在 http.test.js 里。
 */
export function isPermissionDenied(err) {
  return errorCodeOf(err) === PERMISSION_DENIED
}

/**
 * 面板失败态要的一句人话：句子一律出自 errcodes 字典，本函数只决定「字典没话说时退回场景文案」。
 *
 * R281 判据④（改口）：这一枚函数上面原来那半句声称「英文原句与 HTML 错误体都不必在这里防，
 * 因为 errcodes 的 cleanText 会把它们过滤掉」，那是与实现不符的假话，已就地改口。cleanText 实际只清三类：
 * HTML 标签、[object Object] 这一类字符串化的对象、axios 的 "Request failed with status code N"；
 * 它不清英文句子。所以形状 2 的 { code, message } 信封曾经把后端英文原句顶在字典那句中文前面
 * （现场：app/common/authorization.py:94-99 回的 department_override_denied）。
 * 现在真正的防线在字典侧：errcodes.js::dictionaryClaims() 那一处分流 —— 码被字典收编 ⇒
 * 信封 message 不参与人话位竞争，原文改由 normalizeError() 的 rawMessage 报告（判据①）。
 * R380 把同一条原则铺到第二个形状（裸串 detail），防线仍然全在字典侧：errcodes.js::
 * proseIsForHumans() 是全仓唯一问「这句后端原话能不能给人看」的地方，句子出处也仍只有字典一处。
 * 本函数因此仍然不设第二道防线：句子出处只有一处，防英文的地方也只有一处。
 * 钉在 __tests__/r281-dictionary-voice.test.js：把「英文原句优先」改回去必红，把那句假注释
 * 写回这段注释也必红。再加一枚形状钉 __tests__/r380-detail-voice.test.js：防线被抄进本函数
 * （这里长出第二处过滤）当场判红 —— 全仓只准有一道防英文的闸。
 * 合并前这里是自己映射的，还会把形状 2 的码名原样 return（面板把它直插进 UiErrorState 的
 * description，等于把 permission_denied 当人话画上屏）——那条运行时漏码一并收掉。
 */
export function errorDetail(err, fallback = '请求失败') {
  const message = normalizeError(err).message
  return message === FALLBACK_MESSAGE ? (fallback || FALLBACK_MESSAGE) : message
}

export default http
