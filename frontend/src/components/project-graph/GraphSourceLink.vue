<script setup>
import { computed } from 'vue'

const props = defineProps({ href: String })
const safeHref = computed(() => /^\/(?!\/)[^\\\u0000-\u001f]*$/u.test(props.href || '') ? props.href : '')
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
