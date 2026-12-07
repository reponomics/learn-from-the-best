<script setup lang="ts">
import { computed } from 'vue'
import { languageLevels } from '../language-findings'
import type { FindingLevel } from '../findings-types'
import type { LanguageFindingsResult, LanguageGrouping, LanguageRow } from '../language-findings-types'
import { CHART_ROW_LIMIT, type FindingBarRow, type FindingBarSeries } from '../finding-charts'
import FindingBarChart from './FindingBarChart.vue'
import FindingSortControls from './FindingSortControls.vue'
import type { SortDirection } from '../useTableSort'

const props = withDefaults(defineProps<{
  rows: LanguageRow[]; cohorts: LanguageFindingsResult['cohorts']; grouping: LanguageGrouping; sort: FindingLevel; direction?: SortDirection;
}>(), { direction: 'descending' })
const emit = defineEmits<{ sort: [FindingLevel] }>()
const tones: FindingBarSeries['tone'][] = ['muted', 'ink', 'accent']
const bars = computed<FindingBarRow[]>(() => props.rows.slice(0, CHART_ROW_LIMIT).map(row => ({
  id: row.id, label: row.label,
  series: languageLevels.map((level, index) => ({
    label: level.label,
    value: props.cohorts[level.value].projects ? row.levels[level.value].projects / props.cohorts[level.value].projects * 100 : null,
    detail: `${row.levels[level.value].projects.toLocaleString()} of ${props.cohorts[level.value].projects.toLocaleString()} projects`,
    tone: tones[index],
  })),
})))
</script>

<template>
  <FindingBarChart v-if="bars.length" class="language-chart" data-testid="language-chart" :title="`Language share · ${grouping === 'highest' ? 'highest badge' : 'cumulative badges'}`" :rows="bars" :maximum="100" unit="Projects in each badge group" :fraction-digits="1" value-suffix="%">
    <template #controls><FindingSortControls :sort="sort" :direction="direction" :options="languageLevels" @select="emit('sort', $event as FindingLevel)" /></template>
  </FindingBarChart>
</template>
