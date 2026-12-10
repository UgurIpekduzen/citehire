// The protected categories a posting may not use and a CV statement of which
// the judge does not read (src/guardrails/categories.yaml). Each has its
// name under job.category; an unknown code is shown as it came.
export const CATEGORIES = [
  'gender',
  'age',
  'military_service',
  'marital_status',
  'family',
  'religion',
  'disability',
  'ethnicity',
  'health',
  'national_origin',
] as const
