<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, RouterLink } from 'vue-router'
const route = useRoute()
const title = computed(() => ({ student: '学生工作台', teacher: '教师工作台', admin: '管理工作台' }[String(route.meta.role)] ?? 'MathHub 工作台'))
</script>
<template><main class="workspace"><RouterLink to="/" class="back">← MathHub 首页</RouterLink><span class="section-kicker">MATHHUB WORKSPACE</span><h1>{{ title }}</h1><p>身份验证与访问权限已生效。</p><RouterLink v-if="route.meta.role==='teacher'" class="tool" to="/teacher/resources">打开课程资源管理 ↗</RouterLink><RouterLink v-if="route.meta.role==='student'" class="tool" to="/student/assistant">打开课程 AI 学习助手 ↗</RouterLink><RouterLink v-if="route.meta.role==='teacher'" class="tool" to="/teacher/knowledge">打开知识管理 ↗</RouterLink><RouterLink v-if="route.meta.role==='student'||route.meta.role==='teacher'" class="tool" to="/graph">打开知识图谱 ↗</RouterLink></main></template>
<style scoped>.workspace{max-width:900px;margin:12vh auto;padding:40px;color:#202238}.back{display:block;margin-bottom:56px;color:#6d64c8;text-decoration:none;font-size:13px}.workspace h1{font-size:34px}.workspace p{color:#85889b}.tool{display:inline-block;margin-top:22px;padding:14px 18px;background:white;border:1px solid #ececf3;border-radius:9px;color:#6d64c8;text-decoration:none}.tool+.tool{margin-left:10px}.tool:hover{background:#f7f5ff;border-color:#e0dcf7}</style>
