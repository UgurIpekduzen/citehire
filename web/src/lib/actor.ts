import type { TextKey } from '../locales'

// Who a record names, in the words of the screen. A record made since the
// two roles holds a role; an older one holds a person's name, and a program
// its own label: both are shown as written.
export function actorName(t: (key: TextKey) => string, value: string): string {
  if (value === 'recruiter') return t('common.role.recruiter')
  if (value === 'manager') return t('common.role.manager')
  return value
}
