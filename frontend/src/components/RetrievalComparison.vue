<script setup>
import { ref } from 'vue'
import { errorDetail, http } from '../lib/http'
import { UiButton, UiErrorState, UiField } from './ui'

const query = ref('')
const first = ref('3')
const second = ref('8')
const busy = ref(false)
const error = ref('')
const result = ref(null)
const body = ['query', 'authorized_recall', 'permission_filter', 'fusion', 'reranked']
const stageName = {
  query: '查询准备', authorized_recall: '授权范围内的召回', permission_filter: '权限复核',
  fusion: '合并候选', reranked: '最终排序',
}
const score = value => typeof value === 'number' ? value.toFixed(4) : '未记录'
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
    error.value = errorDetail(err, '检索对照未完成')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="panel-card" data-testid="retrieval-comparison">
    <h3>检索对照</h3>
    <p class="demo-note">在当前账号的同一次检索中比较两个返回条数。所用候选和排序相同。</p>
    <form class="retrieval-form" @submit.prevent="compare">
      <UiField v-model="query" label="问题" maxlength="500" required :disabled="busy" />
      <UiField v-model="first" label="A 组返回条数" type="number" min="1" max="20" required :disabled="busy" />
      <UiField v-model="second" label="B 组返回条数" type="number" min="1" max="20" required :disabled="busy" />
      <UiButton type="submit" label="运行对照" :loading="busy" />
    </form>
    <UiErrorState v-if="error" title="检索对照未完成" :description="error" dense />
    <div v-if="result" data-testid="retrieval-comparison-result">
      <p>调试运行 · 总耗时 {{ result.duration_ms }} 毫秒</p>
      <p v-if="result.retrieval_config">
        候选宽度 {{ result.retrieval_config.value }} · 配置修订 {{ result.retrieval_config.revision }}
        <span v-if="result.retrieval_config.source === 'environment_fallback'"> · 配置记录暂不可读，使用部署值</span>
      </p>
      <ul>
        <li v-for="stage in result.stages.filter(row => body.includes(row.name))" :key="stage.name">
          {{ stageName[stage.name] }} · {{ stage.candidate_count ?? '未记录' }} 条
          · {{ stage.duration_ms == null ? '耗时未记录' : stage.duration_ms + ' 毫秒' }}
          <span v-if="stage.name === 'authorized_recall' && stage.semantic != null">
            · 语义 {{ stage.semantic }} · 关键词 {{ stage.keyword }}
            <span v-if="stage.failed_branches"> · {{ stage.failed_branches }} 路未完成</span>
          </span>
          <span v-if="stage.mode === 'rrf'"> · 重排不可用，沿用融合排序</span>
        </li>
      </ul>
      <div class="retrieval-results">
        <section v-for="(variant, index) in result.comparison.variants" :key="index">
          <h4>{{ index === 0 ? 'A' : 'B' }} 组 · 请求 {{ variant.top_k }} 条，返回 {{ variant.returned }} 条</h4>
          <p v-if="!variant.returned">没有可见结果。</p>
          <ol v-else>
            <li v-for="(hit, hitIndex) in result.results.slice(0, variant.returned)" :key="hitIndex">
              <strong>{{ hit.source }}</strong>
              <p>{{ sourceLocation(hit) }} · 分数 {{ score(hit.score) }}</p>
              <p v-if="hit.index_version_id">索引版本 {{ hit.index_version_id }}</p>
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
