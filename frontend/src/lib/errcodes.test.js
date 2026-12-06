import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import {
  blobErrorText,
  errorCodeLabel,
  errorCodeOf,
  errorText,
  ERROR_CODES,
  FALLBACK_MESSAGE,
  formatError,
  FRONTEND_ONLY_CODES,
  isRetryable,
  LEGACY_ALIASES,
  normalizeError,
  PROSE_ALIASES,
  readBlobError,
  STATUS_CODES,
} from './errcodes.js'

/**
 * 列 A —— 错误码词表的真源（A-6 ③）。
 *
 * 这里以前是两个手抄数组：BLUEPRINT 17 码、EVIDENCE_CODES 16 码，两边都不读真源。后果是
 * 曾经对照两个手抄数组，后端新增错误码时无法发现前端缺少文案。
 * 对照当前工作树的 contracts.py，使同一次提交里的前后端错误码能一起验证。
 */
const CONTRACT_REF = 'codex/data-file-catalog'
const CONTRACT_SOURCE = 'app/agents/contracts.py'
/** A-6 ③ 实量 26 码。这里取下限而不是等号：真源再加码应由 A − C 去催前端补话，不该由一个魔数拦。 */
const CONTRACT_MIN_CODES = 26

function showAtRef(path) {
  let text
  try {
    text = execFileSync('git', ['show', `${CONTRACT_REF}:${path}`], { encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 })
  } catch (cause) {
    throw new Error(
      `读不到真源 ${CONTRACT_REF}:${path}（git show 失败：${cause.message}）。` +
        '码表对账不许降级：这里必须红，skip 等于回到装饰。',
    )
  }
  if (typeof text !== 'string' || !text.trim()) {
    throw new Error(`git show ${CONTRACT_REF}:${path} 返回空内容，无法对账。`)
  }
  return text
}

/** 解析 ErrorEnvelope.code 的 `code: Literal[ ... ]` 块；解析不出来必须抛，不许静默回空数组 */
function parseCodeLiteral(src, label) {
  const block = /code:\s*Literal\[([\s\S]*?)\]/.exec(src)
  if (!block) {
    throw new Error(
      `${label} 里解析不到 ErrorEnvelope.code 的 Literal[...] 块：后端枚举形状变了，` +
        '要同步改这里的解析，不能让它退化成空对账。',
    )
  }
  const codes = [...block[1].matchAll(/"([a-z][a-z0-9_]*)"/g)].map((match) => match[1])
  if (codes.length < CONTRACT_MIN_CODES) {
    throw new Error(
      `${label} 只解析出 ${codes.length} 个码，少于 A-6 ③ 实量的 ${CONTRACT_MIN_CODES} 个：` +
        '疑似解析被截断，不拿残缺的名单去对账。',
    )
  }
  const dupes = codes.filter((code, index) => codes.indexOf(code) !== index)
  if (dupes.length) {
    throw new Error(`${label} 的枚举里有重码：${dupes.join(', ')}`)
  }
  return codes
}

const CONTRACT = parseCodeLiteral(readFileSync(new URL('../../../app/agents/contracts.py', import.meta.url), 'utf8'), CONTRACT_SOURCE)

const ENUM = Object.keys(ERROR_CODES)
/** 前端合法码就是 ERROR_CODES 的键；是否覆盖真源由 A − C / C − A 两条不变量钉，不再靠手抄数组拼 */
const ALL_CODES = ENUM

/** 硬不变量：.code 只能是枚举值或空串，中文散文/未知码一律赶去 rawCode */
const inEnum = (result, label) => {
  expect(typeof result.code, label).toBe('string')
  expect(result.code === '' || ENUM.includes(result.code), `${label} -> code=${result.code}`).toBe(true)
  expect(typeof result.message, label).toBe('string')
  expect(result.retryable, label).toBeTypeOf('boolean')
  expect(typeof result.rawCode, label).toBe('string')
}

const axiosError = (status, detail) => ({
  isAxiosError: true,
  message: `Request failed with status code ${status}`,
  response: { status, data: detail === undefined ? {} : { detail } },
})

