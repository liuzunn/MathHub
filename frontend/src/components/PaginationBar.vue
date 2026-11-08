<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  total: number
  page: number
  size: number
  disabled?: boolean
}>(), {
  disabled: false,
})

const emit = defineEmits<{ change: [page: number] }>()

const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
const canPrev = computed(() => !props.disabled && props.page > 0)
const canNext = computed(() => !props.disabled && (props.page + 1) * props.size < props.total)
</script>

<template>
  <nav class="pagination" aria-label="列表分页">
    <span class="pagination-total">共 {{ total }} 条</span>
    <div class="pagination-controls">
      <button type="button" :disabled="!canPrev" @click="emit('change', page - 1)">上一页</button>
      <span class="pagination-page" aria-live="polite">第 {{ page + 1 }} / {{ pageCount }} 页</span>
      <button type="button" :disabled="!canNext" @click="emit('change', page + 1)">下一页</button>
    </div>
  </nav>
</template>

<style scoped>
.pagination{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:18px;padding-top:14px;border-top:1px solid var(--mh-line,#ececf3);font-size:12px;color:var(--mh-muted,#85889b)}
.pagination-total{white-space:nowrap}
.pagination-controls{display:flex;align-items:center;gap:8px}
.pagination-controls button{min-height:32px;padding:5px 11px;border:1px solid var(--mh-line,#e4e2f0);border-radius:var(--mh-radius-xs,8px);background:var(--mh-surface,#fff);color:var(--mh-ink-soft,#55566a);font:inherit;font-size:12px;cursor:pointer}
.pagination-controls button:hover:not(:disabled){border-color:var(--mh-accent,#6d64c8);color:var(--mh-accent,#6d64c8)}
.pagination-controls button:disabled{opacity:.45;cursor:not-allowed}
.pagination-page{min-width:82px;text-align:center;white-space:nowrap}
@media(max-width:480px){
  .pagination{align-items:flex-start;flex-direction:column;gap:8px}
  .pagination-controls{width:100%;justify-content:space-between}
}
</style>
