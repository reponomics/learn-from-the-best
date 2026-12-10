import type { FindingStudy } from './findings-types'

export const findingStudies: { id: FindingStudy; title: string; description: string; question: string; topic: string; shortTitle: string }[] = [
  { id: 'requirements', question: 'What is left when a project is one requirement from a badge?', topic: 'Progress', shortTitle: 'Metal hurdles', title: 'The last hurdle: Part I: Metal Series', description: 'Look at continuity of project access before Silver, then compare the final requirements across badge levels.' },
  { id: 'baseline-requirements', question: 'What is left when a project is one requirement from a Baseline badge?', topic: 'Progress', shortTitle: 'Baseline hurdles', title: 'The last hurdle: Part II: Baseline Series', description: 'Look at independent human approval before Baseline 3, then compare the final requirements across Baseline levels.' },
  { id: 'missing-urls', question: 'Could a missing URL be the last thing between a project and its next badge?', topic: 'Documentation', shortTitle: 'Missing links', title: 'Missing links', description: 'Assessments whose only remaining badge conditions are required links.' },
  { id: 'languages', question: 'Which languages appear most often among Passing, Silver, and Gold badge holders?', topic: 'Ecosystem', shortTitle: 'Languages', title: 'Languages across badge levels', description: 'See the most common entries at each Metal badge level, then compare a language across the three groups.' },
  { id: 'mappings', question: 'How do Baseline and Metal answers compare?', topic: 'Alignment', shortTitle: 'Mappings', title: 'Baseline-to-Metal mappings', description: 'Compare recorded answers with the statuses proposed by upstream’s Baseline-to-Metal mapping.' },
  { id: 'coupling', question: 'Which practices tend to occur together?', topic: 'Relationships', shortTitle: 'Coupling', title: 'Criterion coupling', description: 'Explore associations between recorded Met and Unmet answers, within and across badge levels.' },
  { id: 'mentions', question: 'How do projects reference one another?', topic: 'Connections', shortTitle: 'Mentions', title: 'Project mentions', description: 'References from other project assessments to projects holding at least a Passing badge.' },
]

// Keep unfinished studies available by direct URL during review, but out of navigation.
export const visibleFindingStudies = findingStudies.filter(study =>
  ['requirements', 'baseline-requirements', 'missing-urls', 'languages'].includes(study.id))
