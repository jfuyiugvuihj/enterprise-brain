import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { renderToString } from '@vue/server-renderer'

vi.mock('../../lib/http', async original => ({
  ...await original(),
  http: { get: vi.fn(), put: vi.fn() },
}))
import { http } from '../../lib/http'
import DatasetDepartmentMapping from '../DatasetDepartmentMapping.vue'

const filename = 'Sales #1.csv'
const endpoint = '/data-files/Sales%20%231.csv/department-mapping'
const preview = {
  version_id: 'sales:v1', revision: 4, columns: ['Area', 'Amount'],
  values: [{ value: 'EAST', rows: 2 }, { value: 'WEST', rows: 1 }, { value: '__proto__', rows: 1 }],
  unassigned_rows: 2, total_rows: 5,
  mapping: { column: 'Area', values: { EAST: 'east' }, grant_access: false },
  departments: [{ key: 'east', name: 'East office' }, { key: 'west', name: 'West office' }],
}

async function panel() {
  let bindings
  const emit = vi.fn()
  await renderToString(h(defineComponent({ setup() {
    bindings = DatasetDepartmentMapping.setup({ filename }, { emit, expose() {} })
    return () => null
  } })))
  await Promise.resolve()
  return { b: bindings, emit }
}

beforeEach(() => {
  http.get.mockReset().mockResolvedValue({ data: preview })
  http.put.mockReset().mockResolvedValue({ data: preview })
})

it('publishes the selected column and exact mapped values using the loaded revision', async () => {
  const { b, emit } = await panel()
  expect(http.get).toHaveBeenCalledWith(endpoint, expect.objectContaining({ signal: expect.anything() }))
  b.assignDepartment('WEST', 'west')
  b.assignDepartment('__proto__', 'east')
  expect(b.hiddenRows.value).toBe(1)
  await b.publishMapping()
  expect(http.put).toHaveBeenCalledWith(endpoint, {
    expected_version_id: 'sales:v1', expected_revision: 4, column: 'Area',
    values: Object.fromEntries([['EAST', 'east'], ['WEST', 'west'], ['__proto__', 'east']]),
    grant_access: false,
  })
  expect(emit).toHaveBeenCalledWith('saved', filename)
})

it('requires an explicit reload after a conflict and never resubmits the draft', async () => {
  const { b, emit } = await panel()
  b.assignDepartment('WEST', 'west')
  http.put.mockRejectedValueOnce({ response: { status: 409 } })
  await b.publishMapping()
  expect(b.conflicted.value).toBe(true)
  expect(b.message.value).toContain('重新读取')
  await b.publishMapping()
  expect(http.put).toHaveBeenCalledTimes(1)
  expect(emit).not.toHaveBeenCalled()

  http.get.mockResolvedValueOnce({ data: { ...preview, version_id: 'sales:v2', revision: 0, mapping: null } })
  await b.loadMapping()
  expect(b.conflicted.value).toBe(false)
  expect(b.column.value).toBe('')
  expect(b.canPublish.value).toBe(false)
})

it('blocks publishing if the version changes while previewing a different column', async () => {
  const { b } = await panel()
  http.get.mockResolvedValueOnce({ data: { ...preview, version_id: 'sales:v2', revision: 0, mapping: null } })
  await b.loadMapping('Amount')
  expect(http.get.mock.lastCall[1].params).toEqual({ column: 'Amount' })
  expect(b.conflicted.value).toBe(true)
  expect(b.canPublish.value).toBe(false)
})


it('keeps publishing disabled until at least one source value is mapped', async () => {
  const { b } = await panel()
  b.assignDepartment('EAST', '')
  expect(b.hiddenRows.value).toBe(5)
  expect(b.canPublish.value).toBe(false)
  await b.publishMapping()
  expect(http.put).not.toHaveBeenCalled()
})
