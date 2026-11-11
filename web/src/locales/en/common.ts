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
  'common.candidate': 'Candidate card',
  'common.skip': 'Skip to content',
  'common.loading': 'Loading…',
  'common.error.network': 'The API cannot be reached. Is `task api` running?',
  'common.error.server': 'The action failed: {detail}',
  'common.notBuilt.title': 'This screen is not built yet',
  'common.notBuilt.text': 'This screen is written in a later task (CITE-{task}).',
}
