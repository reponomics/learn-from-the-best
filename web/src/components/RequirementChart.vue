<script setup lang="ts">
import { computed } from 'vue'
import { criterionLabel } from '../findings'
import type { FindingRow } from '../findings-types'
import { CHART_ROW_LIMIT, type FindingBarRow } from '../finding-charts'
import FindingBarChart from './FindingBarChart.vue'
import FindingSortControls from './FindingSortControls.vue'
import type { SortDirection } from '../useTableSort'

type SortColumn = 'projects' | 'sole_remaining'
const props = withDefaults(defineProps<{ rows: FindingRow[]; denominator: number; sort?: SortColumn; direction?: SortDirection }>(), { sort: 'projects', direction: 'descending' })
const emit = defineEmits<{ sort: [SortColumn] }>()
const options = [{ value: 'projects', label: 'Remaining' }, { value: 'sole_remaining', label: 'Only condition' }]
const leading = computed(() => props.rows.slice(0, CHART_ROW_LIMIT))
const maximum = computed(() => Math.max(0, ...leading.value.map(row => row.projects)))
const bars = computed<FindingBarRow[]>(() => leading.value.map(row => ({
  id: row.criterion, label: criterionLabel(row.criterion), series: [
    { label: 'Remaining', value: row.projects, detail: props.denominator ? `${(row.projects / props.denominator * 100).toFixed(1)}% of cohort` : undefined, tone: 'accent' },
    { label: 'Only condition', value: row.sole_remaining, tone: 'ink' },
  ],
})))
</script>

<template>
  <FindingBarChart v-if="bars.length" class="requirement-chart" data-testid="requirement-chart" title="Remaining requirements" :rows="bars" :maximum="maximum" unit="Assessments" :note="`First ${bars.length} in the current order · cohort n = ${denominator.toLocaleString()}`">
    <template #controls><FindingSortControls :sort="sort" :direction="direction" :options="options" @select="emit('sort', $event as SortColumn)" /></template>
  </FindingBarChart>
</template>
