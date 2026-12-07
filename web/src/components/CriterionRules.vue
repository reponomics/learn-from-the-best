<script setup lang="ts">
import { computed } from 'vue'
import { ElTag } from 'element-plus'
import type { CriterionRuleMetadata } from '../criterion-rules'

const props = defineProps<{ rules: Partial<CriterionRuleMetadata> }>()
const entries = computed(() => {
  const rules = props.rules
  return [
    rules.requirement && { label: rules.requirement, title: `Requirement level: ${rules.requirement}` },
    rules.na_justification_required
      ? { label: 'N/A justification', title: 'N/A is allowed and requires a justification.' }
      : rules.na_allowed && { label: 'N/A allowed', title: 'N/A is allowed.' },
    rules.met_url_required
      ? { label: 'URL for Met', title: 'A Met answer requires a justification containing a URL.' }
      : rules.met_justification_required && { label: 'Met justification', title: 'A Met answer requires a justification.' },
  ].filter(entry => !!entry)
})
</script>

<template>
  <ul v-if="entries.length" class="criterion-rules" aria-label="Criterion requirements" data-testid="criterion-rules">
    <li v-for="entry in entries" :key="entry.label" :title="entry.title" :aria-label="entry.title"><ElTag size="small" effect="plain">{{ entry.label }}</ElTag></li>
  </ul>
</template>

<style scoped>
.criterion-rules { display: flex; flex-wrap: wrap; gap: 4px; list-style: none; margin: var(--space-2) 0; padding: 0; text-align: left; }
.criterion-rules li { display: flex; }
.criterion-rules .el-tag { font-family: var(--font-control); }
</style>
