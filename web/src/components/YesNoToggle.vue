<script setup lang="ts">
import { ElButton } from 'element-plus'
import type { TriState } from '../types'

withDefaults(defineProps<{ modelValue?: TriState; disabled?: boolean }>(), { modelValue: 'any', disabled: false })
const emit = defineEmits<{ 'update:modelValue': [TriState] }>()
const options = [{ value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' }] as const
</script>

<template>
  <div class="yes-no-toggle instant-controls" role="group">
    <ElButton v-for="option in options" :key="option.value" class="toggle-button" :data-value="option.value" :disabled="disabled" :aria-pressed="modelValue === option.value" :title="modelValue === option.value ? `Clear ${option.label} filter` : `Select ${option.label}`" @click="!disabled && emit('update:modelValue', modelValue === option.value ? 'any' : option.value)">{{ option.label }}</ElButton>
  </div>
</template>

<style scoped>
.yes-no-toggle { display: inline-flex; flex: none; }
.toggle-button.el-button { min-width: 48px; height: 32px; margin: 0; padding: 0 var(--space-2); border-radius: 0; font: var(--type-control); }
.toggle-button.el-button:first-child { border-radius: var(--el-border-radius-base) 0 0 var(--el-border-radius-base); }
.toggle-button.el-button:last-child { border-left-width: 0; border-radius: 0 var(--el-border-radius-base) var(--el-border-radius-base) 0; }
.toggle-button.el-button[aria-pressed="true"] { color: var(--rr-surface); background: var(--rr-accent); border-color: var(--rr-accent); }
.toggle-button.el-button:focus-visible { position: relative; z-index: 1; outline: 2px solid var(--rr-focus); outline-offset: 2px; }
.toggle-button.el-button:disabled { color: var(--rr-muted); background: var(--rr-sunk); border-color: var(--rr-line); }
.toggle-button.el-button[aria-pressed="true"]:disabled { color: var(--rr-surface); background: var(--rr-muted); border-color: var(--rr-muted); }
@media (hover: hover) {
  .toggle-button.el-button[aria-pressed="false"]:not(:disabled):hover { border-color: var(--rr-accent); }
  .toggle-button.el-button[aria-pressed="true"]:not(:disabled):hover { background: var(--rr-accent-hover); }
}
@media (pointer: coarse) {
  .toggle-button.el-button { min-height: 44px; }
}
</style>
