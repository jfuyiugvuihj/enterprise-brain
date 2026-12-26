<script setup>
import { UiButton } from './ui'
import NumberSource from './NumberSource.vue'
import { description, regionStyle, useArtifactNumbers } from '../lib/artifact-numbers'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

const props = defineProps({
  src: { type: String, required: true },
  artifactId: String,
  initialPage: { type: Number, default: null },
})
const root = ref(null)
const { marks, selected, current: claim, active, state, open, close, retry } = useArtifactNumbers(computed(() => props.artifactId))
const onPage = computed(() => {
  const byPage = new Map()
  for (const [index, mark] of marks.value.entries()) {
    if (!byPage.has(mark.page)) byPage.set(mark.page, [])
    byPage.get(mark.page).push({mark, index})
  }
  return byPage
})
function reveal() {
  nextTick(() => root.value?.querySelector('.pdf-hit.chosen')?.scrollIntoView({block:'center', inline:'center'}))
}
let scrollFrame
function followPage() {
  if (scrollFrame || loading.value || !marks.value.length) return
  scrollFrame = requestAnimationFrame(() => {
    scrollFrame = null
    const view = root.value
    if (!view || !marks.value.length || active.value) return
    const bounds = view.getBoundingClientRect()
    const visible = rect => rect.bottom > bounds.top && rect.top < bounds.bottom
    const chosen = view.querySelector('.pdf-hit.chosen')
    if (chosen && visible(chosen.getBoundingClientRect())) return
    const center = (bounds.top + bounds.bottom) / 2
    let distance = Infinity
    for (const paper of view.querySelectorAll('.paper')) {
      if (!visible(paper.getBoundingClientRect())) continue
      for (const hit of paper.querySelectorAll('.pdf-hit')) {
        const rect = hit.getBoundingClientRect()
        const gap = Math.abs(center - (rect.top + rect.bottom) / 2)
        if (visible(rect) && gap < distance) {
          distance = gap
          selected.value = Number(hit.dataset.index)
        }
      }
    }
  })
}
watch([marks, () => loading.value], () => nextTick(followPage))
const pages = ref([])
const error = ref('')
const loading = ref(true)
const zoom = ref(1)
const hasInitialPage = computed(() => Number.isSafeInteger(props.initialPage) && props.initialPage > 0)
const initialPageAvailable = computed(() => hasInitialPage.value && props.initialPage <= pages.value.length)
let documentHandle = null
let observer = null
let loadGeneration = 0
let renderGeneration = 0
let renderedWidth = 0
let renderTail = Promise.resolve()

async function renderPages(current) {
  if (!documentHandle || !root.value) return
  const handle = documentHandle
  const fitWidth = Math.max(1, root.value.clientWidth - 16)
  const width = fitWidth * zoom.value
  renderedWidth = fitWidth
  const ratio = Math.min(window.devicePixelRatio || 1, 2)
  for (let number = 1; number <= handle.numPages; number += 1) {
    if (current !== renderGeneration || handle !== documentHandle) return
    const page = await handle.getPage(number)
    if (current !== renderGeneration || handle !== documentHandle) return
    const canvas = root.value?.querySelector(`[data-pdf-page="${number}"]`)
    if (!canvas) return
    const base = page.getViewport({ scale: 1 })
    const viewport = page.getViewport({ scale: width / base.width })
    canvas.width = Math.ceil(viewport.width * ratio)
    canvas.height = Math.ceil(viewport.height * ratio)
    canvas.style.width = `${Math.ceil(viewport.width)}px`
    canvas.style.height = `${Math.ceil(viewport.height)}px`
    const context = canvas.getContext('2d')
    await page.render({ canvasContext: context, viewport, transform: [ratio, 0, 0, ratio, 0, 0] }).promise
  }
}

function draw() {
  const current = ++renderGeneration
  const task = renderTail.catch(() => {}).then(() => renderPages(current))
  renderTail = task.catch(() => {})
  return task
}

