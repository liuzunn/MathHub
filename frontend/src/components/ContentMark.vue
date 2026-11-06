<script setup lang="ts">
withDefaults(defineProps<{ label: string; kind?: 'course' | 'competition' | 'tool' }>(), { kind: 'course' })
</script>

<template>
  <span class="content-mark" :class="kind" aria-hidden="true">
    <span class="mark-ring"></span>
    <span class="mark-dot"></span>
    <span class="mark-label">{{ label }}</span>
  </span>
</template>

<style scoped>
.content-mark{position:relative;display:grid;place-items:center;width:64px;height:64px;border-radius:18px;background:#f3f1ff;color:#4c44a8;overflow:hidden}
.content-mark .mark-ring{position:absolute;inset:9px;border:1.5px solid rgb(76 68 168 / 22%);border-radius:50%}
.content-mark .mark-dot{position:absolute;right:13px;top:13px;width:6px;height:6px;border-radius:50%;background:rgb(109 100 200 / 55%)}
.content-mark .mark-label{position:relative;font-size:15px;font-weight:700;letter-spacing:.5px}
.content-mark.competition{background:#eef3ff;color:#3d5aa8;border-radius:14px}
.content-mark.competition .mark-ring{border-color:rgb(61 90 168 / 20%);border-radius:14px;transform:rotate(45deg)}
.content-mark.competition .mark-dot{background:rgb(61 90 168 / 55%)}
.content-mark.tool{background:#eef7f2;color:#2f7d4f;border-radius:14px}
.content-mark.tool .mark-ring{border-color:rgb(47 125 79 / 20%);border-radius:14px}
.content-mark.tool .mark-dot{background:rgb(47 125 79 / 50%)}
</style>