describe('码表蓝本', () => {
  it('前端键集合恰好等于真源枚举：一个不自扩，一个不漏', () => {
    expect(ENUM.slice().sort()).toEqual(CONTRACT.slice().sort())
  })

  it('前端自扩码绊线为空：account_unavailable 已被后端追认，不许留残名', () => {
    expect(FRONTEND_ONLY_CODES).toEqual([])
    expect(CONTRACT).toContain('account_unavailable')
  })

  it('每个码都有一句人话与明确的 retryable', () => {
    Object.entries(ERROR_CODES).forEach(([code, entry]) => {
      expect(entry.message, code).toBeTruthy()
      expect(entry.message, code).not.toMatch(/[{}]|https?:\/\/|\/api\//)
      expect(typeof entry.retryable, code).toBe('boolean')
    })
  })

  // R111：后端 app/agents/evidence.py::_terminal_status 从此把「容量不够」与「模型坏了」分色交付
  // —— 同一枚 status=model_unavailable 之下，只报过容量拒绝的那一轮带 error_code=rate_limited。
  // 分色若在前端又被糊回一句话，后端这次改色对客户等于没改：两枚码必须各说各话、各自都能重试。
  it('R111：rate_limited 与 model_unavailable 走不同 message，且都可重试', () => {
    const capacity = ERROR_CODES.rate_limited
    const broken = ERROR_CODES.model_unavailable

    expect(capacity.message).toBeTruthy()
    expect(broken.message).toBeTruthy()
    expect(capacity.message).not.toBe(broken.message)
    expect(capacity.retryable).toBe(true)
    expect(broken.retryable).toBe(true)

    // 再走一遍真实通道：码名喂进 normalizeError，两句人话不许撞在一起
    const capacityView = normalizeError({ response: { data: { detail: 'rate_limited' } } })
    const brokenView = normalizeError({ response: { data: { detail: 'model_unavailable' } } })
    expect(capacityView.code).toBe('rate_limited')
    expect(brokenView.code).toBe('model_unavailable')
    expect(capacityView.message).not.toBe(brokenView.message)
    expect(isRetryable(capacityView)).toBe(true)
    expect(isRetryable(brokenView)).toBe(true)
  })

  it('别名与散文表只指向枚举内的码名，不发明新码', () => {
    Object.entries(LEGACY_ALIASES).forEach(([legacy, alias]) => expect(CONTRACT, legacy).toContain(alias.code))
    Object.entries(PROSE_ALIASES).forEach(([prose, entry]) => expect(ENUM, prose).toContain(entry.code))
  })

  it('穷举：每个枚举码 / 别名码 / 散文码喂进去都收敛到自己', () => {
    ALL_CODES.forEach((code) => {
      const result = normalizeError({ response: { data: { detail: code } } })
      inEnum(result, code)
      expect(result.code, code).toBe(code)
      expect(result.message, code).toBe(ERROR_CODES[code].message)
    })
    Object.entries(LEGACY_ALIASES).forEach(([legacy, alias]) => {
      const result = normalizeError({ response: { data: { detail: legacy } } })
      inEnum(result, legacy)
      expect(result.code, legacy).toBe(alias.code)
      expect(result.rawCode, legacy).toBe(legacy)
    })
    Object.entries(PROSE_ALIASES).forEach(([prose, entry]) => {
      const result = normalizeError({ response: { data: { detail: prose } } })
      inEnum(result, prose)
      expect(result.code, prose).toBe(entry.code)
      expect(result.rawCode, prose).toBe(prose)
      expect(result.message.includes(prose), prose).toBe(false)
    })
    Object.keys(STATUS_CODES).forEach((status) => {
      const result = normalizeError({ response: { status: Number(status), data: {} } })
      inEnum(result, `status ${status}`)
      expect(result.code, status).toBe(STATUS_CODES[status])
    })
  })
})

describe('散文码：鉴权中间件的中文 detail', () => {
  it('app/main.py:104/109 的 401「请先登录」归到 authentication_required', () => {
    const result = normalizeError(axiosError(401, '请先登录'))
    inEnum(result, '请先登录')
    expect(result.code).toBe('authentication_required')
    expect(result.rawCode).toBe('请先登录')
    expect(result.message).toBe(ERROR_CODES.authentication_required.message)
    expect(result.retryable).toBe(false)
  })

  it('app/main.py:113 的 403「账号不可用」不能糊成 permission_denied', () => {
    const result = normalizeError(axiosError(403, '账号不可用'))
    inEnum(result, '账号不可用')
    expect(result.code).toBe('account_unavailable')
    expect(result.message).toContain('停用')
    expect(result.retryable).toBe(false)
  })

  it('没有 HTTP 状态也能认：SSE 事件里只带 detail 原文的情况', () => {
    expect(normalizeError('请先登录').code).toBe('authentication_required')
    expect(normalizeError('账号不可用').code).toBe('account_unavailable')
  })

  it('带首尾空白或尾部句读仍然等值命中', () => {
    expect(normalizeError(axiosError(401, '  请先登录  ')).code).toBe('authentication_required')
    expect(normalizeError(axiosError(401, '请先登录。')).code).toBe('authentication_required')
    expect(normalizeError(axiosError(403, '账号不可用！')).code).toBe('account_unavailable')
  })

  it('近似但不等值的散文不许命中：宁可漏判也不把人踢下线', () => {
    for (const near of ['请先登录以继续本次导出', '请先登录后再试', '账号不可用，请重新登录', '请先登']) {
      const result = normalizeError({ response: { data: { detail: near } } })
      inEnum(result, near)
      expect(result.rawCode, near).toBe(near)
      expect(result.message, near).toBe(near)
    }
  })

  it('漏判时靠 HTTP 状态兜底，不靠猜中文', () => {
    const result = normalizeError(axiosError(401, '请先登录后再试'))
    expect(result.code).toBe('authentication_required')
    expect(result.message).toBe('请先登录后再试')
    const other = normalizeError(axiosError(403, '请先登录后再试'))
    expect(other.code).toBe('permission_denied')
    expect(other.message).toBe('请先登录后再试')
  })

  it('散文命中的已知码不追加「错误码：」小字', () => {
    expect(errorCodeLabel(axiosError(401, '请先登录'))).toBe('')
    expect(formatError(axiosError(403, '账号不可用'))).toBe(ERROR_CODES.account_unavailable.message)
  })
})

describe('形状 1：detail 是字符串稳定码', () => {
  it('所选资料更新后提示新建任务，不让用户反复刷新旧会话', () => {
    const result = normalizeError(axiosError(409, 'document_version_changed'))
    expect(result.code).toBe('conflict')
    expect(result.retryable).toBe(false)
    expect(result.message).toContain('新建任务')
  })
  it('命中字典时出字典句', () => {
    const result = normalizeError(axiosError(415, 'unsupported_file'))
    expect(result.code).toBe('unsupported_file')
    expect(result.rawCode).toBe('')
    expect(result.message).toBe('这个文件类型系统暂不支持，请换一种格式再传。')
    expect(result.retryable).toBe(false)
  })

  it('data.py 的部门范围缺失与同名冲突也走字典', () => {
    // R270 判据①（G19）跟随订正：只换逐字钉的那一句原文，钉法一分未放宽——
    // 旧句「请先选择部门范围，再生成这项结果。」叫用户去按界面上不存在的部门选择器，已由字典改口。
    expect(normalizeError(axiosError(403, 'department_scope_required')).message)
      .toBe('这次没能生成结果：你的账号还没有登记所属部门，系统定不出这份数据该记在哪个部门名下。请联系管理员补上你的部门归属，或改用已登记部门的账号，然后重新发起一次。')
    expect(normalizeError(axiosError(409, 'dataset_filename_conflict')).code).toBe('dataset_filename_conflict')
  })

  it('A-6 ①：storage_unavailable 有独立人话，不与只读降级共用，也不被 503 吞成 model_unavailable', () => {
    const result = normalizeError({ response: { status: 503, data: { detail: 'storage_unavailable' } } })
    inEnum(result, 'storage_unavailable')
    expect(result.code).toBe('storage_unavailable')
    expect(result.message).not.toBe(FALLBACK_MESSAGE)
    expect(result.message).not.toMatch(/[a-z][a-z0-9]*(_[a-z0-9]+)+/)
    expect(result.retryable).toBe(false)
    expect(result.message).not.toMatch(/迁移|数据表/)
    // 表不存在 ≠ 只读降级：两句必须不同，只读那条仍按别名归到 internal_error，不许顺手合并
    const readOnly = normalizeError({ response: { status: 503, data: { detail: 'storage_read_only' } } })
    expect(readOnly.code).toBe('internal_error')
    expect(result.message).not.toBe(readOnly.message)
    expect(result.message).not.toBe(ERROR_CODES.internal_error.message)
    // 显式 detail 必须赢过状态码兜底表
    expect(result.code).not.toBe(STATUS_CODES[503])
    expect(errorCodeLabel(result)).toBe('')
  })

  it('区分未提交的身份检查暂时失败与明确缺表', () => {
    const pending = normalizeError(axiosError(503, 'account_lookup_unavailable'))
    const missing = normalizeError(axiosError(503, 'storage_schema_missing'))
    expect(pending).toMatchObject({ code: 'account_lookup_unavailable', retryable: true })
    expect(pending.message).toContain('请求未提交')
    expect(missing).toMatchObject({ code: 'storage_schema_missing', retryable: false })
    expect(missing.message).toContain('联系管理员')
  })

  it('R103/R106：图谱与开放平台的「这台服务器没开启」不与「只读降级」共用一句话，也不可重试', () => {
    const readOnly = normalizeError({ response: { status: 503, data: { detail: 'storage_read_only' } } })
    const graph = normalizeError({ response: { status: 409, data: { detail: 'knowledge_graph_unconfigured' } } })
    const openPlatform = normalizeError({ response: { status: 409, data: { detail: 'open_platform_unconfigured' } } })
    inEnum(graph, 'knowledge_graph_unconfigured')
    inEnum(openPlatform, 'open_platform_unconfigured')
    // 三件事三种说法：谁把它们并成一句，排查方向就会被指错一次。这里不认文案细节，只认「不许共用」。
    expect(new Set([readOnly.message, graph.message, openPlatform.message]).size).toBe(3)
    // 「重试就能好」只属于只读降级那一族：对着没开的功能重试，永远开不出来。
    expect(readOnly.retryable).toBe(true)
    expect(graph.retryable).toBe(false)
    expect(openPlatform.retryable).toBe(false)
    expect(graph.code).toBe('storage_unavailable')
    expect(openPlatform.code).toBe('storage_unavailable')
  })

  it('历史别名归一到枚举码，原码留在 rawCode', () => {
    const big = normalizeError(axiosError(413, 'upload_too_large'))
    expect(big.code).toBe('unsupported_file')
    expect(big.rawCode).toBe('upload_too_large')
    expect(big.message).toContain('文件太大')
    const idx = normalizeError(axiosError(500, 'document_index_failed'))
    expect(idx.code).toBe('index_publish_failed')
    expect(idx.retryable).toBe(true)
  })

  it('后端已写成人话的 detail 原样直出，只按状态补分类码', () => {
    const result = normalizeError(axiosError(401, '用户名或密码错误'))
    expect(result.message).toBe('用户名或密码错误')
    expect(result.code).toBe('authentication_required')
    expect(errorCodeLabel(result)).toBe('')
  })

  it.each([
    [404, 'application_not_found', 'application_not_found', 'resource_not_found', '找不到要撤销的应用。请刷新应用列表，再选择有效的应用。'],
    [400, 'invalid_date_range', 'invalid_date_range', 'validation_error', '开始日期不能晚于结束日期。请调整日期范围后重新查询。'],
    [403, { code: 'self_verification_refused', message: 'Existing server message' }, 'self_verification_refused', 'permission_denied', '请由另一位有审批权限的同事复核这条关系。'],
  ])('为 HTTP %i 的业务拒绝提供可执行提示', (status, detail, rawCode, code, message) => {
    const result = normalizeError({ response: { status, data: { detail } } })
    expect(result).toMatchObject({ rawCode, code, message, retryable: false })
  })

  it('未知码走兜底句：code 留空、原码进 rawCode 并可报告', () => {
    const err = axiosError(500, 'brand_new_backend_code')
    const result = normalizeError(err)
    inEnum(result, 'brand_new_backend_code')
    expect(result.code).toBe('internal_error')
    expect(result.rawCode).toBe('brand_new_backend_code')
    expect(result.message).toBe(FALLBACK_MESSAGE)
    expect(errorCodeLabel(result)).toBe('错误码：brand_new_backend_code')
    expect(formatError(err)).toBe(`${FALLBACK_MESSAGE}（错误码：brand_new_backend_code）`)
  })

  it('未知码且状态也无法归类时 code 为空，但小字仍在', () => {
    const result = normalizeError({ response: { status: 418, data: { detail: 'teapot_code' } } })
    expect(result.code).toBe('')
    expect(result.rawCode).toBe('teapot_code')
    expect(errorCodeLabel(result)).toBe('错误码：teapot_code')
  })
})

describe('形状 2：detail 是 ErrorEnvelope 对象', () => {
  const envelope = (code, message, retryable) => ({
    isAxiosError: true,
    response: { status: 500, data: { detail: { code, message, retryable, details: { filename: '预算.xlsx', stage: 'index' } } } },
  })

  // R281 判据①改口（不是放宽）：parse_failed 是字典在册的码，人话位归字典那句，
  // 后端 message 不再顶上屏。原文没丢 —— 它改由 rawMessage 报告，所以这里同时钉它。
  it('不再弹 [object Object]，这是上传解析失败的真实回归', () => {
    const result = normalizeError(envelope('parse_failed', '工作簿受密码保护，无法读取。'))
    expect(result.message).toBe('文件内容没能解析成功，请检查文件是否损坏或受保护。')
    expect(result.message).toBe(ERROR_CODES.parse_failed.message)
    expect(result.message).not.toContain('[object Object]')
    expect(result.code).toBe('parse_failed')
    expect(result.rawMessage).toBe('工作簿受密码保护，无法读取。')
  })

  it('envelope 没带 message 时回落到字典句', () => {
    const result = normalizeError(envelope('index_publish_failed', ''))
    expect(result.message).toBe(ERROR_CODES.index_publish_failed.message)
    expect(result.retryable).toBe(true)
  })

  it('envelope 的 retryable 覆盖字典默认值', () => {
    expect(normalizeError(envelope('internal_error', '索引发布失败', true)).retryable).toBe(true)
    expect(normalizeError(envelope('internal_error', '索引发布失败')).retryable).toBe(false)
  })

  it('envelope 的 code 里塞中文也不许污染 .code', () => {
    const result = normalizeError(envelope('请先登录', ''))
    inEnum(result, 'envelope 中文码')
    expect(result.code).toBe('authentication_required')
    expect(result.rawCode).toBe('请先登录')
  })

  it('未知 envelope 码走兜底句但保留原码', () => {
    const err = envelope('mystery_code', '')
    const result = normalizeError(err)
    expect(result.code).toBe('internal_error')
    expect(result.rawCode).toBe('mystery_code')
    expect(result.message).toBe(FALLBACK_MESSAGE)
    expect(formatError(err)).toContain('错误码：mystery_code')
  })

  it('chat.py::_document_index_error 的真实结构能直接吃', () => {
    const result = normalizeError({
      response: {
        status: 500,
        data: { detail: { code: 'index_publish_failed', message: '文件已收到，但没能进入知识库。', retryable: true, details: { filename: '制度.docx', stage: 'publish' } } },
      },
    })
    expect(result.code).toBe('index_publish_failed')
    // R281 判据①改口：信封 message 与字典句只差尾半句，改判之后屏上只能是字典那句；
    // 后端原句进 rawMessage，retryable 那格仍照信封覆盖（判据不改这一格）。
    expect(result.message).toBe(ERROR_CODES.index_publish_failed.message)
    expect(result.rawMessage).toBe('文件已收到，但没能进入知识库。')
    expect(result.retryable).toBe(true)
  })
})

describe('形状 3：FastAPI 422 校验数组', () => {
  it('缺字段时说清是哪个字段', () => {
    const result = normalizeError(axiosError(422, [{ loc: ['body', 'department'], msg: 'Field required', type: 'missing' }]))
    inEnum(result, '422 missing')
    expect(result.code).toBe('validation_error')
    expect(result.message).toBe('「department」为必填项，请补充后再提交。')
    expect(result.retryable).toBe(false)
    expect(errorCodeLabel(result)).toBe('')
  })

  it('类型不符时带上原始 msg', () => {
    const result = normalizeError(axiosError(422, [{ loc: ['body', 'rows', 0, 'threshold'], msg: 'Input should be a valid number', type: 'int_parsing' }]))
    expect(result.code).toBe('validation_error')
    expect(result.message).toContain('threshold')
  })

  it('空数组不退化成 axios 英文原句', () => {
    const result = normalizeError(axiosError(422, []))
    expect(result.code).toBe('validation_error')
    expect(result.message).toBe(ERROR_CODES.validation_error.message)
  })
})

describe('脏输入的不变量', () => {
  const dirt = [
    undefined, null, {}, '', '   ', 0, 123, true, [],
    '[object Object]', { detail: '[object Object]' },
    '<!DOCTYPE html><html><body>502 Bad Gateway</body></html>',
    { response: { status: 502, data: '<html><body>502 Bad Gateway</body></html>' } },
    { response: { status: 401, data: { detail: { code: null, message: null } } } },
    { response: { status: 401, data: { detail: { code: 123, message: 456 } } } },
    { response: { status: 401, data: { detail: [{ loc: null, msg: null }] } } },
    { response: { status: 401, data: { detail: { code: 'x'.repeat(600) } } } },
    { response: { status: 403, data: { detail: { code: 'PERMISSION_DENIED' } } } },
    { response: { status: 403, data: { detail: '权限不足: users:manage' } } },
    { response: { status: 404, data: { detail: '用户不存在' } } },
    { response: { status: 422, data: { detail: 'not an array but a string' } } },
    new Error('会话已过期'),
  ]

  it.each(dirt.map((input, index) => [index, input]))('第 %i 条脏输入：code 落在枚举内、message 是人话、retryable 是布尔', (_index, input) => {
    const result = normalizeError(input)
    inEnum(result, JSON.stringify(input))
    expect(result.message.length, JSON.stringify(input)).toBeGreaterThan(0)
    expect(result.message).not.toContain('[object Object]')
    expect(result.message).not.toMatch(/^<(!doctype|html)/i)
    expect(result.message).not.toMatch(/^Request failed with status code/)
  })

  it('大写/带空格的伪码不许进 code，但原样留在 rawCode 供排查', () => {
    const upper = normalizeError({ response: { status: 403, data: { detail: { code: 'PERMISSION_DENIED' } } } })
    expect(upper.code).toBe('permission_denied')
    expect(upper.rawCode).toBe('PERMISSION_DENIED')
  })

  it('只有状态码也能归类', () => {
    expect(normalizeError({ response: { status: 404, data: {} } }).code).toBe('resource_not_found')
    expect(normalizeError({ response: { status: 429, data: {} } }).message).toBe(ERROR_CODES.rate_limited.message)
    expect(normalizeError({ response: { status: 504, data: {} } }).code).toBe('task_timeout')
    expect(normalizeError({ response: { status: 502, data: '<html>Bad Gateway</html>' } }).code).toBe('internal_error')
    expect(normalizeError({ response: { status: 503, data: {} } }).code).toBe('internal_error')
    expect(normalizeError({ response: { status: 502, data: { detail: 'model_unavailable' } } }).code).toBe('model_unavailable')
  })

  it('断网与超时区分开，且都提示可重试', () => {
    const offline = normalizeError({ code: 'ERR_NETWORK', request: {}, message: 'Network Error' })
    expect(offline.retryable).toBe(true)
    expect(offline.message).toContain('连不上服务')
    expect(offline.rawCode).toBe('ERR_NETWORK')
    const timeout = normalizeError({ code: 'ECONNABORTED', message: 'timeout of 30000ms exceeded' })
    expect(timeout.code).toBe('task_timeout')
  })

  it('喂 undefined / null / 空对象都不崩，给兜底句且无码', () => {
    ;[undefined, null, {}, ''].forEach((input) => {
      const result = normalizeError(input)
      expect(result.message).toBe(FALLBACK_MESSAGE)
      expect(result.code).toBe('')
      expect(result.rawCode).toBe('')
      expect(result.retryable).toBe(false)
    })
  })

  it('裸字符串码与 Error 实例也接得住', () => {
    expect(normalizeError('invalid_filename').message).toBe(ERROR_CODES.invalid_filename.message)
    expect(normalizeError(new Error('会话已过期')).message).toBe('会话已过期')
  })

  it('message 有则优先，data.message 平铺也能识别', () => {
    const result = normalizeError({ response: { status: 400, data: { message: '导出列名不能为空' } } })
    expect(result.message).toBe('导出列名不能为空')
    expect(result.code).toBe('validation_error')
  })
})

describe('isRetryable / errorText / formatError', () => {
  it('只在可重试的码上为真', () => {
    expect(isRetryable(axiosError(429, 'rate_limited'))).toBe(true)
    expect(isRetryable(axiosError(403, 'permission_denied'))).toBe(false)
    expect(isRetryable(axiosError(401, 'authentication_required'))).toBe(false)
    expect(isRetryable(axiosError(403, '账号不可用'))).toBe(false)
  })

  it('errorText 认枚举码、别名与散文', () => {
    expect(errorText('chart_generation_failed')).toBe(ERROR_CODES.chart_generation_failed.message)
    expect(errorText('export_failed')).toContain('导出')
    expect(errorText('请先登录')).toBe(ERROR_CODES.authentication_required.message)
    expect(errorText('nope')).toBe(FALLBACK_MESSAGE)
  })

  it('formatError 对已知码不加噪声小字', () => {
    expect(formatError(axiosError(415, 'unsupported_file'))).toBe(ERROR_CODES.unsupported_file.message)
  })

  it('normalizeError 的产物可以直接喂 errorCodeLabel / formatError', () => {
    const result = normalizeError(axiosError(500, 'odd_code'))
    expect(errorCodeLabel(result)).toBe('错误码：odd_code')
    expect(formatError(result)).toBe(`${FALLBACK_MESSAGE}（错误码：odd_code）`)
  })
})

/**
 * 文案政策（B-5 ②）的字面量侧：后端/sessions.js 有句子把码名夹在正文里直出，
 * 这里断言 normalizeError 会摘掉码名再收口，且政策判据本身可机器验证。
 */
describe('文案政策②：正文夹带裸码名（B-5-2）', () => {
  const BARE = /\b[a-z][a-z0-9]*(_[a-z0-9]+)+\b/

  it('app/api/v1/chat.py:998 的原句认得出码，且吐出去掉码名的字典句', () => {
    const raw = '本轮未产出任何结论（error_code=no_answer_produced），请重试或补充数据范围。'
    const result = normalizeError(axiosError(200, raw))
    inEnum(result, 'chat.py:998')
    expect(result.code).toBe('no_answer_produced')
    expect(result.message).toBe(ERROR_CODES.no_answer_produced.message)
    expect(BARE.test(result.message)).toBe(false)
    expect(errorCodeLabel(result)).toBe('')
  })

  it('lib/sessions.js:376 的中文括号裸码同样收口到字典句', () => {
    const result = normalizeError(axiosError(200, '本轮未产出任何结论（no_answer_produced），请重试或补充数据范围。'))
    expect(result.code).toBe('no_answer_produced')
    expect(result.message).toBe(ERROR_CODES.no_answer_produced.message)
    expect(BARE.test(result.message)).toBe(false)
  })

  it('半角括号 + 英文标点混排也能摘干净', () => {
    const result = normalizeError(axiosError(504, '请求超过系统处理时限(task_timeout)。'))
    expect(result.code).toBe('task_timeout')
    expect(result.message).toBe(ERROR_CODES.task_timeout.message)
  })

  it('内嵌未知码：码名摘出进 rawCode，正文读得通，小字仍可报告', () => {
    const raw = '工作簿没能解析（error_code=workbook_lock_failed），请另存为 xlsx 再传一次。'
    const result = normalizeError(axiosError(400, raw))
    inEnum(result, 'workbook_lock_failed')
    expect(result.code).toBe('validation_error')
    expect(result.rawCode).toBe('workbook_lock_failed')
    expect(BARE.test(result.message)).toBe(false)
    expect(result.message).toContain('请另存为 xlsx 再传一次')
    expect(formatError(result)).toContain('错误码：workbook_lock_failed')
  })

  it('括号里是普通词时一口都不吃：宁可漏判也不改坏句子', () => {
    const result = normalizeError(axiosError(400, '字段（id）不能为空，请补齐后再提交。'))
    expect(result.code).toBe('validation_error')
    expect(result.message).toBe('字段（id）不能为空，请补齐后再提交。')
    expect(result.rawCode).toBe('字段（id）不能为空，请补齐后再提交。')
  })

  it('errorCodeOf 独立通道：只回枚举码或空串，永不回散文', () => {
    ALL_CODES.forEach((code) => {
      expect(errorCodeOf({ response: { status: 200, data: { detail: code } } }), code).toBe(code)
    })
    expect(errorCodeOf(axiosError(401, '请先登录'))).toBe('authentication_required')
    expect(errorCodeOf(axiosError(200, '本轮未产出任何结论（no_answer_produced），请重试或补充数据范围。'))).toBe('no_answer_produced')
    // 状态可归类时按状态给枚举码，状态也给不出时才回空串
    expect(errorCodeOf(axiosError(500, 'odd_new_code'))).toBe('internal_error')
    expect(errorCodeOf(axiosError(200, 'odd_new_code'))).toBe('')
    expect(errorCodeOf(axiosError(500, '完全看不懂的一句话'))).toBe('internal_error')
    expect(errorCodeOf(axiosError(200, '完全看不懂的一句话'))).toBe('')
    expect(errorCodeOf(undefined)).toBe('')
    Object.keys(ERROR_CODES).concat(Object.keys(LEGACY_ALIASES), Object.keys(PROSE_ALIASES)).forEach((input) => {
      const value = errorCodeOf({ response: { status: 200, data: { detail: input } } })
      expect(value === '' || ENUM.includes(value), input).toBe(true)
      expect(/[\u4e00-\u9fff]/.test(value), input).toBe(false)
    })
  })

  it('字典里的每一条用户可见文案自己先过政策：不含裸码名', () => {
    Object.entries(ERROR_CODES).forEach(([code, entry]) => {
      expect(BARE.test(entry.message), code).toBe(false)
    })
    Object.entries(LEGACY_ALIASES).forEach(([legacy, entry]) => {
      expect(BARE.test(entry.message), legacy).toBe(false)
    })
    Object.values(PROSE_ALIASES).forEach((entry) => {
      expect(BARE.test(entry.message || '')).toBe(false)
    })
    expect(BARE.test(FALLBACK_MESSAGE)).toBe(false)
  })
})
describe('blob 错误体解析（B-5 ③，下载与预览的 403 不再被说成「坏了」）', () => {
  it('403 的 JSON 错误体：读得出权限码，句子是人话且不含裸码名', () => {
    const result = blobErrorText('{"detail":"permission_denied"}', 403)
    inEnum(result, '403 权限')
    expect(result.code).toBe('permission_denied')
    expect(result.message).toBe(ERROR_CODES.permission_denied.message)
    expect(result.retryable).toBe(false)
    expect(result.message).not.toMatch(/[a-z][a-z0-9]*(_[a-z0-9]+)+/)
  })

  it('400 的 JSON 错误体：data.py 的部门范围码也认得', () => {
    const result = blobErrorText('{"detail":"department_scope_required"}', 400)
    inEnum(result, '400 部门范围')
    expect(result.code).toBe('department_scope_required')
    expect(result.message).toContain('部门')
  })

  it('非 JSON 一律不采信正文：HTML 网关页与纯文本都不许当人话', () => {
    const html = blobErrorText('<html><head><title>502 Bad Gateway</title></head><body>nginx</body></html>', 502)
    inEnum(html, '502 HTML')
    expect(html.code).toBe('internal_error')
    expect(html.message).toBe(ERROR_CODES.internal_error.message)
    expect(html.retryable).toBe(false)
    for (const leak of ['Bad Gateway', 'nginx', '<', 'html']) expect(html.message).not.toContain(leak)

    const plain = blobErrorText('Forbidden', 0)
    expect(plain.code).toBe('')
    expect(plain.message).toBe(FALLBACK_MESSAGE)

    const broken = blobErrorText('{not json at all', 400)
    expect(broken.code).toBe('validation_error')
    expect(broken.message).toBe(ERROR_CODES.validation_error.message)
  })

  it('空 body：有状态按状态归类，没状态走兜底句，四种空值都一样', () => {
    for (const empty of ['', '   ', null, undefined]) {
      const result = blobErrorText(empty, 403)
      inEnum(result, '空 body 403')
      expect(result.code, String(empty)).toBe('permission_denied')
      expect(result.message).toBe(ERROR_CODES.permission_denied.message)
    }
    expect(blobErrorText('', 0).message).toBe(FALLBACK_MESSAGE)
    expect(blobErrorText('', 0).code).toBe('')
    expect(blobErrorText(undefined, 404).code).toBe('resource_not_found')
  })

  it('野外两种码字段形状都吃：顶层 error_code 与 detail.error_code（含 policy.py 别名）', () => {
    expect(blobErrorText('{"error_code":"unsupported_file"}', 415).code).toBe('unsupported_file')
    expect(blobErrorText('{"message":"model_unavailable"}', 503).code).toBe('internal_error')
    const nested = blobErrorText('{"detail":{"error_code":"principal_inactive"}}', 403)
    expect(nested.code).toBe('account_unavailable')
    expect(nested.rawCode).toBe('principal_inactive')
    expect(errorCodeLabel(nested)).toBe('')
    const envelope = blobErrorText('{"detail":{"code":"index_publish_failed","message":"文件已收到，但没能进入知识库。","retryable":true}}', 500)
    expect(envelope.code).toBe('index_publish_failed')
    // R281 判据①：blob 体走的是同一条 fromEnvelope，改判之后同样出字典句、原文进 rawMessage
    expect(envelope.message).toBe(ERROR_CODES.index_publish_failed.message)
    expect(envelope.rawMessage).toBe('文件已收到，但没能进入知识库。')
    expect(envelope.retryable).toBe(true)
  })

  it('422 校验数组走 blob 也能归位，不退化成英文原句', () => {
    const result = blobErrorText('{"detail":[{"loc":["body","rows"],"msg":"Field required","type":"missing"}]}', 422)
    inEnum(result, 'blob 422')
    expect(result.code).toBe('validation_error')
    expect(result.message).toContain('rows')
    expect(result.message).not.toContain('Field required')
  })

  it('中文散文 detail 走同一条路：鉴权中间件的「请先登录」照样收口', () => {
    expect(blobErrorText('{"detail":"请先登录"}', 401).code).toBe('authentication_required')
    expect(blobErrorText('{"detail":"账号不可用"}', 403).code).toBe('account_unavailable')
    expect(blobErrorText('"请先登录"', 401).code).toBe('authentication_required')
  })

  it('readBlobError：手里是 Blob 时 await 一下，读不出来只按状态降级不抛错', async () => {
    const fake = { text: async () => '{"detail":"permission_denied"}' }
    expect(await readBlobError(fake, 403)).toEqual(blobErrorText('{"detail":"permission_denied"}', 403))
    const gone = { text: async () => { throw new Error('Blob is detached') } }
    const result = await readBlobError(gone, 404)
    inEnum(result, 'Blob 失效')
    expect(result.code).toBe('resource_not_found')
    expect(result.message).toBe(ERROR_CODES.resource_not_found.message)
    expect((await readBlobError('{"detail":"rate_limited"}', 429)).code).toBe('rate_limited')
    expect((await readBlobError(null, 0)).message).toBe(FALLBACK_MESSAGE)
  })

  it('产物与 normalizeError 同形状，可直接喂 formatError / errorCodeOf / isRetryable', () => {
    const result = blobErrorText('{"detail":"odd_download_code"}', 200)
    inEnum(result, '未知下载码')
    expect(result.code).toBe('')
    expect(result.rawCode).toBe('odd_download_code')
    expect(formatError(result)).toBe(FALLBACK_MESSAGE + '（错误码：odd_download_code）')
    expect(errorCodeOf(result)).toBe('')
    expect(isRetryable(result)).toBe(false)
    expect(isRetryable(blobErrorText('{"detail":"model_unavailable"}', 502))).toBe(true)
  })
})


describe('码表对账（A-6 ③：读真源，不读手抄）', () => {
  it('真源读得到也解析得出来：这是下面两条不变量的地基', () => {
    expect(CONTRACT.length).toBeGreaterThanOrEqual(CONTRACT_MIN_CODES)
    expect(new Set(CONTRACT).size).toBe(CONTRACT.length)
    // 兜底码留在枚举最后，读的人一眼能看出谁是兜底（contracts.py 里也是这么排的）
    expect(CONTRACT[CONTRACT.length - 1]).toBe('internal_error')
    // A-6 ① 补的那一档必须真的在真源里，否则 ① 就成了前端自扩
    expect(CONTRACT).toContain('storage_unavailable')
  })

  it('A − C = 空：后端每个 canonical 码都有一句人话，没有一条落到兜底句', () => {
    const missing = CONTRACT.filter((code) => !Object.prototype.hasOwnProperty.call(ERROR_CODES, code))
    expect(missing, '后端发得出、前端只能说兜底句的码').toEqual([])
    CONTRACT.forEach((code) => {
      const result = normalizeError({ response: { data: { detail: code } } })
      expect(result.code, code).toBe(code)
      expect(result.message, code).toBe(ERROR_CODES[code].message)
      expect(result.message, code).not.toBe(FALLBACK_MESSAGE)
      expect(result.message, code).not.toMatch(/[a-z][a-z0-9]*(_[a-z0-9]+)+/)
    })
  })

  it('C − A = 空：前端不许有契约没登记的码名（旧账 C − A = 8 已随 6606f59 收口）', () => {
    const extra = ENUM.filter((code) => !CONTRACT.includes(code))
    expect(extra, '前端有话、契约没登记的码名').toEqual([])
    expect(FRONTEND_ONLY_CODES).toEqual([])
  })

  it('列 B 不再是第二份手抄：evidence.py 由枚举派生，所以 A − B 恒为空', () => {
    const src = showAtRef('app/agents/evidence.py')
    expect(src).toMatch(/_ERROR_CODES\s*=\s*_enum_error_codes\(\)/)
    expect(src).toMatch(/frozenset\(get_args\(model\.model_fields\["code"\]\.annotation\)\)/)
    // 手抄码表一旦回来，A − B 才有非空的可能；先在这里响，别等它把真码洗成 internal_error
    expect(src).not.toMatch(/_ERROR_CODES\s*=\s*[[{]/)
  })

  it('别名表与散文表也各有话，不靠兜底句糊过去', () => {
    Object.keys(LEGACY_ALIASES).forEach((legacy) => {
      const result = normalizeError({ response: { data: { detail: legacy } } })
      expect(result.code, legacy).toBe(LEGACY_ALIASES[legacy].code)
      expect(result.message, legacy).not.toBe(FALLBACK_MESSAGE)
      expect(result.message, legacy).not.toMatch(/[a-z][a-z0-9]*(_[a-z0-9]+)+/)
    })
    Object.keys(PROSE_ALIASES).forEach((prose) => {
      const result = normalizeError({ response: { data: { detail: prose } } })
      expect(result.code, prose).toBe(PROSE_ALIASES[prose].code)
      expect(result.message, prose).not.toBe(FALLBACK_MESSAGE)
    })
  })

  it('状态码表 STATUS_CODES 的取值也全在枚举内（对账时别漏这条通道）', () => {
    Object.entries(STATUS_CODES).forEach(([status, code]) => {
      expect(ENUM, status).toContain(code)
    })
  })
})
