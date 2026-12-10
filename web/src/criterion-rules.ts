export interface CriterionRuleMetadata {
  requirement: string;
  na_allowed: boolean;
  na_justification_required: boolean;
  met_justification_required: boolean;
  met_url_required: boolean;
}

/** Apply BadgeApp's level-specific wording annotation to plain or sanitized HTML. */
export function criterionDescription(description: string, rules?: Pick<Partial<CriterionRuleMetadata>, 'met_url_required'>): string {
  if (!rules?.met_url_required || /\(URL required\)(?:\s|<\/[^>]+>)*$/.test(description)) return description
  return `${description} (URL required)`
}
