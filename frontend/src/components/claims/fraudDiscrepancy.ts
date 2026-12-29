// Aspect codes returned by the declaration cross-check (prompts/fraud-detection-prompts.json)
const DISCREPANCY_FIELDS = new Set([
  'damage_type', 'location', 'severity', 'timeline', 'affected_items', 'cause', 'impact_physics',
]);

type Translate = (key: string) => string;

/** UI label of a declaration discrepancy: a known aspect code is translated, anything else is shown as received. */
export function discrepancyLabel(d: { field?: string; aspect?: string }, t: Translate): string {
  if (d.field && DISCREPANCY_FIELDS.has(d.field)) return t(`discrepancyField.${d.field}`);
  return d.field || d.aspect || '';
}
