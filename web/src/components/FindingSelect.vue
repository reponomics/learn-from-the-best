<script setup lang="ts" generic="T extends string | number | boolean">
import { ElOption, ElSelect } from 'element-plus'

defineProps<{ modelValue: T; options: readonly { value: T; label: string }[]; id: string; label: string }>()
const emit = defineEmits<{ 'update:modelValue': [T] }>()
</script>

<template>
  <ElSelect :id="id" :model-value="modelValue" :empty-values="[null, undefined]" :aria-label="label" class="finding-select" @update:model-value="emit('update:modelValue', $event as T)">
    <ElOption v-for="option in options" :key="`${typeof option.value}:${String(option.value)}`" :label="option.label" :value="option.value" />
  </ElSelect>
</template>

<style scoped>
.finding-select { width: 100%; min-width: 0; --el-component-size: 36px; }
</style>
