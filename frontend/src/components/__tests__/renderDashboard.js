import { createSSRApp, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { renderToString } from '@vue/server-renderer'

// The dashboard includes the daily brief, which reads the current route on first render.
export async function renderDashboard(component) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ name: 'overview', path: '/overview', component }],
  })
  await router.push('/overview')
  return renderToString(createSSRApp({ render: () => h(component) }).use(router))
}
