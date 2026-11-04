<script setup lang="ts">
type BrandIcon = {
  path: string
  hex: string
}

defineProps<{
  icon: BrandIcon
  label: string
  decorative?: boolean
}>()
</script>

<template>
  <span class="tool-icon">
    <svg
      viewBox="0 0 24 24"
      :role="decorative ? undefined : 'img'"
      :aria-label="decorative ? undefined : label"
      :aria-hidden="decorative ? 'true' : undefined"
    >
      <path :d="icon.path" :fill="`#${icon.hex}`" />
    </svg>
  </span>
</template>
