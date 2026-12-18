<script setup>
import RecordFinder from './ui/RecordFinder.vue'
import { computed, ref } from 'vue'
import { http, errorDetail } from '../lib/http'
import { UiButton, UiErrorState, UiField, UiLoadingState, UiSelect } from './ui'

const path = '/admin/retrieval-config'
const config = ref(null)
const reading = ref(false)
const writing = ref(false)
const error = ref('')
const receipt = ref('')
const draft = ref('')
const target = ref('')
const sourceLabel = { default: '系统默认', environment: '安装时设置', publish: '修改范围', rollback: '恢复旧设置' }
const formatDate = value => new Date(value).toLocaleString('zh-CN', { hour12: false })
const targets = computed(() => [
  ...((config.value?.history || [])
    .filter(row => row.revision !== config.value.active.revision)
    .map(row => ({ value: String(row.revision), label: `第 ${row.revision} 版 · ${row.value} 条资料` }))),
  ...(config.value?.active.revision ? [{ value: '0', label: '恢复最初的设置' }] : []),
])
const validDraft = computed(() => {
  const number = Number(draft.value)
  return config.value && Number.isInteger(number)
    && number >= config.value.min && number <= config.value.max
    && number !== config.value.active.value
})

async function readConfig() {
  if (reading.value) return
  reading.value = true
  error.value = ''
  config.value = null
  try {
    const { data } = await http.get(path)
    if (!data?.active || !Array.isArray(data.history)) throw new Error('配置记录不完整')
    config.value = data
    draft.value = String(data.active.value)
    target.value = ''
  } catch (err) {
    error.value = errorDetail(err, '暂时无法读取搜索范围')
  } finally {
    reading.value = false
  }
}

async function save(action) {
  if (!config.value || reading.value || writing.value) return
  if (action === 'publish' ? !validDraft.value : target.value === '') return
  const body = {
    expected_revision: config.value.active.revision,
    ...(action === 'publish' ? { value: Number(draft.value) } : { target_revision: Number(target.value) }),
  }
  writing.value = true
  try {
    const { data } = await http.post(`${path}/${action}`, body)
    receipt.value = `已保存。新搜索会先比较 ${data.value} 条资料。`
    await readConfig()
  } catch (err) {
    receipt.value = ''
    if (err?.response?.status === 409) {
      await readConfig()
      error.value = '配置已被更新。请核对最新值后重新提交。'
    } else {
      error.value = errorDetail(err, '修改没有生效')
    }
  } finally {
    writing.value = false
  }
}

function opened(event) {
  if (event.target.open && !config.value && !reading.value) void readConfig()
}
function describeRevision(row) {
  return { id: row.revision, label: '第 ' + row.revision + ' 版 · ' + row.actor, category: sourceLabel[row.action],
    detail: [row.previous_value + ' → ' + row.value, formatDate(row.created_at)].join(' · ') }
}
</script>

<template>
  <details open class="panel-card accounts-workspace__retrieval" data-testid="retrieval-config" @toggle="opened">
    <summary>资料搜索范围</summary>
    <p>助手回答前会先从可见资料中挑选相关内容。范围越大，搜索可能越慢。修改会影响全公司的新搜索。</p>
    <UiLoadingState v-if="reading" label="正在读取当前配置" />
    <UiErrorState v-if="error" title="资料搜索范围" :description="error" :retryable="!config" @retry="readConfig" />
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <template v-if="config">
      <p data-testid="active-retrieval-config">
        目前先比较 <strong>{{ config.active.value }} 条资料</strong>，允许设置 {{ config.min }} 至 {{ config.max }} 条。
      </p>
      <form class="config-actions" @submit.prevent="save('publish')">
        <UiField v-model="draft" type="number" label="先比较多少条资料" :min="config.min" :max="config.max" required />
        <span v-if="validDraft">{{ config.active.value }} → {{ draft }}</span>
        <UiButton type="submit" label="保存修改" variant="primary" :loading="writing" :disabled="!validDraft" />
      </form>
      <form v-if="targets.length" class="config-actions" @submit.prevent="save('rollback')">
        <UiSelect searchable v-model="target" label="恢复以前的设置" :options="targets" />
        <UiButton type="submit" label="恢复设置" :loading="writing" :disabled="target === ''" />
      </form>
      <h3 v-if="config.history.length">修改记录</h3>
      <RecordFinder v-if="config.history.length" v-slot="{ rows }" :items="config.history" :describe="describeRevision"
        chronological label="查找设置修改记录" placeholder="版本、修改人或日期">
      <ul>
        <li v-for="row in rows" :key="row.revision">
          <strong>第 {{ row.revision }} 版 · {{ sourceLabel[row.action] }}</strong> {{ row.previous_value }} → {{ row.value }} 条
          <span>{{ row.actor }} · {{ formatDate(row.created_at) }}</span>
        </li>
      </ul>
      </RecordFinder>
    </template>
  </details>
</template>

<style scoped>
.accounts-workspace__retrieval { line-height: 1.65; }
.accounts-workspace__retrieval ul { padding: 0; list-style: none; }
.accounts-workspace__retrieval li { display: flex; gap: .5rem; flex-wrap: wrap; border-top: 1px solid var(--line,#dbe3f0); padding: .85rem 0; }
.accounts-workspace__retrieval li span { color: var(--text-2); font-size: .875rem; overflow-wrap: anywhere; }
.accounts-workspace__retrieval h3 { margin-top: 2rem; font-size: 1rem; }
.config-actions > :first-child { flex: 1 1 16rem; min-width: 0; max-width: 26rem; }

.config-actions {
  display: flex;
  align-items: end;
  flex-wrap: wrap;
  gap: var(--s-3);
  margin-block: var(--s-3);
}
</style>
