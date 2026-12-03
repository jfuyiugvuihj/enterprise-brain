<script setup>
import { computed, ref, shallowRef, watch } from 'vue'
import { errorDetail, http } from '../lib/http'
import { UiButton } from './ui'

const props = defineProps({ files: { type: Array, required: true } })

const opened = ref(false)
const salesFilename = ref('')
const costFilename = ref('')
const startDate = ref('')
const endDate = ref('')
const costBasisConfirmed = ref(false)
const busy = ref(false)
const result = shallowRef(null)
const error = ref('')

const files = computed(() => props.files.filter(file => file.version_id))
const sales = computed(() => files.value.find(file => file.filename === salesFilename.value))
const cost = computed(() => files.value.find(file => file.filename === costFilename.value))
const query = computed(() => sales.value && cost.value && sales.value.filename !== cost.value.filename
  && startDate.value && endDate.value && startDate.value <= endDate.value && costBasisConfirmed.value ? {
    sales: { filename: sales.value.filename, version_id: sales.value.version_id },
    cost: { filename: cost.value.filename, version_id: cost.value.version_id },
    start_date: startDate.value,
    end_date: endDate.value,
    cost_basis_confirmed: true,
  } : null)
const queryKey = computed(() => JSON.stringify(query.value))

const issueLabels = {
  missing_sales: '缺少同期销售记录',
  invalid_sales: '请核对净销售额',
  missing_cost: '请补充同期销售成本',
  duplicate_cost: '有多条成本记录，请核对后汇总为一条',
  invalid_cost: '请核对销售成本金额',
  refund_period_unknown: '请核对退款的原销售日期及冲回期间',
}

watch(queryKey, () => {
  result.value = null
  error.value = ''
})

async function calculate() {
  if (busy.value || !query.value) return
  const submittedKey = queryKey.value
  busy.value = true
  error.value = ''
  result.value = null
  try {
    const response = await http.post('/data-files/gross-margin', query.value)
    if (queryKey.value === submittedKey) result.value = response.data
  } catch (err) {
    if (queryKey.value === submittedKey) error.value = errorDetail(err, '未能核算毛利，请核对资料后重试。')
  } finally {
    busy.value = false
  }
}

function displayMoney(value) {
  if (value == null) return '待核对'
  return value.replace(/\B(?=(\d{3})+\.)/g, ',')
}
</script>

