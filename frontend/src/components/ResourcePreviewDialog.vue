<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { isPreviewable, type PreviewTarget } from './resourcePreview'

const props = defineProps<{ resource: PreviewTarget | null; context?: string; excerpt?: string }>()
const emit = defineEmits<{ close: [] }>()

const frameLoaded = ref(false)
const frameKey = ref(0)
const textChunks = ref<Array<{ locatorType: string; locatorValue: string; text: string }>>([])
const textLoading = ref(false)
const textError = ref('')
const dialogElement = ref<HTMLElement | null>(null)
const closeButton = ref<HTMLButtonElement | null>(null)
let previousFocus: HTMLElement | null = null
let textRequestId = 0

const mime = computed(() => props.resource?.mimeType ?? '')
const renderable = computed(() => isPreviewable(mime.value))
const previewUrl = computed(() => (props.resource ? `/api/v1/resources/${props.resource.id}/preview` : ''))
const downloadUrl = computed(() => (props.resource ? `/api/v1/resources/${props.resource.id}/download` : ''))
const formatLabel = computed(() => {
  if (mime.value === 'application/pdf') return 'PDF'
  if (mime.value === 'image/png') return 'PNG'
  if (mime.value === 'image/jpeg') return 'JPEG'
  if (mime.value === 'image/webp') return 'WebP'
  if (mime.value.includes('wordprocessingml')) return 'DOCX'
  if (mime.value.includes('presentationml')) return 'PPTX'
  const extension = props.resource?.title.split('.').pop()
  return extension ? extension.toUpperCase() : '文件'
})

function restoreFocus() {
  previousFocus?.focus()
  previousFocus = null
}
function close() {
  document.body.classList.remove('mh-preview-open')
  restoreFocus()
  emit('close')
}
function locatorLabel(chunk: { locatorType: string; locatorValue: string }) {
  if (chunk.locatorType === 'page') return '第 ' + chunk.locatorValue + ' 页'
  if (chunk.locatorType === 'slide') return '第 ' + chunk.locatorValue + ' 张幻灯片'
  if (chunk.locatorType === 'table_row') return '表格行 ' + chunk.locatorValue
  return '段落 ' + chunk.locatorValue
}
async function loadTextPreview(id: number) {
  const requestId = ++textRequestId
  textLoading.value = true
  textError.value = ''
  textChunks.value = []
  try {
    const response = await fetch('/api/v1/resources/' + id + '/text', { credentials: 'include' })
    if (!response.ok) throw new Error('text preview unavailable')
    const payload = await response.json() as { chunks?: Array<{ locatorType: string; locatorValue: string; text: string }> }
    if (requestId !== textRequestId) return
    textChunks.value = payload.chunks || []
    if (!textChunks.value.length) textError.value = '这份资料暂时没有可预览的文本，请下载原文件查看。'
  } catch {
    if (requestId === textRequestId) textError.value = '文本预览加载失败，请下载原文件查看。'
  } finally {
    if (requestId === textRequestId) textLoading.value = false
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    close()
    return
  }
  if (event.key !== 'Tab' || !dialogElement.value) return
  const focusable = Array.from(dialogElement.value.querySelectorAll<HTMLElement>(
    'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
  ))
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

watch(() => props.resource, (resource) => {
  document.body.classList.toggle('mh-preview-open', !!resource)
  if (resource) {
    previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    void nextTick(() => closeButton.value?.focus())
  } else {
    restoreFocus()
  }
  frameLoaded.value = false
  frameKey.value += 1
  textChunks.value = []
  textError.value = ''
  textLoading.value = false
  if (resource && !isPreviewable(resource.mimeType)) void loadTextPreview(resource.id)
}, { immediate: true })

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.classList.remove('mh-preview-open')
  restoreFocus()
})
</script>

<template>
  <Teleport to="body">
    <div v-if="resource" class="preview-backdrop" @click.self="close">
      <section ref="dialogElement" class="preview-dialog" role="dialog" aria-modal="true" aria-labelledby="preview-dialog-title" :aria-label="`预览 ${resource.title}`">
        <header class="preview-head">
          <div class="preview-title">
            <span class="preview-format">{{ formatLabel }}</span>
            <div>
              <strong id="preview-dialog-title">{{ resource.title }}</strong>
              <small v-if="context" class="preview-context">引用位置：{{ context }}</small>
              <small v-if="renderable">{{ frameLoaded ? '浏览器内置阅读器已加载' : '正在加载预览…' }}</small>
              <small v-else-if="textLoading">正在加载文本预览…</small>
              <small v-else-if="textChunks.length">文本预览（由解析结果生成）</small>
              <small v-else>该格式暂不支持在线预览</small>
            </div>
          </div>
          <div class="preview-actions">
            <a :href="downloadUrl" class="preview-download">下载原文件</a>
            <button ref="closeButton" type="button" class="preview-close" aria-label="关闭预览" @click="close">✕</button>
          </div>
        </header>

        <div v-if="renderable" class="preview-body">
          <iframe
            :key="frameKey"
            :src="previewUrl"
            :title="`${resource.title} 预览`"
            @load="frameLoaded = true"
          />
        </div>
        <div v-else class="preview-doc">
          <div v-if="excerpt" class="preview-excerpt">
            <span>引用片段</span>
            <p>{{ excerpt }}</p>
          </div>
          <p v-if="textLoading" class="preview-text-state" role="status">正在加载文本预览…</p>
          <div v-else-if="textChunks.length" class="preview-text">
            <article v-for="(chunk, index) in textChunks" :key="index" class="preview-text-chunk">
              <span>{{ locatorLabel(chunk) }}</span>
              <p>{{ chunk.text }}</p>
            </article>
          </div>
          <div v-else class="preview-fallback">
            <p class="preview-fallback-mark" aria-hidden="true">{{ formatLabel }}</p>
            <h2>此类文件需要下载后查看</h2>
            <p>{{ textError || '浏览器无法直接渲染该文件，下载后可用本地 Office 或相应阅读器打开。' }}</p>
            <a :href="downloadUrl" class="preview-primary">下载 {{ formatLabel }} 文件</a>
          </div>
        </div>
        <footer class="preview-foot">
          <span v-if="renderable">预览由浏览器内置阅读器提供；若显示空白，请下载原文件查看。</span>
          <span v-else>文本预览来自已发布资料的解析结果，版式与图表请以原文件为准。</span>
          <a :href="downloadUrl">下载原文件</a>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.preview-backdrop{position:fixed;inset:0;z-index:120;display:flex;align-items:center;justify-content:center;padding:24px;background:rgb(9 15 35 / 62%);backdrop-filter:blur(3px)}
