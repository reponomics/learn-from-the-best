<script setup lang="ts">
import { computed } from 'vue'
import FindingBarChart from './FindingBarChart.vue'
import { languageLevels } from '../language-findings'
import type { MissingUrlLevel } from '../missing-url-findings'

const props = defineProps<{ levels: MissingUrlLevel[] }>()
const rows = computed(() => props.levels.map(row => ({
  id: row.level,
  label: languageLevels.find(level => level.value === row.level)!.label,
  series: [{
    label: 'Affected',
    value: row.verified_assessments ? row.justification_qualified_assessments / row.verified_assessments * 100 : null,
    detail: `${row.justification_qualified_assessments.toLocaleString()} / ${row.verified_assessments.toLocaleString()}`,
    tone: 'accent' as const,
  }],
})))
</script>

<template>
  <FindingBarChart class="missing-url-chart" data-testid="missing-url-chart" title="Missing URLs by next badge" :rows="rows" :maximum="100" unit="Share of examined assessments" note="Counts shown as affected / examined" :fraction-digits="1" value-suffix="%" />
</template>
