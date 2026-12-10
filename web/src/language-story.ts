import { languageRows } from './language-findings'
import type { FindingLevel } from './findings-types'
import type { LanguageRow } from './language-findings-types'

/** Include the whole tie at the third position, and never rank zero counts. */
export function leadingLanguages(rows: LanguageRow[], level: FindingLevel): LanguageRow[] {
  const ranked = languageRows(rows, false, '', level).filter(row => row.levels[level].projects > 0)
  const cutoff = ranked[2]?.levels[level].projects ?? 1
  return ranked.filter(row => row.levels[level].projects >= cutoff)
}
