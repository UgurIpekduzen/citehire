import { describe, expect, it } from 'vitest'
import { dictionaries } from '../locales'
import type { Lang } from '../i18n/lang'
import { translate } from '../i18n/translate'
import { shownDetail, type Translate } from './detail'

function translator(lang: Lang): Translate {
  return (key, params) => translate(dictionaries, lang, key, params, true)
}

const CASES: [string, string, string][] = [
  ['no posting with this id', 'There is no posting with this id.', 'Bu numarayla kayıtlı bir ilan yok.'],
  ['no CV with this pseudonym', 'There is no CV with this code.', 'Bu kodla kayıtlı bir CV yok.'],
  ['no candidate has this pseudonym', 'No candidate has this code.', 'Bu koda sahip bir aday yok.'],
  [
    'the candidate has no usable e-mail address',
    'The candidate has no usable e-mail address.',
    'Adayın kullanılabilir bir e-posta adresi yok.',
  ],
  ['a requirement needs a name', 'Every requirement needs a name.', 'Her gereksinimin bir adı olmalı.'],
  ["'Spark' is listed twice", '“Spark” is listed twice.', '“Spark” iki kez yazılmış.'],
  [
    "'age' touches a protected attribute (age, gender) and cannot be a requirement",
    '“age” touches a protected attribute (age, gender) and cannot be a requirement.',
    '“age” korunan bir özelliğe (age, gender) dokunuyor ve gereksinim olamaz.',
  ],
  ['starts_at needs a timezone', 'The start time needs a time zone.', 'Başlangıç zamanı için bir saat dilimi gerekir.'],
  ['the meeting must be within working hours (09:00-18:00)', 'The interview must be inside working hours (09:00-18:00).', 'Görüşme çalışma saatleri (09:00-18:00) içinde olmalı.'],
  ['the meeting overlaps the lunch break (12:00-13:00)', 'The interview cannot overlap the lunch break (12:00-13:00).', 'Görüşme öğle arasıyla (12:00-13:00) çakışamaz.'],
  ['the working day must end after it starts', 'The working day must end after it starts.', 'Mesai, başladıktan sonra bitmeli.'],
  ['the lunch break must be inside the working day', 'The lunch break must be inside the working day.', 'Öğle arası mesai içinde olmalı.'],
  ['the meeting falls on a holiday (Zafer Bayramı)', 'The interview cannot be on a holiday (Zafer Bayramı).', 'Görüşme tatil gününe (Zafer Bayramı) konamaz.'],
  ['the meeting must end by 13:00 on a short day (Arife)', 'On a short day (Arife) the interview must end by 13:00.', 'Kısa günde (Arife) görüşme 13:00 saatine kadar bitmeli.'],
  ['the meeting falls on a day off', 'The interview cannot be on a day off.', 'Görüşme çalışma günü olmayan bir güne konamaz.'],
  ['at least one working day is needed', 'At least one working day is needed.', 'En az bir çalışma günü gerekir.'],
  ['an official holiday cannot be changed', 'An official holiday cannot be changed or removed.', 'Resmi ve dini tatiller değiştirilemez ve silinemez.'],
  ['the meeting overlaps another interview (C-1001 10:00-10:45)', 'The interview overlaps another interview (C-1001 10:00-10:45).', 'Görüşme başka bir görüşmeyle (C-1001 10:00-10:45) çakışıyor.'],
  ['the time zone is not known', 'The time zone is not known.', 'Saat dilimi tanınmıyor.'],
  ['starts_at is in the past', 'The start time is in the past.', 'Başlangıç zamanı geçmişte.'],
  [
    'minutes must be from 15 to 240',
    'The length must be from 15 to 240 minutes.',
    'Süre 15 ile 240 dakika arasında olmalı.',
  ],
  [
    'note is longer than 300 characters',
    'The text cannot be longer than 300 characters.',
    'Metin 300 karakterden uzun olamaz.',
  ],
  [
    'note looks like it holds identity (email, phone)',
    'A field looks like it holds identity (email, phone). Remove names and contact details.',
    'Bir alan kimlik bilgisi içeriyor gibi görünüyor (email, phone). Ad ve iletişim bilgilerini çıkarın.',
  ],
  ['no request 7', 'There is no proposal 7.', '7 numaralı öneri yok.'],
  ['no interview 7', 'There is no interview 7.', '7 numaralı görüşme yok.'],
  ['interview 7 is cancelled', 'Interview 7 is cancelled.', '7 numaralı görüşme iptal edilmiş.'],
  [
    'interview 7 already has a change waiting',
    'Interview 7 already has a change waiting.',
    '7 numaralı görüşmenin bekleyen bir değişikliği var.',
  ],
  ['interview 7 has already started', 'Interview 7 has already started.', '7 numaralı görüşme başlamış.'],
  [
    'nothing would change',
    'Nothing would change: give a new time, length or place.',
    'Hiçbir şey değişmiyor: yeni bir zaman, süre ya da yer girin.',
  ],
  ['request 7 was already decided', 'Proposal 7 was already decided.', '7 numaralı öneri için karar zaten verilmiş.'],
  ['request 7 was already used', 'Proposal 7 was already used.', '7 numaralı öneri zaten kullanılmış.'],
  [
    'request 7 is pending',
    'Proposal 7 cannot be sent in this state: Waiting for your approval.',
    '7 numaralı öneri şu durumda gönderilemez: Onayınızı bekliyor.',
  ],
  ['the e-mail could not be sent: OSError', 'The e-mail could not be sent (OSError).', 'E-posta gönderilemedi (OSError).'],
]

describe('shownDetail', () => {
  it.each(CASES)('shows "%s" in both languages', (detail, en, tr) => {
    expect(shownDetail(detail, translator('en'))).toBe(en)
    expect(shownDetail(detail, translator('tr'))).toBe(tr)
  })

  it('shows an unknown detail as it came', () => {
    const odd = 'the model server did not answer: timed out'
    expect(shownDetail(odd, translator('tr'))).toBe(odd)
    expect(shownDetail('request 7 is exploded', translator('tr'))).toBe('request 7 is exploded')
  })
})
