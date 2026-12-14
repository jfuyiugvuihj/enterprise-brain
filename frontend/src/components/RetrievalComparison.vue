<script setup>
import { ref } from 'vue'
import { http, isPermissionDenied } from '../lib/http'
import { UiButton, UiErrorState, UiField } from './ui'

const query = ref('')
const first = ref('3')
const second = ref('8')
const busy = ref(false)
const error = ref('')
const result = ref(null)
const sourceLocation = hit => {
  const loc = hit.locator || {}
  if (loc.page) return `第 ${loc.page} 页`
  if (loc.paragraph) return loc.paragraph_end ? `第 ${loc.paragraph}–${loc.paragraph_end} 段` : `第 ${loc.paragraph} 段`
  if (loc.line) return loc.line_end ? `第 ${loc.line}–${loc.line_end} 行` : `第 ${loc.line} 行`
  return '原文位置未记录'
}

async function compare() {
  if (!query.value.trim() || busy.value) return
  busy.value = true
  error.value = ''
  result.value = null
  try {
    const { data } = await http.post('/retrieval/debug', {
      query: query.value.trim(), top_k: Number(first.value), compare_top_k: Number(second.value),
    }, { timeout: 120_000 })
    if (!Array.isArray(data?.comparison?.variants) || !Array.isArray(data.results)) {
      throw new Error('检索没有返回可比较的结果')
    }
    result.value = data
  } catch (err) {
    error.value = isPermissionDenied(err) ? '当前账号没有查看权限。' : '请稍后再试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="panel-card" data-testid="retrieval-comparison">
    <h3>比较两组查找结果</h3>
    <p class="demo-note">输入同一个问题，比较多看几条时会找到哪些资料。</p>
    <form class="retrieval-form" @submit.prevent="compare">
      <UiField v-model="query" label="问题" maxlength="500" required :disabled="busy" />
      <UiField v-model="first" label="第一组看几条" type="number" min="1" max="20" required :disabled="busy" />
      <UiField v-model="second" label="第二组看几条" type="number" min="1" max="20" required :disabled="busy" />
      <UiButton type="submit" label="比较资料" :loading="busy" />
    </form>
    <UiErrorState v-if="error" title="未能比较资料" :description="error" dense />
    <div v-if="result" data-testid="retrieval-comparison-result">
      <div class="retrieval-results">
        <section v-for="(variant, index) in result.comparison.variants" :key="index">
          <h4>{{ index === 0 ? '第一组' : '第二组' }} · 最多看 {{ variant.top_k }} 条，找到 {{ variant.returned }} 条</h4>
          <p v-if="!variant.returned">没有找到可以查看的资料。</p>
          <ol v-else>
            <li v-for="(hit, hitIndex) in result.results.slice(0, variant.returned)" :key="hitIndex">
              <strong>{{ hit.source }}</strong>
              <p>{{ sourceLocation(hit) }}</p>
              <p v-if="hit.excerpt">{{ hit.excerpt }}</p>
            </li>
          </ol>
        </section>
      </div>
    </div>
  </section>
</template>

<style scoped>
.retrieval-form {
  display: flex;
  align-items: end;
  flex-wrap: wrap;
  gap: var(--s-3);
}

.retrieval-results {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 17rem), 1fr));
  gap: var(--s-4);
  overflow-wrap: anywhere;
}
</style>
