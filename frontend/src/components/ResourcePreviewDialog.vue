<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { isPreviewable, type PreviewTarget } from './resourcePreview'

const props = defineProps<{ resource: PreviewTarget | null }>()
const emit = defineEmits<{ close: [] }>()

const frameLoaded = ref(false)
const frameKey = ref(0)

const mime = computed(() => props.resource?.mimeType ?? '')
const renderable = computed(() => isPreviewable(mime.value))
const previewUrl = computed(() => (props.resource ? `/api/v1/resources/${props.resource.id}/preview` : ''))
const downloadUrl = computed(() => (props.resource ? `/api/v1/resources/${props.resource.id}/download` : ''))
const formatLabel = computed(() => {
  if (mime.value === 'application/pdf') return 'PDF'
  if (mime.value === 'image/png') return 'PNG'
  if (mime.value === 'image/jpeg') return 'JPEG'
  if (mime.value === 'image/webp') return 'WebP'
  const extension = props.resource?.title.split('.').pop()
  return extension ? extension.toUpperCase() : '文件'
})

function close() {
  emit('close')
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') close()
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  document.body.classList.add('mh-preview-open')
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.classList.remove('mh-preview-open')
})
</script>

<template>
  <Teleport to="body">
    <div v-if="resource" class="preview-backdrop" @click.self="close">
      <section class="preview-dialog" role="dialog" aria-modal="true" :aria-label="`预览 ${resource.title}`">
        <header class="preview-head">
          <div class="preview-title">
            <span class="preview-format">{{ formatLabel }}</span>
            <div>
              <strong>{{ resource.title }}</strong>
              <small v-if="renderable">{{ frameLoaded ? '浏览器内置阅读器已加载' : '正在加载预览…' }}</small>
              <small v-else>该格式暂不支持在线预览</small>
            </div>
          </div>
          <div class="preview-actions">
            <a :href="downloadUrl" class="preview-download">下载原文件</a>
            <button type="button" class="preview-close" aria-label="关闭预览" @click="close">✕</button>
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
        <div v-else class="preview-fallback">
          <p class="preview-fallback-mark" aria-hidden="true">DOC</p>
          <h2>此类文件需要下载后查看</h2>
          <p>浏览器无法直接渲染 {{ formatLabel }} 文件。下载后可用本地 Office 或相应阅读器打开，课程问答中的引用仍会标注页码或幻灯片。</p>
          <a :href="downloadUrl" class="preview-primary">下载 {{ formatLabel }} 文件</a>
        </div>
        <footer v-if="renderable" class="preview-foot">
          <span>预览由浏览器内置阅读器提供；若显示空白，请下载原文件查看。</span>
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
.preview-format{flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;min-width:44px;height:30px;padding:0 8px;border-radius:6px;background:var(--mh-accent-soft,#f1efff);color:var(--mh-accent-ink,#5e56bb);font-size:10px;letter-spacing:.08em}
.preview-actions{display:flex;align-items:center;gap:8px;flex-shrink:0}
.preview-download{padding:7px 12px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-xs,8px);color:var(--mh-accent,#6d64c8);text-decoration:none;font-size:12px}
.preview-download:hover{background:var(--mh-accent-soft,#f1efff)}
.preview-close{width:32px;height:32px;border:1px solid var(--mh-line,#e7eaf2);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#44516f);font-size:14px;line-height:1;cursor:pointer}
.preview-close:hover{border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.preview-body{flex:1;min-height:0;background:#eef1f7}
.preview-body iframe{display:block;width:100%;height:100%;border:0;background:#fff}
.preview-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 18px;border-top:1px solid var(--mh-line,#e7eaf2);background:var(--mh-surface,#fff);font-size:11px;color:var(--mh-muted,#78839e)}
.preview-foot a{color:var(--mh-accent,#6d64c8);text-decoration:none;flex-shrink:0}
.preview-foot a:hover{text-decoration:underline}
.preview-fallback{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:40px;text-align:center}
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