function drawSafely() {
  const task = draw()
  const current = renderGeneration
  task.catch(() => {
    if (current === renderGeneration) error.value = '页面缩放失败，请重新打开。'
  })
}

function changeZoom(delta) {
  zoom.value = Math.min(3, Math.max(1, Math.round((zoom.value + delta) * 100) / 100))
  drawSafely()
}

function fitWidth() {
  zoom.value = 1
  if (root.value) root.value.scrollLeft = 0
  drawSafely()
}

function scrollToInitialPage() {
  const scrollport = root.value
  if (!scrollport || !initialPageAvailable.value) return
  const canvas = scrollport.querySelector(`[data-pdf-page="${props.initialPage}"]`)
  if (!canvas) return
  scrollport.scrollTop += canvas.getBoundingClientRect().top
    - scrollport.getBoundingClientRect().top - scrollport.clientTop
}

async function load() {
  const current = ++loadGeneration
  renderGeneration += 1
  zoom.value = 1
  if (root.value) {
    root.value.scrollLeft = 0
    root.value.scrollTop = 0
  }
  pages.value = []
  loading.value = true
  error.value = ''
  await renderTail.catch(() => {})
  if (current !== loadGeneration) return
  if (documentHandle) { await documentHandle.destroy(); documentHandle = null }
  if (current !== loadGeneration || !props.src) return
  try {
    const response = await fetch(props.src)
    if (!response.ok) throw new Error('文件读取失败')
    const data = new Uint8Array(await response.arrayBuffer())
    const handle = await pdfjs.getDocument({ data }).promise
    if (current !== loadGeneration) { await handle.destroy(); return }
    documentHandle = handle
    pages.value = Array.from({ length: handle.numPages }, (_, index) => index + 1)
    await nextTick()
    await draw()
    if (current !== loadGeneration) return
    loading.value = false
    await nextTick()
    if (current === loadGeneration) scrollToInitialPage()
  } catch (cause) {
    if (current === loadGeneration) {
      error.value = cause?.message || 'PDF 无法预览，请尝试下载。'
      loading.value = false
    }
  }
}

watch(() => props.src, load)
onMounted(() => {
  observer = new ResizeObserver(() => {
    const width = (root.value?.clientWidth || 0) - 16
    if (!loading.value && documentHandle && Math.abs(width - renderedWidth) > 8) drawSafely()
  })
  if (root.value) observer.observe(root.value)
  load()
})
onBeforeUnmount(() => {
  cancelAnimationFrame(scrollFrame)
  loadGeneration += 1
  renderGeneration += 1
  observer?.disconnect()
  renderTail.then(() => documentHandle?.destroy()).catch(() => {})
})
</script>

