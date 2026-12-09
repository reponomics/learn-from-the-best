<script setup lang="ts">
import type { CriterionRuleMetadata } from '../criterion-rules'

defineProps<{ description: string; descriptionHtml?: string; rules?: Partial<CriterionRuleMetadata> }>()
</script>

<template>
  <div class="criterion-description" data-testid="criterion-description">
    <!-- Only pass reference HTML sanitized by the criterion API. -->
    <span v-if="descriptionHtml" v-html="descriptionHtml" />
    <span v-else class="plain-description">{{ description }}</span><span v-if="rules?.met_url_required" class="url-requirement">{{ ' (URL required)' }}</span>
  </div>
</template>

<style scoped>
.criterion-description { margin: 0 0 var(--space-2); overflow-wrap: anywhere; }
.plain-description { white-space: pre-wrap; }
</style>
