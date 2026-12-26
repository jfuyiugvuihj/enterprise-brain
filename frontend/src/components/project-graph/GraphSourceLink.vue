<script setup>
import { computed } from 'vue'

const props = defineProps({ href: String })
const safeHref = computed(() => {
  if (!/^\/(?!\/)[^\\\u0000-\u001f]*$/u.test(props.href || '')) return ''
  if (props.href.startsWith('/expense-approval?')) {
    const query = new URLSearchParams(props.href.split('?')[1])
    query.set('via', 'project-graph')
    return '/expense-approval?' + query.toString()
  }
  if (!props.href.startsWith('/docs?')) return props.href
  const query = new URLSearchParams(props.href.slice(6))
  query.set('via', 'project-graph')
  return '/docs?' + query.toString()
})
</script>

<template>
  <RouterLink v-if="safeHref && !safeHref.startsWith('/api/')" :to="safeHref" class="graph-source-link"><slot /></RouterLink>
</template>

<style scoped>
.graph-source-link {
  color: var(--legacy-link, var(--legacy-ink-strong));
  font-weight: 650;
  text-decoration: underline;
  text-underline-offset: 0.2em;
}
</style>
