<script setup lang="ts">
import { ElButton } from 'element-plus'
import type { TriState } from '../types'

withDefaults(defineProps<{ modelValue?: TriState }>(), { modelValue: 'any' })
const emit = defineEmits<{ 'update:modelValue': [TriState] }>()
const options = [{ value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' }] as const
</script>

<template>
  <div class="yes-no-toggle instant-controls" role="group">
    <ElButton v-for="option in options" :key="option.value" class="toggle-button" :data-value="option.value" :aria-pressed="modelValue === option.value" @click="emit('update:modelValue', modelValue === option.value ? 'any' : option.value)">{{ option.label }}</ElButton>
  </div>
</template>

<style scoped>
.yes-no-toggle { display: flex; flex: none; gap: var(--space-1); }
.toggle-button.el-button { min-width: 48px; margin: 0; padding: 9px 12px; box-shadow: 0 2px 0 var(--rr-line); }
.toggle-button.el-button[aria-pressed="true"] { color: var(--rr-surface); background: var(--rr-accent); border-color: var(--rr-accent); box-shadow: inset 0 2px 3px rgb(0 0 0 / 20%); transform: translateY(1px); }
.toggle-button.el-button:active { transform: translateY(2px); box-shadow: inset 0 1px 2px rgb(0 0 0 / 20%); }
@media (hover: hover) {
  .toggle-button.el-button[aria-pressed="false"]:hover { transform: translateY(-1px); border-color: var(--rr-accent); }
  .toggle-button.el-button[aria-pressed="true"]:hover { background: var(--rr-accent-hover); }
  .toggle-button.el-button:active { transform: translateY(2px); }
}
@media (pointer: coarse) {
  .toggle-button.el-button { min-height: 44px; }
}
</style>
