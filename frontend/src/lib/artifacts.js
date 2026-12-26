import { http } from './http'
import { readBlobError } from './errcodes'

// Artifact bodies live behind authenticated routes (GET /api/v1/artifacts/{id}/content),
// so an <img src> cannot load them: the browser sends no Authorization header on image
// subresource requests. Every generated file is therefore pulled as a Blob through the
// shared axios instance (which attaches the Bearer token) and displayed from an object URL.

const API_PREFIX = '/api/v1'

export function resolveArtifactUrl(url) {
  if (!url || typeof url !== 'string') return ''
  const trimmed = url.trim()
  if (/^(blob:|data:)/i.test(trimmed)) return trimmed
  if (/^https?:\/\//i.test(trimmed)) return trimmed
  const path = trimmed.startsWith('/') ? trimmed : `/${trimmed}`
  return path.startsWith(API_PREFIX) ? path : `${API_PREFIX}${path}`
}

export function isArtifactRequest(url) {
  const resolved = resolveArtifactUrl(url)
  return !!resolved && !/^(blob:|data:)/i.test(resolved)
}

export function reportDownloadIds(content) {
  const links = String(content || '').matchAll(
    /\[[^\]\n]*下载报告[^\]\n]*\]\(\/api\/v1\/artifacts\/([\w-]+)\/download\)/g,
  )
  return [...new Set(Array.from(links, match => match[1]))]
}

export async function downloadArtifactFile(artifactId, { signal } = {}) {
  const handle = await fetchArtifactBlob('/api/v1/artifacts/' + encodeURIComponent(artifactId) + '/download', { signal })
  if (signal?.aborted) { handle.revoke(); return }
  try {
    const link = document.createElement('a')
    link.href = handle.objectUrl
    link.download = handle.filename || '分析成果'
    link.click()
  } finally {
    setTimeout(() => handle.revoke(), 1000)
  }
}

function createObjectUrl(blob) {
  if (typeof URL === 'undefined' || typeof URL.createObjectURL !== 'function') {
    throw new Error('当前浏览器不支持本地取图')
  }
  return URL.createObjectURL(blob)
}

/**
 * 把后端原文两格搬到 Error 上，随这一发失败一路走到渲染侧（R291 判据②的前半）。
 *
 * 为什么要这一枚函数：下面的 catch 把 blob 错误体交给 errcodes 的通用解析器，
 * 拿回来的是一枚成品 result（六格：code / rawCode / message / rawMessage / retryable / status），
 * 而重建 Error 那几行历史上只复制 message/status/code/retryable —— rawMessage 与 rawCode
 * 在这道消费口当场被丢掉。数据出口不修，渲染侧（components/ui 的详情区）就永远没有东西可展示，
 * 客户「把后端原文贴给运维」时屏幕上仍然一个字符都看不到。
 *
 * 为什么只在非空时挂：这两格的语义是「后端就这一发回了什么」。裸码名、422 数组、
 * 传输层错误压根没有信封 message 那一格，留成 undefined 比留成空串诚实 —— 消费方
 * 照样能无条件读（读不到就是今天那张脸，判定在 components/ui/error-detail.js）。
 */
function attachRawText(error, result) {
  if (typeof result.rawMessage === 'string' && result.rawMessage) error.rawMessage = result.rawMessage
  if (typeof result.rawCode === 'string' && result.rawCode) error.rawCode = result.rawCode
  return error
}

export async function fetchArtifactBlob(url, { signal } = {}) {
  const target = resolveArtifactUrl(url)
  if (!target) {
    const error = new Error('缺少图表地址')
    error.code = 'missing_url'
    throw error
  }

  let response
  try {
    // baseURL:'' keeps /static/... and absolute URLs from being rewritten under /api/v1.
    response = await http.get(target, { baseURL: '', responseType: 'blob', timeout: 30000, signal })
  } catch (err) {
    const status = err?.response?.status
    const blob = err?.response?.data
    if (blob instanceof Blob && status) {
      // errcodes 的通用解析器接手（A-4-1）。私拷那份只回一个字符串，既不接 status，
      // 又会把后端原串（常常就是裸码名 permission_denied）当文案抛给界面；
      // 这里把 status 传进去，非 JSON / 空 body 也能按 HTTP 状态归类成一句人话。
      const result = await readBlobError(blob, status)
      const error = new Error(result.message)
      error.status = status
      error.code = result.code || `http_${status}`
      error.retryable = result.retryable
      attachRawText(error, result)
      throw error
    }
    if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') {
      const error = new Error('取图已取消')
      error.code = 'aborted'
      throw error
    }
    const error = new Error(err?.message || '取图失败')
    error.code = err?.code || 'network_error'
    throw error
  }

  if (!response || (response.status < 200 || response.status >= 300)) {
    const status = response?.status ?? 0
    const error = new Error(`取图失败（HTTP ${status}）`)
    error.status = status
    error.code = `http_${status}`
    throw error
  }

  const blob = response.data
  if (!blob || !blob.size) {
    const error = new Error('图表内容为空')
    error.code = 'empty_artifact'
    throw error
  }

  const objectUrl = createObjectUrl(blob)
  const disposition = String(response.headers?.['content-disposition'] || '')
  const encoded = disposition.match(/filename\*=utf-8''([^;]+)/i)
  const plain = disposition.match(/filename="([^"]+)"/i)
  let filename = plain?.[1] || ''
  if (encoded) {
    try { filename = decodeURIComponent(encoded[1]) } catch (_) { /* retain plain filename */ }
  }
  filename = filename.split(/[\\/]/).pop().replace(/[\x00-\x1f]/g, '')
  let revoked = false
  return {
    objectUrl,
    filename,
    blob,
    mediaType: blob.type || 'image/png',
    size: blob.size,
    revoke() {
      if (revoked) return
      revoked = true
      try {
        URL.revokeObjectURL(objectUrl)
      } catch (_) { /* already released */ }
    },
  }
}
