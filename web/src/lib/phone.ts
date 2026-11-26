// Country calling codes for the phone box. The code is sent set off by a
// space ("+90 532 …"): the API puts it aside when it looks for the number in
// a CV, which may write it with or without the code.
export interface Country {
  iso: string
  code: string
}

// Turkey first, then the countries a candidate is likely to write from. A
// number of any other country is typed with its own "+".
export const COUNTRIES: Country[] = [
  ['TR', '90'], ['DE', '49'], ['GB', '44'], ['US', '1'], ['NL', '31'], ['FR', '33'],
  ['IT', '39'], ['ES', '34'], ['AT', '43'], ['BE', '32'], ['CH', '41'], ['SE', '46'],
  ['NO', '47'], ['DK', '45'], ['FI', '358'], ['PL', '48'], ['RO', '40'], ['BG', '359'],
  ['GR', '30'], ['PT', '351'], ['IE', '353'], ['CZ', '420'], ['HU', '36'], ['UA', '380'],
  ['RU', '7'], ['AZ', '994'], ['GE', '995'], ['IR', '98'], ['IQ', '964'], ['SA', '966'],
  ['AE', '971'], ['QA', '974'], ['EG', '20'], ['IL', '972'], ['IN', '91'], ['PK', '92'],
  ['CN', '86'], ['JP', '81'], ['KR', '82'], ['HK', '852'], ['SG', '65'], ['AU', '61'],
  ['CA', '1'], ['BR', '55'], ['MX', '52'], ['ZA', '27'],
].map(([iso, code]) => ({ iso, code }))

export const DEFAULT_COUNTRY = 'TR'

export function joinPhone(code: string, number: string): string {
  const typed = number.trim()
  if (typed === '') return ''
  if (typed.startsWith('+')) return typed
  return `+${code} ${typed.replace(/^0+/, '')}`
}
