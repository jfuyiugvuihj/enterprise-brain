<script setup>
import { computed } from 'vue'
import { description, regionStyle, useArtifactNumbers } from '../lib/artifact-numbers'
import NumberSource from './NumberSource.vue'
import { UiButton } from './ui'

const props = defineProps({ src: String, artifactId: String, caption: String, large: Boolean, rotate: Number })
const emit = defineEmits(['enlarge'])
const { marks, selected, current, active, state, open, close, retry } = useArtifactNumbers(computed(() => props.artifactId))
</script>

<template>
  <div class="source-chart" :class="{large, sideways: large && rotate % 180 === 90}">
    <div class="plot-frame">
      <div class="plot" :style="{transform: 'rotate(' + (rotate || 0) + 'deg)'}">
        <img :src="src" :alt="caption || '图表'" :class="large ? 'preview-img' : 'chart-img'" @click="emit('enlarge')"/>
        <button v-for="(mark,i) in marks" :key="i" type="button" class="plot-hit"
          :class="[mark.shape,{picked: i===selected}]" :style="regionStyle(mark)" :aria-label="description(mark)"
          :title="description(mark)" @click.stop="open(mark,$event)" />
      </div>
    </div>
    <div v-if="state==='ready'" class="bar-info">
      <small>{{ current?.shape === 'pie' ? '点击扇区查看明细，以下占比按原数计算' : '点击图中数据查看来源' }}</small>
      <select v-model="selected" aria-label="选择图中数据">
        <option v-for="(mark,i) in marks" :key="i" :value="i">{{ description(mark) }}</option>
      </select>
      <UiButton size="sm" variant="primary" @click.stop="open(current,$event)">查看明细</UiButton>
    </div>
    <div v-else-if="artifactId" class="note" role="status">
      {{ state==='loading' ? '正在核对图中数据…' : state==='error' ? '暂时无法核对来源。' : '这张图没有可核对的原始记录。' }}
      <UiButton v-if="state==='error'" size="sm" @click.stop="retry">重新查看</UiButton>
    </div>
    <NumberSource v-if="active" :target="active" @close="close"/>
  </div>
</template>

<style scoped>
.source-chart { width: 100%; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 10px; color: var(--ink); }
.plot { width: fit-content; max-width: 100%; position: relative; flex: none; }
.plot img { display: block; max-width: 100%; max-height: 360px; width: auto; height: auto; border-radius: 6px; }
.large .plot img { max-height: 63dvh; }
.source-chart.large { container-type: inline-size; flex: none; padding: 0 10px 10px; box-sizing: border-box; }
.plot-frame { display: flex; justify-content: center; align-items: center; width: 100%; }
.sideways .plot-frame { width: min(100cqi, 63dvh); aspect-ratio: 1; }
.sideways .plot img { max-height: min(100cqi, 63dvh); }
.plot-hit { position: absolute; border: none; padding: 0; background: transparent; cursor: pointer; min-height: 5px; }
.plot-hit.line { width: 20px; height: 20px; transform: translate(-50%, -50%); border-radius: 50%; }
.plot-hit.line::before { content:''; display: block; margin: auto; width: 8px; height: 8px; border-radius: 50%; background: white; border: 2px solid #2563eb; }
.plot-hit.line:is(:hover,:focus-visible,.picked)::before { background: #2458e8; box-shadow: 0 0 0 4px #2563eb38; }
.plot-hit:not(.line):is(:hover,:focus-visible,.picked) { background: #15284e3b; box-shadow: inset 0 0 0 2px #2458e8; }
.note,.bar-info { display: flex; width: 100%; box-sizing: border-box; align-items: center; flex-wrap: wrap; background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; padding: 8px 10px; font-size: 13px; gap: 8px; }
.bar-info small { font-size: 13px; font-weight: 600; }
.bar-info select { color: var(--ink); background: var(--surface-1); border: 1px solid var(--line); border-radius: 7px; min-width: 0; max-width: 100%; padding: 5px; flex: 1 1 170px; min-height: 36px; font: inherit; }
@media(max-width:600px) {
  .bar-info small { flex-basis: 100%; }
  .bar-info select { flex-basis: 96px; min-height: 42px; }
  .plot-hit.line { width: 16px; }
}
</style>