<template>
  <section class="margin-panel" data-testid="gross-margin-panel">
    <UiButton
      variant="secondary"
      label="核算商品毛利"
      data-testid="gross-margin-toggle"
      :aria-expanded="opened"
      aria-controls="gross-margin-content"
      @click="opened = !opened"
    />
    <div v-if="opened" id="gross-margin-content">
      <p v-if="files.length < 2" role="status">请先准备两份可访问的经营数据，一份销售表和一份成本表。</p>
      <form v-else @submit.prevent="calculate">
        <fieldset :disabled="busy">
          <legend>选择资料和核算期间</legend>
          <label>
            <span>销售表</span>
            <select v-model="salesFilename" data-testid="gross-margin-sales" required>
              <option value="" disabled>请选择销售表</option>
              <option v-for="file in files" :key="file.filename" :value="file.filename" :disabled="file.filename === costFilename">
                {{ file.filename }}
              </option>
            </select>
          </label>
          <label>
            <span>成本表</span>
            <select v-model="costFilename" data-testid="gross-margin-cost" required>
              <option value="" disabled>请选择成本表</option>
              <option v-for="file in files" :key="file.filename" :value="file.filename" :disabled="file.filename === salesFilename">
                {{ file.filename }}
              </option>
            </select>
          </label>
          <label>
            <span>开始日期</span>
            <input v-model="startDate" type="date" :max="endDate || undefined" data-testid="gross-margin-start" required />
          </label>
          <label>
            <span>结束日期</span>
            <input v-model="endDate" type="date" :min="startDate || undefined" data-testid="gross-margin-end" required />
          </label>
          <label class="cost-basis">
            <input v-model="costBasisConfirmed" type="checkbox" data-testid="gross-margin-confirm" required />
            <span>成本表是同期已结转的商品销售成本，已处理退款冲回。</span>
          </label>
        </fieldset>
        <details>
          <summary>查看表格要求</summary>
          <p>两份表使用完整的发生日期和文本格式的商品编码。销售表填写净销售额（元），退款用负数并填写原销售日期。成本表填写销售成本（元），每个商品在所选期间只保留一条成本记录。</p>
          <p>使用 CSV 或 XLSX 的第一张工作表。金额统一为人民币元。</p>
        </details>
        <UiButton type="submit" variant="primary" label="开始核算" :disabled="!query || busy" :loading="busy" data-testid="gross-margin-submit" />
      </form>
      <p v-if="error" role="alert" data-testid="gross-margin-error">{{ error }}</p>
      <section v-if="result" class="margin-result" data-testid="gross-margin-result" aria-live="polite">
        <h4>商品毛利</h4>
        <p>{{ result.period.start_date }} 至 {{ result.period.end_date }} · 人民币元 · 当前账号可见记录</p>
        <p v-if="result.gross_profit !== null">毛利合计 <strong>{{ displayMoney(result.gross_profit) }}</strong> 元</p>
        <p v-else>{{ result.products.length ? '部分商品仍需核对，明细仅显示可以确认的毛利。' : '所选期间没有可用于核算的商品记录。' }}</p>
        <div v-if="result.products.length" class="margin-detail">
          <table role="table">
            <thead><tr><th>商品编码</th><th>净销售额</th><th>成本</th><th>毛利</th><th>核对事项</th></tr></thead>
            <tbody>
              <tr v-for="row in result.products" :key="row.product">
                <td data-label="商品编码">{{ row.product }}</td>
                <td data-label="净销售额">{{ displayMoney(row.sales) }}</td>
                <td data-label="成本">{{ displayMoney(row.cost) }}</td>
                <td data-label="毛利">{{ displayMoney(row.gross_profit) }}</td>
                <td data-label="核对事项">{{ row.issues.map(issue => issueLabels[issue]).join('、') || '已核算' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <details>
          <summary>查看数据来源和计算记录</summary>
          <ul>
            <li v-for="source in result.sources" :key="source.kind">
              {{ source.kind === 'sales' ? '销售表' : '成本表' }} {{ source.filename }} · {{ source.version_id }}
            </li>
          </ul>
          <p>{{ result.formula }} · 记录 {{ result.calculation_run_id }}</p>
        </details>
      </section>
    </div>
  </section>
</template>

<style scoped>
.margin-panel {
  margin-block: 1rem;
}
.margin-panel fieldset {
  border: 0;
  padding: 0;
  margin: .8rem 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr));
  gap: .75rem;
}
.margin-panel label {
  min-width: 0;
  display: grid;
  gap: .25rem;
}
.margin-panel :is(select, input[type=date]) {
  width: 100%;
  min-width: 0;
  min-height: 2.5rem;
  padding: .25rem;
  border: 1px solid var(--border, #bcc7d6);
  border-radius: .375rem;
  font: inherit;
  color: inherit;
}
.margin-panel .cost-basis {
  grid-column: 1 / -1;
  display: flex;
  align-items: start;
  gap: .5rem;
}
.margin-panel details {
  margin-block: .5rem;
}
.margin-result {
  margin-block-start: .75rem;
  overflow-wrap: anywhere;
}
.margin-detail {
  max-width: 100%;
  overflow-x: auto;
}
.margin-detail table {
  width: 100%;
  border-collapse: collapse;
  min-width: 30rem;
}
.margin-detail :is(th, td) {
  text-align: start;
  padding: .375rem;
  border-bottom: 1px solid var(--border, #bcc7d6);
}
@media (max-width: 620px) {
  .margin-detail table {
    display: block;
    min-width: 0;
  }
  .margin-detail thead {
    position: absolute;
    clip-path: inset(50%);
  }
  .margin-detail tbody {
    display: grid;
    gap: .75rem;
  }
  .margin-detail tr {
    display: block;
    border: 1px solid var(--line);
    border-radius: var(--radius-sm);
  }
  .margin-detail td {
    display: grid;
    grid-template-columns: 5em minmax(0, 1fr);
    gap: .5rem;
  }
  .margin-detail td:last-child { border: 0; }
  .margin-detail td::before {
    content: attr(data-label);
    font-weight: 600;
  }
}
</style>