.preview-dialog{display:flex;flex-direction:column;width:min(1100px,100%);height:min(88vh,900px);background:var(--mh-surface,#fff);border-radius:var(--mh-radius-md,14px);box-shadow:0 30px 80px rgb(5 12 35 / 38%);overflow:hidden}
.preview-head{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:14px 18px;border-bottom:1px solid var(--mh-line,#e7eaf2);background:var(--mh-surface,#fff)}
.preview-title{display:flex;align-items:center;gap:12px;min-width:0}
.preview-title div{min-width:0}
.preview-title strong{display:block;font-size:14px;color:var(--mh-ink,#17213d);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.preview-title small{display:block;margin-top:3px;font-size:11px;color:var(--mh-muted,#78839e)}
.preview-context{color:var(--mh-accent-ink,#5e56bb) !important}
.preview-format{flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;min-width:44px;height:30px;padding:0 8px;border-radius:6px;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:10px;letter-spacing:.08em}
.preview-actions{display:flex;align-items:center;gap:8px;flex-shrink:0}
.preview-download{padding:7px 12px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-xs,8px);color:var(--mh-accent,#6d64c8);text-decoration:none;font-size:12px}
.preview-download:hover{background:var(--mh-accent-soft,#f1efff)}
.preview-close{width:32px;height:32px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#44516f);font-size:14px;line-height:1;cursor:pointer}
.preview-close:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.preview-body{flex:1;min-height:0;background:#eef1f7}
.preview-body iframe{display:block;width:100%;height:100%;border:0;background:#fff}
.preview-doc{flex:1;min-height:0;display:flex;flex-direction:column;gap:12px;padding:18px 22px;overflow:auto;background:var(--mh-surface,#fff)}
.preview-doc .preview-excerpt{max-width:100%;margin:0;flex-shrink:0}
.preview-text{display:flex;flex-direction:column;gap:14px;width:100%;max-width:820px;margin:0 auto}
.preview-text-chunk{padding:14px 16px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff)}
.preview-text-chunk span{display:block;margin-bottom:6px;color:var(--mh-accent-ink,#5e56bb);font-size:10px;font-weight:700;letter-spacing:.06em}
.preview-text-chunk p{margin:0;color:var(--mh-ink-soft,#44516f);font-size:13px;line-height:1.85;white-space:pre-wrap}
.preview-text-state{flex:1;display:flex;align-items:center;justify-content:center;color:var(--mh-muted,#78839e);font-size:13px}
.preview-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 18px;border-top:1px solid var(--mh-line,#e7eaf2);background:var(--mh-surface,#fff);font-size:11px;color:var(--mh-muted,#78839e)}
.preview-foot a{color:var(--mh-accent,#6d64c8);text-decoration:none;flex-shrink:0}
.preview-foot a:hover{text-decoration:underline}
.preview-fallback{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:40px;text-align:center}
.preview-excerpt{max-width:640px;padding:14px 16px;border-left:3px solid var(--mh-accent,#6d64c8);border-radius:0 var(--mh-radius-xs,8px) var(--mh-radius-xs,8px) 0;background:var(--mh-accent-soft,#f1efff);text-align:left}
.preview-excerpt span{display:block;margin-bottom:5px;color:var(--mh-accent-ink,#5e56bb);font-size:10px;font-weight:700;letter-spacing:.08em}
.preview-excerpt p{margin:0;max-height:170px;overflow:auto;color:var(--mh-ink-soft,#44516f);font-size:12px;line-height:1.75;white-space:pre-wrap}
.preview-fallback-mark{display:inline-flex;align-items:center;justify-content:center;width:64px;height:64px;border-radius:14px;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:13px;letter-spacing:.1em}
.preview-fallback h2{margin:6px 0 0;font-size:19px;color:var(--mh-ink,#17213d)}
.preview-fallback p{margin:0;max-width:440px;color:var(--mh-muted,#78839e);font-size:13px;line-height:1.75}
.preview-primary{margin-top:10px;padding:10px 16px;border-radius:var(--mh-radius-xs,8px);background:var(--mh-accent,#6d64c8);color:#fff;text-decoration:none;font-size:13px}
.preview-primary:hover{background:var(--mh-accent-ink,#5e56bb)}
@media(max-width:640px){
  .preview-backdrop{padding:0}
  .preview-dialog{width:100%;height:100%;border-radius:0}
  .preview-head{padding:12px 14px}
  .preview-download{display:none}
  .preview-fallback{padding:28px 20px}
}
</style>
