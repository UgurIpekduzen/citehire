import type { common as tr } from '../tr/common'

export const common: Record<keyof typeof tr, string> = {
  'common.app': 'CiteHire',
  'common.nav.label': 'Main menu',
  'common.nav.pool': 'CV pool',
  'common.nav.job': 'Job',
  'common.nav.shortlist': 'Shortlist',
  'common.nav.approvals': 'Approvals',
  'common.nav.status': 'System',
  'common.lang.label': 'Language',
  'common.lang.tr': 'TR',
  'common.lang.en': 'EN',
  'common.theme.toLight': 'Switch to the light theme',
  'common.theme.toDark': 'Switch to the dark theme',
  'common.skip': 'Skip to content',
  'common.loading': 'Loading…',
  'common.error.network': 'The API cannot be reached. Is `task api` running?',
  'common.error.server': 'The action failed: {detail}',
  'common.waiting.best.title': 'Best so far',
  'common.waiting.best.met': '{met}/{total} requirements',
  'common.waiting.best.note': 'Among the CVs judged so far only; the order can change as more are done.',
  'common.waiting.progress': '{done}/{total} CVs done',
}
