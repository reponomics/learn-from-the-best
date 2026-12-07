import { languageRows } from './language-findings'
import type { LanguageRow } from './language-findings-types'

/** Include the whole tie at the third position, and never rank zero counts. */
export function leadingGoldLanguages(rows: LanguageRow[]): LanguageRow[] {
  const ranked = languageRows(rows, true, '', 'gold')
  const cutoff = ranked[2]?.levels.gold.projects ?? 1
  return ranked.filter(row => row.levels.gold.projects >= cutoff)
}

/** Follow the loaded counts, including a tie or a reversed order. */
export function shellComparison(rows: LanguageRow[]): string {
  const shell = rows.find(row => row.id === 'shell')
  const javascript = rows.find(row => row.id === 'javascript')
  if (!shell || !javascript) return ''
  if (!shell.levels.gold.projects && !javascript.levels.gold.projects) return ''
  const difference = shell.levels.gold.projects - javascript.levels.gold.projects
  if (!difference) return 'Shell and JavaScript are listed by the same number of Gold projects.'
  const count = Math.abs(difference)
  return `Shell is listed by ${count === 1 ? 'one' : count.toLocaleString()} ${difference < 0 ? 'fewer' : 'more'} Gold ${count === 1 ? 'project' : 'projects'} than JavaScript.`
}
