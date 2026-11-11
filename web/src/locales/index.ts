// The texts of the interface, one file per screen and per language, as the
// design lays them out (src/locales/tr and src/locales/en with the same
// file names). English must have every key Turkish has and the other way
// round: the types say so when the code is built, and a test says so at
// run time.

import type { Dictionaries } from '../i18n/translate'
import { common as enCommon } from './en/common'
import { pool as enPool } from './en/pool'
import { common as trCommon } from './tr/common'
import { pool as trPool } from './tr/pool'

export const dictionaries: Dictionaries = {
  tr: { ...trCommon, ...trPool },
  en: { ...enCommon, ...enPool },
}

export type TextKey = keyof typeof trCommon | keyof typeof trPool
