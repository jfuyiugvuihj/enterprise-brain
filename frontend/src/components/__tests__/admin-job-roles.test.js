import { beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { renderToString } from '@vue/server-renderer'

vi.mock('../../lib/http', async original => ({
  ...await original(),
  http: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
}))
import { http } from '../../lib/http'
import AdminPanel from '../AdminPanel.vue'
import JobRoleAssignment from '../JobRoleAssignment.vue'
import JobRoleDirectory from '../JobRoleDirectory.vue'
import { USER_WRITE_CREATE } from '../../lib/users'

const job = { id: 'shop-lead', name: '门店主管', role: 'manager' }
const target = { username: 'east', job_role_id: null, role: 'staff', department: 'east', auth_version: 3 }
const roster = { status: 200, data: { users: [{ id: 1, ...target }] } }

async function setup(component, props = {}) {
  let bindings
  const emit = vi.fn()
  await renderToString(h(defineComponent({ setup() {
    bindings = component.setup(props, { emit, expose() {} })
    return () => null
  } })))
  return { b: bindings, emit }
}

beforeEach(() => {
  http.get.mockReset().mockImplementation(async url => {
    if (url === '/admin/job-roles') return { data: { job_roles: [job], assignments: [target] } }
    return roster
  })
  http.post.mockReset()
  http.put.mockReset()
})

it('opens an account with the selected role template and its department', async () => {
  const { b } = await setup(AdminPanel)
  await b.loadJobRoles()
  b.openDialog(USER_WRITE_CREATE)
  b.selectCreateJobRole(job.id)
  b.form.username = 'new-staff'
  b.form.password = 'temporary-pass'
  await b.submitCreate()
  expect(b.fieldErrors.value.department).toContain('部门')
  expect(http.post).not.toHaveBeenCalled()
  b.form.department = 'south'
  http.post.mockResolvedValueOnce({ status: 200, data: { status: 'ok' } })
  await b.submitCreate()
  expect(http.post).toHaveBeenCalledWith('/users', {
    username: 'new-staff', password: 'temporary-pass', role: 'manager', department: 'south', job_role_id: job.id,
  })
})

it('creates and renames job roles through distinct write contracts', async () => {
  const { b, emit } = await setup(JobRoleDirectory, { status: 'ready', jobRoles: [job] })
  b.edit()
  b.name.value = '门店店员'
  b.role.value = 'staff'
  http.post.mockResolvedValueOnce({ status: 201, data: { id: 'shop-staff', name: '门店店员', role: 'staff' } })
  await b.save()
  expect(http.post).toHaveBeenCalledWith('/admin/job-roles', { name: '门店店员', role: 'staff' })
  b.edit(job)
  b.name.value = '门店负责人'
  http.put.mockResolvedValueOnce({ status: 200, data: { ...job, name: '门店负责人' } })
  await b.save()
  expect(http.put).toHaveBeenCalledWith('/admin/job-roles', {
    id: job.id, name: '门店负责人', expected_name: job.name,
  })
  expect(emit).toHaveBeenCalledTimes(2)
})

it('binds assignment to the opened account version and requires a fresh read after conflict', async () => {
  const { b, emit } = await setup(JobRoleAssignment, { target, jobRoles: [job] })
  b.jobRoleId.value = job.id
  http.put.mockRejectedValueOnce({ response: { status: 409, data: { detail: '版本已变化' } } })
  await b.save()
  expect(http.put).toHaveBeenCalledWith('/users/job-role', {
    username: 'east', job_role_id: job.id, expected_auth_version: 3,
  })
  expect(b.message.value).toContain('重新读取')
  await b.save()
  expect(http.put).toHaveBeenCalledTimes(1)
  expect(emit).not.toHaveBeenCalledWith('saved', expect.anything())
})
