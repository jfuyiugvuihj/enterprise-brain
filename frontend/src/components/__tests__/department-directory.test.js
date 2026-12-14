import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { renderToString } from '@vue/server-renderer'

vi.mock('../../lib/http', async original => ({
  ...await original(),
  http: { put: vi.fn() },
}))
import { http } from '../../lib/http'
import DepartmentDirectory from '../DepartmentDirectory.vue'

const group = { key: 'group', name: '甲集团' }
const store = { key: 'store', name: '门店', parent_key: 'group' }
const counter = { key: 'counter', name: '柜台', parent_key: 'store' }
const branch = { key: 'branch', name: '乙集团' }
const props = { departments: [counter, branch, store, group], status: 'ready' }

beforeEach(() => {
  http.put.mockReset().mockResolvedValue({})
})

async function directory() {
  let bindings
  const emit = vi.fn()
  await renderToString(h(defineComponent({ setup() {
    bindings = DepartmentDirectory.setup(props, { emit, expose() {} })
    return () => null
  } })))
  return { bindings, emit }
}

it('lists departments under their parent with the complete path', async () => {
  const html = await renderToString(h(DepartmentDirectory, props))
  expect(html).toContain('甲集团 / 门店 / 柜台')
  const rows = Array.from(html.matchAll(/data-department-key="([^"]+)"/g), match => match[1])
  expect(rows.indexOf('store')).toBe(rows.indexOf('group') + 1)
  expect(rows.indexOf('counter')).toBe(rows.indexOf('store') + 1)
  expect(html).toContain('data-testid="edit-department-parent"')
})

it('offers the top level and valid parent paths, and sends the parent seen when the dialog opened', async () => {
  const { bindings: panel, emit } = await directory()
  panel.editParent(store)
  expect(panel.parentOptions.value).toContainEqual({ label: '顶级部门', value: '' })
  expect(panel.parentOptions.value.map(option => option.value).sort()).toEqual(['', 'branch', 'group'])
  expect(panel.canSaveParent.value).toBe(false)
  panel.parentKey.value = ''
  await panel.saveParent()
  expect(http.put).toHaveBeenCalledWith('/admin/departments/parent', {
    key: 'store', parent_key: null, expected_parent_key: 'group',
  })
  expect(emit).toHaveBeenCalledWith('reload')
})

it('blocks a repeated save after a conflict and offers to refresh the directory', async () => {
  const { bindings: panel, emit } = await directory()
  panel.editParent(group)
  panel.parentKey.value = 'branch'
  http.put.mockRejectedValueOnce({ response: { status: 409 } })
  await panel.saveParent()
  expect(http.put).toHaveBeenCalledWith('/admin/departments/parent', {
    key: 'group', parent_key: 'branch', expected_parent_key: null,
  })
  expect(panel.parentError.value).toContain('重新读取')
  expect(panel.canSaveParent.value).toBe(false)
  await panel.saveParent()
  expect(http.put).toHaveBeenCalledTimes(1)
  expect(emit).not.toHaveBeenCalled()
  panel.reloadParentDirectory()
  expect(panel.parentOpen.value).toBe(false)
  expect(emit).toHaveBeenCalledWith('reload')
})
