<script setup>
import { useRouter } from 'vue-router'
import { UiButton } from './ui'
import { WORKSPACE_MODULES } from '../lib/workspace-modules'

const router = useRouter()
</script>

<template>
  <section class="workspace-module-grid" aria-label="业务模块" data-testid="workspace-modules">
    <article v-for="module in WORKSPACE_MODULES" :key="module.id" class="workspace-module-card">
      <h3>{{ module.title }}</h3>
      <p>{{ module.description }}</p>
      <UiButton variant="secondary" size="sm" :data-testid="`module-start-${module.id}`" @click="router.push({ name: module.start })">{{ module.action }}</UiButton>
    </article>
  </section>
</template>
