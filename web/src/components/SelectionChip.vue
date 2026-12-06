<script setup lang="ts">
import { ElButton, ElTag } from 'element-plus'
defineProps<{ label: string; removeLabel: string; removeTestId: string }>()
const emit = defineEmits<{ remove: [] }>()
</script>
<template>
  <ElTag class="selection-chip" effect="light" disable-transitions>
    <span class="selection-chip-label">{{ label }}</span>
    <ElButton text :aria-label="removeLabel" :data-testid="removeTestId" @click="emit('remove')">×</ElButton>
  </ElTag>
</template>
<style scoped>
.selection-chip { height: auto; min-height: 30px; max-width: 100%; flex: none; padding: 2px 3px 2px 8px; }
.selection-chip :deep(.el-tag__content) { display: inline-flex; align-items: center; gap: 4px; min-width: 0; }
.selection-chip-label { overflow: hidden; text-overflow: ellipsis; }
.selection-chip .el-button { margin: 0; padding: 0; width: 24px; height: 24px; flex: none; font-size: 18px; }
@media (pointer: coarse) { .selection-chip .el-button { min-width: 36px; min-height: 40px; } }
</style>
