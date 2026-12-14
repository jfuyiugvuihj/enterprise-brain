<script setup>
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
const sourceLabel = { default: '部署默认值', environment: '部署环境变量', publish: '已发布', rollback: '回滚发布' }
const targets = computed(() => [
  ...((config.value?.history || [])
    .filter(row => row.revision !== config.value.active.revision)
    .map(row => ({ value: String(row.revision), label: `修订 ${row.revision} · ${row.value}` }))),
  ...(config.value?.active.revision ? [{ value: '0', label: '恢复首次发布前的值' }] : []),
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
    error.value = errorDetail(err, '检索配置暂时无法读取')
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
    receipt.value = `已生效，修订 ${data.revision}，当前值 ${data.value}。`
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
</script>

<template>
  <details class="panel-card" data-testid="retrieval-config" @toggle="opened">
    <summary>资料搜索范围</summary>
    <p>设置系统每次搜索时先比较多少条相关资料。保存后，新搜索会使用修改后的范围。</p>
    <UiLoadingState v-if="reading" label="正在读取当前配置" />
    <UiErrorState v-if="error" title="检索配置" :description="error" :retryable="!config" @retry="readConfig" />
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <template v-if="config">
      <p data-testid="active-retrieval-config">
        当前 {{ config.active.value }} · {{ sourceLabel[config.active.source] }} · 修订 {{ config.active.revision }}
      </p>
      <form class="config-actions" @submit.prevent="save('publish')">
        <UiField v-model="draft" type="number" label="先比较多少条资料" :min="config.min" :max="config.max" required />
        <span v-if="validDraft">{{ config.active.value }} → {{ draft }}</span>
        <UiButton type="submit" label="发布修改" :loading="writing" :disabled="!validDraft" />
      </form>
      <form v-if="targets.length" class="config-actions" @submit.prevent="save('rollback')">
        <UiSelect v-model="target" label="回滚目标" :options="targets" />
        <UiButton type="submit" label="发布回滚" :loading="writing" :disabled="target === ''" />
      </form>
      <ul v-if="config.history.length">
        <li v-for="row in config.history" :key="row.revision">
          修订 {{ row.revision }} · {{ sourceLabel[row.action] }} · {{ row.previous_value }} → {{ row.value }}
          · {{ row.actor }} · {{ row.created_at }}
        </li>
      </ul>
    </template>
  </details>
</template>

<style scoped>
.config-actions {
  display: flex;
  align-items: end;
  flex-wrap: wrap;
  gap: var(--s-3);
  margin-block: var(--s-3);
}
</style>
