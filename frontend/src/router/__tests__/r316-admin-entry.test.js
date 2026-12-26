/**
 * R316 判据④ · 「账号与组织」的入口可达性
 *
 * 这一屏今天的状态（R426 现读@ac84f1a 改口）：地址是真的，入口也已经接线了。
 *   · /admin 是一屏（meta.screen），深链直达渲染的就是 AdminPanel —— 与图谱同一类落点；
 *   · 它不占一级入口：screenIds 与 navigation 两本名单里都没有它，钉这一格的是下面「它是一屏但
 *     不是一级」那条用例 —— 它说的是「不占一级」，不是「谁都不画它」；
 *   · 入口按角色派生：侧栏那枚 v-for 吃的就是 navigationForRole(userRole)，管理员那一档多出的正
 *     是 administratorNavigation 那一截（今天两枚），其余各档一枚都不多 —— 下面两组用例分的
 *     就是这两件事；接线那两条断言认的是同一件事，见本文件「壳层真的按角色派生入口」。
 *
 * 为什么入口规则只认角色名一枚，而不在前端建第二套权限表：能不能读只在服务端那道
 * ACTION_MANAGE_USERS 闸上说（app/api/v1/auth.py:107、app/common/policy.py:44/:95、
 * app/common/permissions.py:15 只有 admin 名下有这一项），前端把它抄一份就是两份真源。
 * 最后那枚钉子钉的是「接线之后仍然不许在壳层里长出一张权限表」。
 */
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { createMemoryHistory } from 'vue-router'
import AdminPanel from '../../components/AdminPanel.vue'
import {
  ADMINISTRATOR_ROLE,
  administratorNavigation,
  canVisit,
  createAppRouter,
  navigation,
  navigationForRole,
  routes,
  screenIds,
  screenRouteIds,
} from '../index.js'

const read = rel => readFileSync(new URL(rel, import.meta.url), 'utf8').replace(/\r\n/g, '\n')
const app = read('../../App.vue')
const adminRoute = routes.find(route => route.name === 'admin')

describe('R316④ · /admin 是一屏，而且是真落点', () => {
  it('路由表里有一条 /admin 挂 AdminPanel，屏名只写一遍（meta.title）', () => {
    expect(adminRoute, '路由表里没有 /admin 这一屏').toBeTruthy()
    expect(adminRoute.path).toBe('/admin')
    expect(adminRoute.component).toBe(AdminPanel)
    expect(adminRoute.meta.screen).toBe(true)
    expect(adminRoute.meta.title).toBe('账号与组织')
    expect(adminRoute.meta.administratorOnly).toBe(true)
    expect(adminRoute.meta.icon).toMatch(/^M/)
  })

  it('深链直达解析得到、渲染的就是这一屏（不是「名字对上了」而是同一份 HTML）', async () => {
    const router = createAppRouter({ history: createMemoryHistory() })
    await router.push('/admin')
    expect(router.currentRoute.value.name).toBe('admin')
    const resolved = router.resolve('/admin')
    const mounted = resolved.matched[resolved.matched.length - 1].components.default
    expect(mounted).toBe(AdminPanel)
    expect(resolved.meta.title).toBe('账号与组织')
    expect(await renderToString(h(mounted))).toBe(await renderToString(h(AdminPanel)))
  })

  it('它是一屏但不是「一级」：screenIds 与 navigation 都没有它，谁都不许多出一枚入口', () => {
    expect(screenRouteIds).toContain('admin')
    expect(screenIds).not.toContain('admin')
    expect(navigation.map(item => item.id)).not.toContain('admin')
    expect(adminRoute.meta.primary).toBe(false)
    // 非一级的写法与图谱同一条（primary:false 派生不出导航项），这一格不许被改成默认一级
    expect(navigation.every(item => item.id !== 'admin')).toBe(true)
  })
})

