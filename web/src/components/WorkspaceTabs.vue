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
.workspace-actions { position: absolute; right: 0; top: 0; z-index: 1; height: 44px; display: flex; align-items: center; border: 1px solid var(--rr-line-strong); border-bottom: 0; border-radius: var(--card-radius) var(--card-radius) 0 0; }
.workspace-tabs :deep(> .el-tabs__header) { margin: 0; padding-right: 140px; border-bottom: 2px solid var(--rr-accent); }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav) { gap: var(--space-1); }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav-wrap),
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav-scroll) { overflow: visible; }
.workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top) { position: relative; height: 44px; font: var(--type-control); padding-inline: var(--space-5); color: var(--rr-muted); border: 1px solid var(--rr-line-strong); border-bottom: 0; border-radius: var(--card-radius) var(--card-radius) 0 0; }
.workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top:hover) { color: var(--rr-accent); background: var(--el-color-primary-light-9); }
.workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top.is-active) { color: var(--rr-accent); background: var(--rr-surface); font-weight: var(--weight-strong); }
/* The selected tab opens directly onto the card, across the shared top rule. */
.workspace-tabs :deep(> .el-tabs__header .el-tabs__item.is-active)::after { content: ''; position: absolute; inset: auto 0 -2px; height: 2px; background: var(--rr-surface); z-index: 1; }
.workspace-tabs :deep(> .el-tabs__header .el-tabs__nav-wrap::after),
.workspace-tabs :deep(> .el-tabs__header .el-tabs__active-bar) { display: none; }
.workspace-tab-label { display: flex; align-items: center; height: 100%; }
@media (max-width: 500px) {
  .workspace-tabs.el-tabs--top :deep(> .el-tabs__header .el-tabs__item.is-top) { padding-inline: var(--space-2); }
  .workspace-tabs :deep(> .el-tabs__header) { padding-right: 104px; }
}
</style>
