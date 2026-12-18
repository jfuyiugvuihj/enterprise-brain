import { computed, inject, provide } from 'vue'

const accessKey = Symbol('workspaceAccess')

// Only controls the presentation. The server still checks every action and resource.
// Approval of a specific request belongs to its assignee, never to a role alone.
export function workspaceAccess(role) {
  const admin = role === 'admin'
  const manage = admin || role === 'manager'
  const contributor = manage || role === 'staff'
  return {
    role,
    admin,
    canAnalyze: contributor,
    canUpload: contributor,
    canDelete: admin,
    canManageAlerts: manage,
    canReviewRelations: manage,
    canAudit: admin || role === 'auditor',
  }
}

export function provideWorkspaceAccess(role) {
  const access = computed(() => workspaceAccess(role.value))
  provide(accessKey, access)
  return access
}

export function useWorkspaceAccess() {
  return inject(accessKey, () => computed(() => workspaceAccess('staff')), true)
}
