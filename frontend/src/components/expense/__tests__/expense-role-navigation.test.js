import { renderToString } from '@vue/server-renderer'
import { h } from 'vue'
import { describe, expect, it } from 'vitest'
import ExpenseWorkflowPanel from '../ExpenseWorkflowPanel.vue'
import { navigationForRole } from '../../../router'

describe('费用申请与审核职责', () => {
  it('普通员工能进入费用申请，设置入口只向管理员显示', () => {
    expect(navigationForRole('staff')).toContainEqual(expect.objectContaining({ id: 'expense-approval', label: '费用申请' }))
    expect(navigationForRole('manager').map(item => item.id)).not.toContain('expense-approval-settings')
    expect(navigationForRole('staff').map(item => item.id)).not.toContain('expense-approval-settings')
    expect(navigationForRole('admin')).toContainEqual(expect.objectContaining({ id: 'expense-approval-settings', label: '费用审批设置' }))
  })

  it('员工申请与审批待办渲染不同的操作区', async () => {
    const own = await renderToString(h(ExpenseWorkflowPanel))
    const assigned = await renderToString(h(ExpenseWorkflowPanel, { view: 'assigned' }))
    expect(own).toContain('expense-request-form')
    expect(own).not.toContain('expense-workflow-config')
    expect(assigned).toContain('expense-review-panel')
    expect(assigned).not.toContain('expense-request-form')
  })
})