<template>
  <div class="pdf-pages" :class="{ 'is-zoomed': zoom > 1 }" data-testid="pdf-pages">
    <div class="pdf-toolbar" role="toolbar" aria-label="PDF 缩放">
      <UiButton custom-layout type="button" aria-label="缩小" :disabled="zoom <= 1" @click="changeZoom(-0.25)">缩小</UiButton>
      <span class="pdf-zoom-level" aria-live="polite">{{ Math.round(zoom * 100) }}%</span>
      <UiButton custom-layout type="button" aria-label="放大" :disabled="zoom >= 3" @click="changeZoom(0.25)">放大</UiButton>
      <UiButton custom-layout type="button" aria-label="适合宽度" @click="fitWidth">适合宽度</UiButton>
      <span v-if="hasInitialPage && !loading && !error" class="pdf-zoom-level" role="status">
        {{ initialPageAvailable ? `引用位置：第 ${initialPage} 页` : '无法定位引用页，已打开原文件。' }}
      </span>
    </div>
    <div v-if="artifactId && !loading && !error" class="claims">
      <template v-if="state==='ready'">
        <span>{{ claim?.target?.kind === 'amount_check' ? '点蓝色单号核对原表' : '点蓝色数字查看来源' }}</span>
        <select v-model="selected" aria-label="选择报告数字" @change="reveal">
          <option v-for="(mark,i) in marks" :key="i" :value="i">{{ description(mark) }}</option>
        </select>
        <UiButton variant="primary" size="sm" @click="open(claim,$event)">查看明细</UiButton>
      </template>
      <span v-else-if="state==='loading'" role="status">正在核对报告中的数字…</span>
      <template v-else-if="state==='error'"><span>暂时无法核对来源。</span><UiButton size="sm" @click="retry">重新查看</UiButton></template>
      <span v-else>本报告暂不支持点击数字定位。请在成果列表查看计算依据或原始资料。</span>
    </div>
    <div ref="root" class="pdf-sheet-scroll" data-testid="pdf-sheet-scroll" @scroll.passive="followPage">
      <p v-if="loading" role="status">正在打开 PDF…</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <div v-for="number in pages" :key="number" class="paper">
        <canvas :data-pdf-page="number" :aria-label="`PDF 第 ${number} 页`"></canvas>
        <template v-if="!loading && !error">
          <button v-for="{mark, index} in onPage.get(number)" :key="index" type="button" class="pdf-hit" :data-index="index"
            :class="[mark.shape,{chosen:claim === mark}]" :style="regionStyle(mark)" :title="description(mark)"
            :aria-label="description(mark)" @click="open(mark,$event)" />
        </template>
      </div>
    </div>
    <NumberSource v-if="active" :target="active" @close="close"/>
  </div>
</template>

<style scoped>
.pdf-pages { display: flex; flex-direction: column; width: 100%; min-width: 0; overflow: hidden; background: var(--surface-3); }
.pdf-sheet-scroll { flex: 1; min-height: 0; overflow: auto; padding: 8px; touch-action: pan-x pan-y; }
.pdf-toolbar { flex: none; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 4px 8px; background: var(--surface-1); border-bottom: 1px solid var(--border-1); }
.pdf-toolbar button { min-width: 44px; min-height: 44px; padding: 0 8px; border: 1px solid var(--border-1); border-radius: 6px; background: var(--surface-1); color: var(--text-1); font: inherit; cursor: pointer; touch-action: manipulation; white-space: nowrap; }
.pdf-toolbar button:disabled { opacity: 0.5; cursor: default; }
.pdf-zoom-level { min-width: 42px; text-align: center; font-size: 13px; }
.paper { display: block; position: relative; width: fit-content; margin: 0 0 12px; max-width: 100%; }
.pdf-pages.is-zoomed .paper { max-width: none; }
.pdf-pages canvas { display: block; max-width: 100%; height: auto; margin: 0; background: white; box-shadow: var(--shadow-1); }
.claims { flex: none; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 6px 10px; background: var(--surface-2); border-top: 1px solid var(--line); color: var(--ink); font-size: 13px; }
.claims select { flex: 1; min-width: 0; background: var(--surface-1); color: var(--ink); border: 1px solid var(--line); border-radius: 7px; padding: 6px; font: inherit; min-height: 36px; }
.pdf-hit { box-sizing: border-box; position: absolute; background: #215cf413; border: none; padding: 0; cursor: pointer; }
.pdf-hit.number { border-bottom: 1px dashed #2458e8; }
.pdf-hit.line { width: 12px; height: 12px; border-radius: 50%; transform: translate(-50%,-50%); outline: 1px solid #2458e8; }
.pdf-hit:is(.chosen,:hover,:focus-visible) { outline: 2px solid #2458e8; border-radius: 3px; background: #2458e82a; }
@media(max-width: 600px) {
  .claims span { flex-basis: 100%; }
  .claims select { min-height: 40px; }
  .claims { gap: 4px; padding: 4px 7px; }
  .pdf-hit.line { width: 8px; height: 8px; }
}
.pdf-pages.is-zoomed canvas { max-width: none; }
.pdf-pages p { padding: 20px; color: var(--text-2); }
</style>
