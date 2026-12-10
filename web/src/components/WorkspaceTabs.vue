<script setup lang="ts">
import { handleTabNavigation } from '../tab-keyboard'
import { ElTabPane, ElTabs } from 'element-plus'

defineProps<{ modelValue: 'responses' | 'findings' }>()
const emit = defineEmits<{ 'update:modelValue': ['responses' | 'findings'] }>()
const tabs = [{ id: 'responses', label: 'Responses' }, { id: 'findings', label: 'Findings' }] as const
</script>

<template>
  <div class="workspace" data-testid="workspace-tabs">
    <div class="workspace-actions"><slot name="actions" /></div>
    <ElTabs role="group" @keydown.capture="handleTabNavigation" :model-value="modelValue" class="workspace-tabs" aria-label="Workspace views" @update:model-value="emit('update:modelValue', $event as 'responses' | 'findings')">
      <ElTabPane v-for="tab in tabs" :key="tab.id" :name="tab.id">
        <template #label><span class="workspace-tab-label" :data-testid="`view-${tab.id}`">{{ tab.label }}</span></template>
        <slot :name="tab.id" />
      </ElTabPane>
    </ElTabs>
  </div>
</template>

<style scoped>
.workspace { position: relative; min-width: 0; }
.workspace-actions { position: absolute; right: 0; top: 0; z-index: 1; height: 48px; display: flex; align-items: center; }
.workspace-tabs :deep(> .el-tabs__header) { margin: 0 0 var(--space-4); padding-right: 140px; border-bottom: 1px solid var(--rr-line-strong); }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav) { gap: var(--space-6); }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav-wrap),
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav-scroll) { overflow: visible; }
.workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top) { position: relative; height: 48px; font: var(--type-label); color: var(--rr-muted); }
.workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top:hover) { color: var(--rr-accent); }
.workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top.is-active) { color: var(--rr-accent); }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__item.is-active)::after { content: ''; position: absolute; inset: auto 0 -1px; height: 3px; background: var(--rr-accent); z-index: 1; }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav-wrap::after),
.workspace-tabs :deep(> .el-tabs__header .el-tabs__active-bar) { display: none; }
.workspace-tab-label { display: flex; flex-direction: column; justify-content: center; gap: var(--space-1); height: 100%; font-size: 1.0625rem; }
@media (max-width: 500px) {
  .workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top) { height: 44px; }
  .workspace-tabs :deep(> .el-tabs__header) { padding-right: 104px; }
  .workspace-tabs :deep(> .el-tabs__header .el-tabs__nav) { gap: var(--space-4); }
  .workspace-actions { height: 44px; }
}
@media (max-width: 360px) {
  .workspace-actions { position: static; justify-content: flex-end; height: 36px; }
  .workspace-tabs :deep(> .el-tabs__header) { padding-right: 0; }
}
</style>
