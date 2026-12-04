<script setup lang="ts">
import { findingStudies } from '../finding-studies'
import { projectMethodologyUrl, projectRepositoryUrl } from '../project-links'
</script>

<template>
  <section data-testid="findings-index" class="findings-index" aria-labelledby="findings-index-title">
    <h2 data-testid="findings-index-title" id="findings-index-title">Overview</h2>
    <p class="index-introduction">These findings explore patterns across the OpenSSF Best Practices assessments.</p>
    <p data-testid="findings-methodology" class="index-method"><strong>Methodology:</strong> Each study addresses an intuitive question regarding the Best Practices dataset, and applies a data-driven analysis that attempts to address that question. The findings are, in general, meant to provide insight into the demographic trends that are discernible in the data; they are not meant to highlight specific positive or negative qualities of individual projects. For this reason, we have decided to omit the specific projects or responses whose captured data informs the analysis. Each finding is produced by a script that can be run against the dataset, and which is reviewable at the project <a data-testid="project-repository-link" :href="projectRepositoryUrl">repository</a>. The findings are recalculated on a regular basis. Therefore, if one wishes to replicate these findings, a close approximation can be achieved by downloading the dataset from the upstream repository, and running the relevant script ("approximate" only because the dataset will likely have changed if it is downloaded again). We acknowledge that this falls short of a fully reproducible analysis. For more information about this decision, see the <a data-testid="project-methodology-link" :href="projectMethodologyUrl"><code>METHODOLOGY.md</code></a> document in this project's repository.</p>
    <nav aria-label="Findings index">
      <ul>
        <li data-testid="finding-index-entry" v-for="study in findingStudies" :key="study.id">
          <h3><a data-testid="finding-index-link" :data-study="study.id" :href="`#findings/${study.id}`">{{ study.title }}<span aria-hidden="true"> →</span></a></h3>
          <p data-testid="finding-index-description">{{ study.description }}</p>
        </li>
      </ul>
    </nav>
  </section>
</template>

<style scoped>
.findings-index { padding: var(--space-5); }
h2 { margin: 0 0 var(--space-3); font: var(--type-title); }
.index-introduction { margin: 0 0 var(--space-3); font: var(--type-intro); }
.index-method { margin: 0 0 var(--space-5); max-width: 75ch; color: var(--rr-muted); }
.index-method strong { font-weight: var(--weight-regular); }
ul { list-style: none; padding: 0; margin: 0; }
li { border-top: 1px solid var(--rr-line); padding: var(--space-4) 0; }
li:last-child { padding-bottom: 0; }
h3 { margin: 0 0 var(--space-1); font: var(--type-heading); }
h3 a { text-decoration-thickness: 1px; text-underline-offset: 3px; }
h3 span { white-space: nowrap; }
li p { margin: 0; max-width: 75ch; color: var(--rr-muted); }
@media (max-width: 600px) { .findings-index { padding: var(--space-4); } }
</style>