describe('R316④ · 入口该由谁派生', () => {
  // R316 定下这一格时清单里就一枚；R399 判据①（甲案）交出第二枚「运行留痕」，走的是同一枚
  // administratorOnly 声明；R505 判据 A/B/C 再交出三枚（目标账 / 评测报告 / 审计事件），形状一字未改。
  // 断言强度未降：名单仍是定长 toEqual（顺序 = 路由表顺序），
  // 多一枚、少一枚、把别人的入口混进来都当场红，没换成包含式。
  it('管理员有八个管理入口，入口名称与对应页面一致', () => {
    expect(administratorNavigation).toHaveLength(8)
    expect(administratorNavigation.map(item => item.id)).toEqual(['admin', 'model-management', 'external-apps', 'expense-approval-settings', 'traces', 'slo', 'evaluations', 'audit-events'])
    const item = administratorNavigation[0]
    expect(item).toEqual({ id: 'admin', label: '账号与组织', icon: adminRoute.meta.icon })
    expect(item.label, '入口没有可及名称').toBeTruthy()
    expect(item.icon).toMatch(/^M/)
    const traceRoute = routes.find(route => route.name === 'traces')
    expect(administratorNavigation.find(item => item.id === 'traces')).toEqual({ id: 'traces', label: '任务运行记录', icon: traceRoute.meta.icon })
  })

  it('外部应用管理仅对管理员开放菜单与直接访问', () => {
    const route = createAppRouter({ history: createMemoryHistory() }).resolve('/admin/apps')
    expect(route.name).toBe('external-apps')
    expect(route.meta.title).toBe('外部应用管理')
    expect(canVisit(route.meta, 'admin')).toBe(true)
    for (const role of ['staff', 'manager', 'auditor', undefined]) {
      expect(canVisit(route.meta, role)).toBe(false)
      expect(navigationForRole(role).map(item => item.id)).not.toContain(route.name)
    }
  })

  it('只有管理员可通过菜单或直接访问地址进入模型管理', () => {
    const route = createAppRouter({ history: createMemoryHistory() }).resolve('/admin/models')
    expect(route.name).toBe('model-management')
    expect(route.meta.title).toBe('模型管理')
    expect(route.meta.administratorOnly).toBe(true)
    expect(administratorNavigation[1]).toEqual({ id: route.name, label: route.meta.title, icon: route.meta.icon })
    expect(route.meta.icon).toMatch(/^M/)
    expect(canVisit(route.meta, 'admin')).toBe(true)
    for (const role of ['staff', 'manager', 'auditor', 'Admin', undefined]) {
      expect(canVisit(route.meta, role)).toBe(false)
      expect(navigationForRole(role).map(item => item.id)).not.toContain(route.name)
    }
  })

  it('非管理员看不到管理入口，经理可以查看异常', () => {
    for (const role of ['staff', 'manager', '', undefined, null, 'Admin', 'ADMIN']) {
      expect(navigationForRole(role), `角色 ${String(role)} 拿到了不该看见的入口`).toEqual(role === 'manager' ? navigation : navigation.filter(item => item.id !== 'insights'))
      const ids = navigationForRole(role).map(item => item.id)
      expect(ids).not.toContain('admin')
      // R399：第二枚管理员屏走的是同一张嘴，员工侧同样派生不出来（不是「画出来再藏起来」）。
      expect(ids).not.toContain('traces')
      // R505：那三枚新管理屏走的是同一张嘴，员工侧照样一枚都派生不出来。
      expect(ids).not.toContain('slo')
      expect(ids).not.toContain('evaluations')
      expect(ids).not.toContain('audit-events')
    }
  })

  it('系统管理员保留业务入口并看到七个管理入口', () => {
    // R399 与 R505 往同一份清单里加入口：写法不变，仍是定长 toEqual 与「navigation 那一截原样在前」。
    const forAdmin = navigationForRole(ADMINISTRATOR_ROLE)
    expect(forAdmin.map(item => item.id)).toEqual([...screenIds, 'admin', 'model-management', 'external-apps', 'expense-approval-settings', 'traces', 'slo', 'evaluations', 'audit-events'])
    expect(forAdmin.slice(0, navigation.length)).toEqual(navigation)
    expect(forAdmin).toHaveLength(navigation.length + 8)
  })

  it('ADMINISTRATOR_ROLE 就是后端那枚角色名，不是前端新造的词', () => {
    expect(ADMINISTRATOR_ROLE).toBe('admin')
  })

  it('入口规则不许长成第二套权限表：这一格只认角色名，不复述 ACTION_ 与权限集', () => {
    const source = read('../index.js')
    const block = /export function navigationForRole[\s\S]*?\n\}/.exec(source)
    if (!block) throw new Error('router/index.js 里解析不到 navigationForRole：入口派生这一格换了形状，改的必须是这里。')
    expect(block[0]).not.toMatch(/ACTION_|permission|ROLE_PERMISSIONS|users:manage/)
  })
})

describe('R316④ · 接线缺口与后门', () => {
  it('壳层把按当前角色派生的入口交给唯一的侧栏组件', () => {
    expect(app).toMatch(/import \{[^}]*\bnavigationForRole\b[^}]*\} from '\.\/router'/)
    expect(app.match(/<WorkspaceNavigation\b[^>]*:items="navigationForRole\(userRole\)"/g)).toHaveLength(1)
    expect(app.match(/<WorkspaceNavigation\b/g)).toHaveLength(1)
    expect(app).toMatch(/const userRole = shallowRef\('staff'\)/)
    expect(app).not.toContain('nav-admin')
  })

  it('没有任何面板往 admin 发 goto：员工不会被一块卡片送进这一屏（与图谱同一条规矩）', () => {
    const panelSources = ['DashboardPanel.vue', 'FeedPanel.vue', 'InsightPanel.vue', 'ApprovalPanel.vue', 'ChatPanel.vue', 'GraphPanel.vue', 'AdminPanel.vue']
    for (const name of panelSources) {
      const text = read(`../../components/${name}`)
      expect(text, `${name} 里藏了一枚指向 admin 的入口`).not.toMatch(/emit\(\s*'goto',\s*'admin'/)
      expect(text).not.toMatch(/target:\s*'admin'/)
      expect(text).not.toMatch(/id:\s*'admin'/)
    }
  })

  it('本屏不写不删：路由表这一格只挂一屏一路由，没有第二个 admin', () => {
    expect(routes.filter(route => route.name === 'admin')).toHaveLength(1)
    expect(routes.filter(route => route.path === '/admin')).toHaveLength(1)
  })
})
