<script setup lang="ts">
import { visibleFindingStudies } from '../finding-studies'
import { projectMethodologyUrl, projectRepositoryUrl } from '../project-links'
</script>

<template>
  <section data-testid="findings-index" class="findings-index" aria-labelledby="findings-index-title">
    <p class="eyebrow">The research collection · {{ visibleFindingStudies.length }} studies</p>
    <h2 data-testid="findings-index-title" id="findings-index-title">Overview</h2>
    <p class="index-introduction">A closer look at open source practices. Choose a question, explore the patterns, and examine the analysis behind them.</p>

    <nav aria-label="Findings index">
      <ul>
        <li data-testid="finding-index-entry" v-for="(study, index) in visibleFindingStudies" :key="study.id">
          <a class="study-entry" data-testid="finding-index-link" :data-study="study.id" :href="`#findings/${study.id}`">
            <span class="study-kicker"><span class="study-number">0{{ index + 1 }}</span>{{ study.topic }}</span>
            <h3>{{ study.question }}</h3>
            <p data-testid="finding-index-description">{{ study.description }}</p>
            <span class="study-entry-footer"><span>{{ study.title }}</span><span class="study-arrow" aria-hidden="true">→</span></span>
          </a>
        </li>
      </ul>
    </nav>
    <aside data-testid="findings-methodology" class="index-method" aria-label="Methodology">
      <p><strong>Methodology:</strong> Each study addresses an intuitive question regarding the Best Practices dataset, and applies a data-driven analysis to it. The scripts that are used to generate these findings can be found in this project's <a data-testid="project-repository-link" :href="projectRepositoryUrl" target="_blank" rel="noopener noreferrer">GitHub repository</a>, and the findings are recalculated on a regular basis. If one wishes to replicate the findings, a close approximation can be achieved by downloading the data using the export script provided in the <a href="https://github.com/ossf/best-practices-badge" target="_blank" rel="noopener noreferrer">best-practices-badge repository</a>, and running the relevant analysis script. The data may have changed since the current findings were published. More information about the methodology may be found in <a data-testid="project-methodology-link" :href="projectMethodologyUrl" target="_blank" rel="noopener noreferrer">our repository's documentation</a>.</p>
    </aside>
  </section>
</template>

<style scoped>
.findings-index { padding: var(--space-6); }
h2 { margin: 0 0 var(--space-3); font: var(--type-title); }
.index-introduction { margin: 0 0 var(--space-6); font: var(--type-intro); max-width: 62ch; color: var(--rr-muted); }
ul { display: grid; grid-template-columns: 1fr 1fr; list-style: none; padding: 0; margin: 0; gap: var(--space-4); }
li { min-width: 0; }
.study-entry { display: flex; flex-direction: column; height: 100%; padding: var(--space-5); border: 1px solid var(--rr-line); background: var(--rr-blue-50); text-decoration: none; color: var(--rr-ink); transition: border-color 160ms ease, background-color 160ms ease; }
.study-entry:hover { border-color: var(--rr-accent); background: var(--rr-surface); }
.study-kicker { display: flex; align-items: center; gap: var(--space-3); margin-bottom: var(--space-5); font: 600 .6875rem/1.5 var(--font-control); text-transform: uppercase; letter-spacing: .09em; color: var(--rr-muted); }
.study-number { color: var(--rr-accent); font-variant-numeric: tabular-nums; border-right: 1px solid var(--rr-line-strong); padding-right: var(--space-3); }
h3 { margin: 0 0 var(--space-3); font: var(--type-heading); text-wrap: balance; }
.study-entry > p { margin: 0 0 var(--space-5); max-width: 55ch; font: var(--type-helper); color: var(--rr-muted); }
.study-entry-footer { display: flex; align-items: center; justify-content: space-between; gap: var(--space-4); margin-top: auto; padding-top: var(--space-4); border-top: 1px solid var(--rr-line); font: var(--type-caption); color: var(--rr-accent); }
.study-arrow { font-size: 1.25rem; }
.index-method { margin-top: var(--space-6); padding-top: var(--space-6); border-top: 1px solid var(--rr-line-strong); }
.index-method p { margin: 0 0 var(--space-3); max-width: 70ch; color: var(--rr-muted); }
@media (max-width: 700px) {
  .findings-index { padding: var(--space-5) var(--space-4); }
  ul { grid-template-columns: 1fr; }
  .study-entry { padding: var(--space-5); }
  .study-kicker { margin-bottom: var(--space-4); }
}
</style>
