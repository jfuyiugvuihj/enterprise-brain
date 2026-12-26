<script setup>
import { computed } from 'vue'
import { WORKSPACE_MODULES } from '../lib/workspace-modules'
import { UiButton } from './ui'

const props = defineProps({ items: { type: Array, default: () => [] }, activeScreen: { type: String, default: '' } })
const emit = defineEmits(['navigate'])
const businessIds = ['overview', ...WORKSPACE_MODULES.flatMap(module => module.screens)]
const systemItems = computed(() => props.items.filter(item => !businessIds.includes(item.id)))
const groups = computed(() => [
  { id: 'assistant', title: '', items: props.items.filter(item => item.id === 'chat') },
  { id: 'overview', title: '', items: props.items.filter(item => item.id === 'overview') },
  ...WORKSPACE_MODULES.map(module => ({ ...module,
    title: module.id === 'tasks' && !props.items.some(item => item.id === 'insights') ? '待办与费用' : module.title,
    items: props.items.filter(item => item.id !== 'chat' && module.screens.includes(item.id)) })),
  { id: 'system', title: systemItems.value.length > 1 ? '账号与系统管理' : '', items: systemItems.value },
].filter(group => group.items.length))
</script>

<template>
  <div class="workspace-navigation" :class="{ 'workspace-navigation--administration': systemItems.length > 1 }">
    <template v-for="group in groups" :key="group.id">
    <slot v-if="group.id === 'system'" name="inbox" />
    <section class="navigation-module" :data-module="group.id"
      :class="{ 'navigation-module--system': group.id === 'system', 'navigation-module--management': group.id === 'system' && group.title }"
      :aria-labelledby="group.title ? `workspace-nav-${group.id}` : undefined">
      <h2 v-if="group.title" :id="`workspace-nav-${group.id}`" class="navigation-module__title">{{ group.title }}</h2>
      <UiButton v-for="item in group.items" :key="item.id" variant="ghost" :class="['nav-item', { active: activeScreen === item.id }]"
        :data-testid="`nav-${item.id}`" :aria-current="activeScreen === item.id ? 'page' : undefined" :aria-label="item.label" @click="emit('navigate', item.id)">
        <svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path :d="item.icon" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" /></svg>
        <span class="nav-label">{{ item.label }}</span>
      </UiButton>
    </section>
    </template>
    <slot v-if="!systemItems.length" name="inbox" />
  </div>
</template>

<style scoped>
.nav-item { justify-content: flex-start; width: 100%; }
.nav-item :deep(.ui-button__label) { display: contents; }
.nav-icon { flex: none; }
@media (max-width: 760px) {
  .nav-item { width: auto; }
}
</style>
