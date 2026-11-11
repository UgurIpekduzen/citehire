// The texts of the interface, one file per screen and per language, as the
// design lays them out (src/locales/tr and src/locales/en with the same
// file names). English must have every key Turkish has and the other way
// round: the types say so when the code is built, and a test says so at
// run time.

import type { Dictionaries } from '../i18n/translate'
import { candidate as enCandidate } from './en/candidate'
import { common as enCommon } from './en/common'
import { job as enJob } from './en/job'
import { pool as enPool } from './en/pool'
import { shortlist as enShortlist } from './en/shortlist'
import { candidate as trCandidate } from './tr/candidate'
import { common as trCommon } from './tr/common'
import { job as trJob } from './tr/job'
import { pool as trPool } from './tr/pool'
import { shortlist as trShortlist } from './tr/shortlist'

export const dictionaries: Dictionaries = {
  tr: { ...trCommon, ...trPool, ...trJob, ...trShortlist, ...trCandidate },
  en: { ...enCommon, ...enPool, ...enJob, ...enShortlist, ...enCandidate },
}

export type TextKey =
  | keyof typeof trCommon
  | keyof typeof trPool
  | keyof typeof trJob
  | keyof typeof trShortlist
  | keyof typeof trCandidate
