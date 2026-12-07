<script setup lang="ts">
import './finding-layout.css'
import { computed } from 'vue'
import { barWidth, type FindingShareRow } from '../finding-charts'

const props = defineProps<{ rows: FindingShareRow[]; aligned?: boolean; criteria?: boolean; remaining?: boolean }>()
const entries = computed(() => props.rows.map(row => ({
  ...row, share: row.count !== null && row.total > 0 ? row.count / row.total * 100 : null,
})))
</script>

<template>
  <ol class="share-rows" :class="{ 'share-rows-aligned': aligned }">
    <li v-for="row in entries" :key="row.id" class="share-row">
      <span class="share-label study-chart-label"><span v-if="criteria" class="criterion-label">{{ row.label }}</span><template v-else>{{ row.label }}</template></span>
      <strong class="share-value study-chart-value">{{ row.share === null ? '—' : `${row.share.toFixed(1)}%` }}</strong>
      <span class="share-count study-chart-count">{{ row.count?.toLocaleString() ?? '—' }} of {{ row.total.toLocaleString() }}</span>
      <span class="share-track study-chart-track" :class="{ 'study-remaining-track': remaining }" aria-hidden="true"><i v-if="row.share !== null" :style="{ width: `${barWidth(row.share, 100)}%` }" /></span>
    </li>
  </ol>
</template>

<style scoped>
.share-rows { display: grid; gap: var(--space-5); padding: 0; margin: 0; list-style: none; }
.share-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: 'label label' 'value count' 'track track'; gap: var(--space-1) var(--space-3); align-items: baseline; }
.share-label { grid-area: label; }
.criterion-label { font: var(--type-body); font-style: italic; }
.share-value { grid-area: value; }
.share-count { grid-area: count; text-align: right; }
.share-track { grid-area: track; align-self: center; }
.share-rows-aligned { gap: var(--space-4); }
.share-rows-aligned .share-row { grid-template-columns: 11rem minmax(0, 1fr) 4.5rem 7.5rem; grid-template-areas: 'label track value count'; gap: var(--space-4); }
.share-rows-aligned .share-value { text-align: right; }
.share-rows-aligned .share-track { height: .625rem; }
@media (max-width: 680px) {
  .share-rows-aligned { gap: var(--space-5); }
  .share-rows-aligned .share-row { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: 'label value' 'track track' 'count count'; gap: var(--space-1) var(--space-3); }
}
</style>
