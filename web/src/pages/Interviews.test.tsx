import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { FakeApi, renderWithProviders, getByTip, startOf } from '../test/render'
import { Approvals } from './Approvals'
import type { Role } from '../role/context'
import { addDays, startOfWeek } from '../lib/week'
import { Interviews } from './Interviews'

const DAY = 86_400_000
const SOON = new Date(Date.now() + 3 * DAY).toISOString()
const LATER = new Date(Date.now() + 6 * DAY).toISOString()
// Two meetings in the same week (next week's Tuesday and Wednesday, 10:00),
// whatever day the test runs on.
const NEXT_MONDAY = addDays(startOfWeek(new Date()), 7)
const TUESDAY = new Date(addDays(NEXT_MONDAY, 1).setHours(10, 0, 0, 0)).toISOString()
const WEDNESDAY = new Date(addDays(NEXT_MONDAY, 2).setHours(10, 0, 0, 0)).toISOString()

// Picks a meeting in the calendar and gives back the box beside it.
async function pick(user: ReturnType<typeof userEvent.setup>, pseudonym: string) {
  await user.click(await screen.findByRole('button', { name: new RegExp(`^${pseudonym},`) }))
  return screen.findByRole('dialog', { name: pseudonym })
}

// Picks a meeting, presses a button of its box and gives back the window of
// the change that opens in its place (the new-time form or the question
// before a cancel).
async function openFull(user: ReturnType<typeof userEvent.setup>, pseudonym: string, button: string) {
  const box = await pick(user, pseudonym)
  await user.click(within(box).getByRole('button', { name: button }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: pseudonym })).not.toBeInTheDocument())
  return screen.findByRole('dialog')
}

// An invitation that was sent: asked, approved and sent through the fake API.
async function sentInvitation(api: FakeApi, pseudonym: string, startsAt: string, language = 'en') {
  const made = await api.requestApproval({
    pseudonym,
    reason: 'first interview',
    starts_at: startsAt,
    minutes: 45,
    location: 'Room 4',
    online: false,
    language,
  })
  await api.decide(made.id, true, 'Reviewer')
  await api.sendInvitation(made.id)
  return made
}

async function setup(
  prepare?: (api: FakeApi) => Promise<unknown>,
  options: { token?: string | null; lang?: 'tr' | 'en'; role?: Role } = {},
) {
  const api = new FakeApi()
  await prepare?.(api)
  renderWithProviders(<Interviews api={api} />, { api, ...options })
  return { api, user: userEvent.setup() }
}

describe('the interviews without a key', () => {
  it('asks to sign in and calls nothing', async () => {
    const { api } = await setup(undefined, { token: null })
    expect(screen.getByText('Not signed in on this browser')).toBeInTheDocument()
    expect(api.approvals).toHaveLength(0)
  })

  it('asks to sign in again when the key is refused', async () => {
    await setup(async (a) => {
      a.unauthorized = true
    })
    expect(await screen.findByText('The sign-in of this browser was not accepted.')).toBeInTheDocument()
  })
})

describe('the calendar of interviews', () => {
  it('says so when no invitation has been sent', async () => {
    await setup()
    expect(await screen.findByText(/No invitation has been sent yet/)).toBeInTheDocument()
    // The calendar is there, empty, on this week.
    expect(screen.getByRole('region', { name: 'Week calendar' })).toBeInTheDocument()
    expect(screen.getByText('No interviews')).toBeInTheDocument()
  })

  it('opens on the week of the next meeting and shows only the sent invitations', async () => {
    await setup(async (api) => {
      await sentInvitation(api, 'C-1002', WEDNESDAY)
      await sentInvitation(api, 'C-1001', TUESDAY)
      await api.requestApproval({
        pseudonym: 'C-1003',
        reason: 'first interview',
        starts_at: TUESDAY,
        minutes: 45,
        location: '',
        online: false,
        language: 'en',
      })
    })
    expect(await screen.findByRole('button', { name: /^C-1001, 10:00–10:45, Scheduled/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^C-1002,/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^C-1003,/ })).not.toBeInTheDocument()
    expect(screen.getByText('2 interviews')).toBeInTheDocument()
    // Nothing is picked yet, so no box and no card is open, and no line
    // under the calendar says how to pick one (the meetings show it).
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByText(/Select an interview in the calendar/)).not.toBeInTheDocument()
  })

  it('marks a past meeting completed, with no changes', async () => {
    const past = new Date(Date.now() - 2 * DAY)
    past.setHours(10, 0, 0, 0)
    const { user } = await setup((api) => sentInvitation(api, 'C-1001', past.toISOString()))
    expect(await screen.findByRole('button', { name: /^C-1001, .*, Completed/ })).toHaveClass('done')
    const box = await pick(user, 'C-1001')
    expect(within(box).getByText('Completed')).toBeInTheDocument()
    expect(within(box).queryByRole('button', { name: 'Reschedule' })).not.toBeInTheDocument()
    expect(within(box).queryByRole('button', { name: 'Propose cancellation' })).not.toBeInTheDocument()
  })

  it('opens a box beside the meeting and closes it on a second click', async () => {
    const { user } = await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
    })
    // The pointer's tip says a meeting opens with a click.
    expect(await screen.findByRole('button', { name: /^C-1001,/ })).toHaveAttribute(
      'data-tip',
      expect.stringMatching(/^C-1001, .* · click for the details$/),
    )
    const box = await pick(user, 'C-1001')
    expect(within(box).getByText('Scheduled')).toBeInTheDocument()
    expect(within(box).getByText('Interview no. 1')).toBeInTheDocument()
    expect(within(box).getByText('First interview')).toBeInTheDocument()
    expect(within(box).getByText('45 minutes · English')).toBeInTheDocument()
    expect(within(box).getByText('Place: Room 4')).toBeInTheDocument()
    expect(within(box).getByText('Invitation sent')).toBeInTheDocument()
    expect(within(box).getByRole('link', { name: 'Open the card of C-1001' })).toHaveAttribute('href', '/candidate/C-1001')
    // The full card is not open: only the box shows the meeting.
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^C-1001,/ }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('closes the box with Escape, its close button or a click elsewhere', async () => {
    const { user } = await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
    })
    await pick(user, 'C-1001')
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const box = await pick(user, 'C-1001')
    await user.click(within(box).getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await pick(user, 'C-1001')
    await user.click(screen.getByRole('heading', { name: 'Interviews', level: 1 }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('draws a short meeting on one line with its start', async () => {
    await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
      const short = await api.requestApproval({
        pseudonym: 'C-1002',
        reason: 'first interview',
        starts_at: WEDNESDAY,
        minutes: 30,
        location: 'Room 4',
        online: false,
        language: 'en',
      })
      await api.decide(short.id, true, 'Reviewer')
      await api.sendInvitation(short.id)
    })
    const long = await screen.findByRole('button', { name: /^C-1001,/ })
    const short = screen.getByRole('button', { name: /^C-1002,/ })
    // Two lines do not fit in half an hour: they were cut in half.
    expect(short).toHaveClass('one-line')
    expect(short.querySelector('.cal-line2')?.textContent).toMatch(/^\d{2}:\d{2}$/)
    expect(long).not.toHaveClass('one-line')
    expect(long.querySelector('.cal-line2')?.textContent).toMatch(/–/)
  })

  it('moves between weeks and comes back to today', async () => {
    const { user } = await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
    })
    await screen.findByRole('button', { name: /^C-1001,/ })
    await user.click(screen.getByRole('button', { name: 'Next week' }))
    expect(screen.queryByRole('button', { name: /^C-1001,/ })).not.toBeInTheDocument()
    expect(screen.getByText('No interviews')).toBeInTheDocument()
    // The empty week says so over its days.
    expect(screen.getByText(/^No interview in this week\. Use the arrows/)).toHaveClass('cal-empty')
    await user.click(screen.getByRole('button', { name: 'Previous week' }))
    expect(screen.getByRole('button', { name: /^C-1001,/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next week' }))
    await user.click(screen.getByRole('button', { name: 'Today' }))
    // Today's week is the week before the meeting's, so it is not on show.
    expect(screen.queryByRole('button', { name: /^C-1001,/ })).not.toBeInTheDocument()
  })

  it('places overlapping meetings side by side', async () => {
    await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
      await sentInvitation(api, 'C-1002', TUESDAY)
    })
    const one = await screen.findByRole('button', { name: /^C-1001,/ })
    const two = screen.getByRole('button', { name: /^C-1002,/ })
    expect(one.style.width).toBe('50%')
    expect(two.style.width).toBe('50%')
    expect(one.style.left).not.toBe(two.style.left)
  })
})

describe('the working hours', () => {
  it('marks the hours outside the day and the lunch break in the calendar', async () => {
    await setup((api) => sentInvitation(api, 'C-1001', TUESDAY))
    await screen.findByRole('button', { name: /^C-1001,/ })
    // Five working days: before the day, after it and the lunch break; the
    // weekend columns are one band each.
    expect(document.querySelectorAll('.cal-off')).toHaveLength(5 * 3 + 2)
    expect(document.querySelectorAll('.cal-lunch')).toHaveLength(5)
  })

  it('says in which hours an interview can be planned when a time is changed', async () => {
    const { user } = await setup((api) => sentInvitation(api, 'C-1001', TUESDAY))
    const card = await openFull(user, 'C-1001', 'Reschedule')
    expect(
      await within(card).findByText(/Interviews are planned from 09:00 to 18:00, not during lunch \(12:00–13:00\)/),
    ).toBeInTheDocument()
    expect(within(card).queryByText(/another time zone/)).not.toBeInTheDocument()
  })

  it('warns when the browser is in another time zone than the server', async () => {
    const { api, user } = await setup(async (a) => {
      a.schedule = { ...a.schedule, offset: 'UTC+14:00', offset_minutes: 840 }
      await sentInvitation(a, 'C-1001', TUESDAY)
    })
    void api
    const card = await openFull(user, 'C-1001', 'Reschedule')
    expect(await within(card).findByText(/another time zone/)).toBeInTheDocument()
  })

  it('shows the refusal of a time outside the hours in the language of the screen', async () => {
    const { api, user } = await setup(
      async (a) => {
        await sentInvitation(a, 'C-1001', TUESDAY, 'tr')
      },
      { lang: 'tr' },
    )
    const card = await openFull(user, 'C-1001', 'Yeniden planlayın')
    api.refuse = 'the meeting overlaps the lunch break (12:00-13:00)'
    await user.click(within(card).getByRole('button', { name: 'Değişikliği kuyruğa ekleyin' }))
    expect(
      await screen.findByText('İşlem başarısız oldu: Görüşme öğle arasıyla (12:00-13:00) çakışamaz.'),
    ).toBeInTheDocument()
  })
})

describe('changing the working hours', () => {
  async function openEditor(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: 'Change the working schedule' }))
    return screen.getByRole('form', { name: 'Working Schedule' })
  }

  it('shows the hours of the day and the lunch break', async () => {
    await setup()
    const card = await screen.findByRole('region', { name: 'Interview Calendar' })
    expect(within(card).getByText('Working hours 09:00–18:00')).toBeInTheDocument()
    expect(within(card).getByText('Lunch break 12:00–13:00')).toBeInTheDocument()
  })

  // One card: the schedule's line, its two forms and the calendar. A form
  // opens from the header, one at a time.
  it('keeps the settings and the calendar in one card', async () => {
    const { user } = await setup()
    const card = await screen.findByRole('region', { name: 'Interview Calendar' })
    expect(within(card).getByRole('region', { name: 'Week calendar' })).toBeInTheDocument()
    expect(within(card).queryByRole('form')).not.toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Add a holiday or short day' }))
    expect(within(card).getByRole('region', { name: 'Holidays and Short Days' })).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Change the working schedule' }))
    expect(within(card).getByRole('form', { name: 'Working Schedule' })).toBeInTheDocument()
    expect(within(card).queryByRole('region', { name: 'Holidays and Short Days' })).not.toBeInTheDocument()
  })

  it('saves new hours, shows them and says so', async () => {
    const { api, user } = await setup()
    const form = await openEditor(user)
    const end = within(form).getByLabelText('Day ends')
    await user.clear(end)
    await user.type(end, '16:30')
    await user.click(within(form).getByRole('button', { name: 'Save the schedule' }))
    expect(await screen.findByText('The working schedule was saved.')).toBeInTheDocument()
    expect(api.schedule.work_end).toBe('16:30')
    expect(screen.getByText('Working hours 09:00–16:30')).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'Working Schedule' })).not.toBeInTheDocument()
  })

  it('starts with the country of the server and saves a new one', async () => {
    const { api, user } = await setup()
    const form = await openEditor(user)
    const country = within(form).getByLabelText('Country')
    expect(country).toHaveValue('TR')
    await user.clear(country)
    await user.type(country, 'de')
    expect(country).toHaveValue('DE')
    await user.click(within(form).getByRole('button', { name: 'Save the schedule' }))
    expect(await screen.findByText('The working schedule was saved.')).toBeInTheDocument()
    expect(api.schedule.country).toBe('DE')
  })

  it('shows the zone in the header and saves a new one', async () => {
    const { api, user } = await setup()
    expect(await screen.findByText(/^Local time \(UTC/)).toBeInTheDocument()
    const form = await openEditor(user)
    const zone = within(form).getByLabelText('Time zone')
    await user.type(zone, 'Europe/Istanbul')
    await user.click(within(form).getByRole('button', { name: 'Save the schedule' }))
    expect(await screen.findByText('The working schedule was saved.')).toBeInTheDocument()
    expect(api.schedule.timezone).toBe('Europe/Istanbul')
    expect(screen.getByText(/Local time: Istanbul, Europe/)).toBeInTheDocument()
  })

  it('says why when the zone is not known', async () => {
    const { user } = await setup()
    const form = await openEditor(user)
    await user.type(within(form).getByLabelText('Time zone'), 'Mars')
    await user.click(within(form).getByRole('button', { name: 'Save the schedule' }))
    expect(await screen.findByText('The action failed: The time zone is not known.')).toBeInTheDocument()
  })

  it('keeps the form and says why when the server refuses the hours', async () => {
    const { api, user } = await setup(undefined, { lang: 'tr' })
    await user.click(await screen.findByRole('button', { name: 'Çalışma düzenini değiştirin' }))
    const form = screen.getByRole('form', { name: 'Çalışma Düzeni' })
    const end = within(form).getByLabelText('Mesai bitişi')
    await user.clear(end)
    await user.type(end, '08:00')
    await user.click(within(form).getByRole('button', { name: 'Düzeni kaydedin' }))
    expect(await screen.findByText('İşlem başarısız oldu: Mesai, başladıktan sonra bitmeli.')).toBeInTheDocument()
    expect(screen.getByRole('form', { name: 'Çalışma Düzeni' })).toBeInTheDocument()
    expect(api.schedule.work_end).toBe('18:00')
  })

  // What the zone and the country mean is in an (i) beside each name; the
  // form keeps only what a save does as text.
  it('explains the zone and country in an (i)', async () => {
    const { user } = await setup()
    const form = await openEditor(user)
    expect(within(form).queryByText(/Type a city or a region/)).not.toBeInTheDocument()
    await user.click(within(form).getByRole('button', { name: /Time zone/ }))
    expect(within(form).getByRole('note')).toHaveTextContent(/Type a city or a region/)
    expect(within(form).getByText(/They count for interviews planned from now on/)).toBeInTheDocument()
  })

  it('closes the form without saving', async () => {
    const { api, user } = await setup()
    const form = await openEditor(user)
    await user.click(within(form).getByRole('button', { name: 'Back' }))
    expect(screen.queryByRole('form', { name: 'Working Schedule' })).not.toBeInTheDocument()
    expect(api.schedule.work_end).toBe('18:00')
  })
})

describe('holidays, short days and working days', () => {
  const NEXT_TUESDAY = addDays(NEXT_MONDAY, 1)
  const key = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

  it('marks a holiday on the calendar with its name and fills the whole column', async () => {
    await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
      api.schedule = {
        ...api.schedule,
        special_days: [{ day: key(NEXT_TUESDAY), name: 'Deneme Bayramı', kind: 'holiday', ends_at: null, official: false }],
      }
    })
    await screen.findByRole('button', { name: /^C-1001,/ })
    expect(screen.getAllByText('Deneme Bayramı').length).toBeGreaterThan(0)
    expect(document.querySelectorAll('.cal-off.holiday')).toHaveLength(1)
  })

  it('draws the end of a short day as a band from its end time', async () => {
    await setup(async (api) => {
      await sentInvitation(api, 'C-1001', TUESDAY)
      api.schedule = {
        ...api.schedule,
        special_days: [{ day: key(NEXT_TUESDAY), name: 'Arife', kind: 'short', ends_at: '13:00', official: false }],
      }
    })
    await screen.findByRole('button', { name: /^C-1001,/ })
    expect(document.querySelectorAll('.cal-off.holiday')).toHaveLength(0)
    expect(screen.getAllByText('Arife').length).toBeGreaterThan(0)
  })

  it('adds a short day through the form and shows it on the calendar', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', TUESDAY))
    await screen.findByRole('button', { name: /^C-1001,/ })
    await user.click(screen.getByRole('button', { name: 'Add a holiday or short day' }))
    const card = screen.getByRole('region', { name: 'Holidays and Short Days' })
    const form = within(card).getByRole('form', { name: 'Add the day' })
    await user.type(within(form).getByLabelText('Date'), key(addDays(NEXT_MONDAY, 3)))
    await user.type(within(form).getByLabelText('Name'), 'Yarım gün')
    await user.selectOptions(within(form).getByLabelText('Kind'), 'short')
    await user.type(within(form).getByLabelText('Ends at'), '13:00')
    await user.click(within(form).getByRole('button', { name: 'Add the day' }))
    expect(await screen.findByText('The day was added.')).toBeInTheDocument()
    expect(api.schedule.special_days.map((d) => d.name)).toContain('Yarım gün')
    expect(screen.queryByRole('form', { name: 'Add the day' })).not.toBeInTheDocument()
    // The day is not in a list: it shows in the header of its day.
    expect(screen.getByRole('button', { name: 'Yarım gün' })).toBeInTheDocument()
  })

  it('opens a day of its own from the calendar and removes it', async () => {
    const { api, user } = await setup(async (a) => {
      await sentInvitation(a, 'C-1001', TUESDAY)
      a.schedule = {
        ...a.schedule,
        special_days: [{ day: key(NEXT_TUESDAY), name: 'Köprü', kind: 'holiday', ends_at: null, official: false }],
      }
    })
    await user.click(await screen.findByRole('button', { name: 'Köprü' }))
    const card = await screen.findByRole('dialog', { name: 'Köprü' })
    expect(within(card).getByText('Holiday')).toBeInTheDocument()
    expect(within(card).queryByText('Official')).not.toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Remove Köprü' }))
    expect(await screen.findByText('The day was removed.')).toBeInTheDocument()
    expect(api.schedule.special_days).toEqual([])
    expect(screen.queryByRole('dialog', { name: 'Köprü' })).not.toBeInTheDocument()
  })

  it('shows an official day locked, with no way to remove it', async () => {
    const { user } = await setup(async (a) => {
      await sentInvitation(a, 'C-1001', TUESDAY)
      a.schedule = {
        ...a.schedule,
        special_days: [{ day: key(NEXT_TUESDAY), name: 'Resmi Gün', kind: 'holiday', ends_at: null, official: true }],
      }
    })
    await user.click(await screen.findByRole('button', { name: 'Resmi Gün' }))
    const card = await screen.findByRole('dialog', { name: 'Resmi Gün' })
    expect(within(card).getByText('Official')).toBeInTheDocument()
    expect(within(card).getByText(/locked: it cannot be changed or removed/)).toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: /^Remove/ })).not.toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog', { name: 'Resmi Gün' })).not.toBeInTheDocument()
  })

  it('names an official day in the language of the screen', async () => {
    const official = (name_en: string) => ({
      day: key(NEXT_TUESDAY),
      name: 'Cumhuriyet Bayramı',
      name_en,
      kind: 'holiday' as const,
      ends_at: null,
      official: true,
    })
    const prepare = (name_en: string) => async (a: FakeApi) => {
      await sentInvitation(a, 'C-1001', TUESDAY)
      a.schedule = { ...a.schedule, special_days: [official(name_en)] }
    }
    const english = await setup(prepare('Republic Day'))
    expect(await screen.findByRole('button', { name: 'Republic Day' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cumhuriyet Bayramı' })).not.toBeInTheDocument()
    await english.user.click(screen.getByRole('button', { name: 'Republic Day' }))
    expect(await screen.findByRole('dialog', { name: 'Republic Day' })).toBeInTheDocument()
  })

  it('shows the stored name when there is no English one', async () => {
    const { user } = await setup(async (a) => {
      await sentInvitation(a, 'C-1001', TUESDAY)
      a.schedule = {
        ...a.schedule,
        special_days: [
          { day: key(NEXT_TUESDAY), name: 'Neujahr', name_en: '', kind: 'holiday', ends_at: null, official: true },
        ],
      }
    })
    await user.click(await screen.findByRole('button', { name: 'Neujahr' }))
    expect(await screen.findByRole('dialog', { name: 'Neujahr' })).toBeInTheDocument()
  })

  it('shows the Turkish name when the screen is Turkish', async () => {
    await setup(
      async (a) => {
        await sentInvitation(a, 'C-1001', TUESDAY, 'tr')
        a.schedule = {
          ...a.schedule,
          special_days: [
            {
              day: key(NEXT_TUESDAY),
              name: 'Cumhuriyet Bayramı',
              name_en: 'Republic Day',
              kind: 'holiday',
              ends_at: null,
              official: true,
            },
          ],
        }
      },
      { lang: 'tr' },
    )
    expect(await screen.findByRole('button', { name: 'Cumhuriyet Bayramı' })).toBeInTheDocument()
  })

  it('hides the end time of a holiday and asks for it on a short day', async () => {
    const { user } = await setup()
    await user.click(await screen.findByRole('button', { name: 'Add a holiday or short day' }))
    const card = screen.getByRole('region', { name: 'Holidays and Short Days' })
    expect(within(card).queryByLabelText('Ends at')).not.toBeInTheDocument()
    await user.selectOptions(within(card).getByLabelText('Kind'), 'short')
    expect(within(card).getByLabelText('Ends at')).toBeRequired()
  })


  it('shows the working days and saves a changed week', async () => {
    const { api, user } = await setup()
    const card = await screen.findByRole('region', { name: 'Interview Calendar' })
    expect(within(card).getByLabelText('Working days: Mon–Fri')).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Change the working schedule' }))
    const form = screen.getByRole('form', { name: 'Working Schedule' })
    await user.click(within(form).getByRole('checkbox', { name: 'Sat' }))
    await user.click(within(form).getByRole('button', { name: 'Save the schedule' }))
    expect(await screen.findByText('The working schedule was saved.')).toBeInTheDocument()
    expect(api.schedule.work_days).toEqual([1, 2, 3, 4, 5, 6])
    expect(within(card).getByLabelText('Working days: Mon–Sat')).toBeInTheDocument()
  })

  it('does not save a week with no working day, and says why', async () => {
    const { api, user } = await setup(undefined, { lang: 'tr' })
    await user.click(await screen.findByRole('button', { name: 'Çalışma düzenini değiştirin' }))
    const form = screen.getByRole('form', { name: 'Çalışma Düzeni' })
    for (const box of within(form).getAllByRole('checkbox')) {
      if ((box as HTMLInputElement).checked) await user.click(box)
    }
    await user.click(within(form).getByRole('button', { name: 'Düzeni kaydedin' }))
    expect(await screen.findByText('İşlem başarısız oldu: En az bir çalışma günü gerekir.')).toBeInTheDocument()
    expect(api.schedule.work_days).toEqual([1, 2, 3, 4, 5])
  })

  it('shows the refusal of a holiday in the language of the screen', async () => {
    const { api, user } = await setup(
      async (a) => {
        await sentInvitation(a, 'C-1001', TUESDAY, 'tr')
      },
      { lang: 'tr' },
    )
    const card = await openFull(user, 'C-1001', 'Yeniden planlayın')
    api.refuse = 'the meeting falls on a holiday (Zafer Bayramı)'
    await user.click(within(card).getByRole('button', { name: 'Değişikliği kuyruğa ekleyin' }))
    expect(await screen.findByText('İşlem başarısız oldu: Görüşme tatil gününe (Zafer Bayramı) konamaz.')).toBeInTheDocument()
  })
})

describe('the official holidays', () => {
  const FUTURE = (days: number) => {
    const d = addDays(NEXT_MONDAY, days)
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  }

  it('cannot be replaced by a day added on the same date, and the server says why', async () => {
    const { api, user } = await setup(
      async (a) => {
        a.schedule = {
          ...a.schedule,
          special_days: [{ day: FUTURE(20), name: 'Resmi Gün', kind: 'holiday', ends_at: null, official: true }],
        }
      },
      { lang: 'tr' },
    )
    await user.click(await screen.findByRole('button', { name: 'Tatil ya da kısa gün ekleyin' }))
    const card = screen.getByRole('region', { name: 'Tatiller ve Kısa Günler' })
    const form = within(card).getByRole('form', { name: 'Günü ekleyin' })
    await user.type(within(form).getByLabelText('Tarih'), FUTURE(20))
    await user.type(within(form).getByLabelText('Ad'), 'Başka')
    await user.click(within(form).getByRole('button', { name: 'Günü ekleyin' }))
    expect(
      await screen.findByText('İşlem başarısız oldu: Resmi ve dini tatiller değiştirilemez ve silinemez.'),
    ).toBeInTheDocument()
    expect(api.schedule.special_days.map((d) => d.name)).toEqual(['Resmi Gün'])
  })
})

describe('the nearest free time', () => {
  it('is asked for with the wanted time and the interview being moved, and can be taken', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', TUESDAY))
    api.suggestion = new Date(addDays(NEXT_MONDAY, 2).setHours(14, 30, 0, 0)).toISOString()
    const card = await openFull(user, 'C-1001', 'Reschedule')
    await user.click(within(card).getByRole('button', { name: 'Find the nearest free time' }))
    expect(await within(card).findByText(/Nearest free time: .*14:30–15:15/)).toBeInTheDocument()
    expect(api.suggests).toHaveLength(1)
    expect(api.suggests[0]).toMatchObject({ minutes: 45, interview_id: 1 })
    expect(api.suggests[0].starts_at).toBe(new Date(TUESDAY).toISOString())
    await user.click(within(card).getByRole('button', { name: 'Use this time' }))
    expect(startOf(card)).toBe(
      `${addDays(NEXT_MONDAY, 2).getFullYear()}-${String(addDays(NEXT_MONDAY, 2).getMonth() + 1).padStart(2, '0')}-${String(addDays(NEXT_MONDAY, 2).getDate()).padStart(2, '0')}T14:30`,
    )
  })

  it('says so when there is no free time in two weeks', async () => {
    const { user } = await setup((a) => sentInvitation(a, 'C-1001', TUESDAY))
    const card = await openFull(user, 'C-1001', 'Reschedule')
    await user.click(within(card).getByRole('button', { name: 'Find the nearest free time' }))
    expect(await within(card).findByText('No free time in the next two weeks.')).toBeInTheDocument()
  })

  it('is asked for by itself after the server refuses a time', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', TUESDAY))
    api.suggestion = new Date(addDays(NEXT_MONDAY, 3).setHours(15, 0, 0, 0)).toISOString()
    const card = await openFull(user, 'C-1001', 'Reschedule')
    expect(api.suggests).toHaveLength(0)
    api.refuse = 'the meeting overlaps another interview (C-1002 10:00-10:45)'
    await user.click(within(card).getByRole('button', { name: 'Add the change to the queue' }))
    expect(
      await screen.findByText('The action failed: The interview overlaps another interview (C-1002 10:00-10:45).'),
    ).toBeInTheDocument()
    expect(await within(card).findByText(/Nearest free time: .*15:00–15:45/)).toBeInTheDocument()
    expect(api.suggests).toHaveLength(1)
  })
})

describe('a crowded slot', () => {
  it('draws three meetings and lists the rest of the day behind a +N button', async () => {
    const { user } = await setup(async (api) => {
      for (const code of ['C-1001', 'C-1002', 'C-1003', 'C-1004', 'C-1005']) await sentInvitation(api, code, TUESDAY)
    })
    await screen.findByRole('button', { name: /^C-1001,/ })
    expect(screen.queryByRole('button', { name: /^C-1004,/ })).not.toBeInTheDocument()
    const more = screen.getByRole('button', { name: '+2' })
    await user.click(more)
    const list = screen.getByRole('group', { name: 'Interviews of the day' })
    await user.click(within(list).getByRole('button', { name: /C-1005/ }))
    expect(await screen.findByRole('dialog', { name: 'C-1005' })).toBeInTheDocument()
  })
})

describe('the time of an interview', () => {
  it('writes the day, then the hours once: the start is not shown twice', async () => {
    const { user } = await setup((a) => sentInvitation(a, 'C-1001', SOON))
    const card = await pick(user, 'C-1001')
    const line = card.querySelector('.peek-when')?.textContent ?? ''
    expect(line).toMatch(/^[A-Za-z]+, [A-Za-z]+ \d+ · \d{2}:\d{2}–\d{2}:\d{2}$/)
    const start = new Intl.DateTimeFormat('en', { hour: '2-digit', hourCycle: 'h23', minute: '2-digit' }).format(new Date(SOON))
    expect(line.split(start).length - 1).toBe(1)
  })
})

// An invitation with an online address (no place typed), sent.
async function onlineInvitation(api: FakeApi, pseudonym: string, startsAt: string) {
  const made = await api.requestApproval({
    pseudonym,
    reason: 'first interview',
    starts_at: startsAt,
    minutes: 45,
    location: '',
    online: true,
    language: 'en',
  })
  await api.decide(made.id, true, 'Reviewer')
  await api.sendInvitation(made.id)
  return made
}

describe('the online meeting address', () => {
  it('shows an address of the public service as a link', async () => {
    const { user } = await setup((a) => onlineInvitation(a, 'C-1001', SOON))
    const card = await pick(user, 'C-1001')
    const link = within(card).getByRole('link', { name: /^https:\/\/meet\.jit\.si\// })
    expect(link).toHaveAttribute('target', '_blank')
    expect(within(card).queryByText(/signs in with a Google or GitHub account/)).not.toBeInTheDocument()
  })

  it('turns the online box off and says why when no server is set', async () => {
    const { api, user } = await setup(async (a) => {
      a.schedule.online_meetings = false
      await sentInvitation(a, 'C-1001', SOON)
    })
    const card = await openFull(user, 'C-1001', 'Reschedule')
    const box = within(card).getByRole('checkbox', { name: 'Online interview: the address is made for you' })
    expect(box).toBeDisabled()
    expect(box).not.toBeChecked()
    expect(within(card).getByText(/Online interviews are off/)).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Add the change to the queue' }))
    await screen.findByText('The new time for C-1001 is in the approval queue.')
    expect(api.approvals[1].location).toBe('Room 4')
  })

  it('starts the move form without the old address and asks for a new one', async () => {
    const { api, user } = await setup((a) => onlineInvitation(a, 'C-1001', SOON))
    const first = api.approvals[0].location
    const card = await openFull(user, 'C-1001', 'Reschedule')
    expect(within(card).getByLabelText('Place (optional)')).toHaveValue('')
    expect(
      within(card).getByRole('checkbox', { name: 'Online interview: the address is made for you' }),
    ).toBeChecked()
    await user.click(within(card).getByRole('button', { name: 'Add the change to the queue' }))
    await screen.findByText('The new time for C-1001 is in the approval queue.')
    const moved = api.approvals[1]
    expect(moved.location).toMatch(/^https:\/\/meet\.jit\.si\//)
    expect(moved.location).not.toBe(first)
  })

  it('keeps a typed place in the move form and sends no address', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', SOON))
    const card = await openFull(user, 'C-1001', 'Reschedule')
    expect(within(card).getByLabelText('Place (optional)')).toHaveValue('Room 4')
    await user.click(within(card).getByRole('button', { name: 'Add the change to the queue' }))
    await screen.findByText('The new time for C-1001 is in the approval queue.')
    expect(api.approvals[1].location).toBe('Room 4')
  })
})

describe('the interview room on our own server', () => {
  // A fake server whose rooms are on our own meeting server.
  async function ownServerSetup(startsAt: string, opensAt?: string) {
    const api = new FakeApi()
    api.server = 'https://meet.example.test:8443'
    if (opensAt) api.hostOpensAt = opensAt
    await onlineInvitation(api, 'C-1001', startsAt)
    await sentInvitation(api, 'C-1002', WEDNESDAY)
    const tab = { opener: 'x', close: () => undefined, location: { href: '' } }
    const spy = vi.spyOn(window, 'open').mockImplementation(() => tab as unknown as Window)
    renderWithProviders(<Interviews api={api} />)
    return { api, tab, spy, user: userEvent.setup() }
  }

  it('shows no address and no sign-in note, but a button', async () => {
    const { user, spy } = await ownServerSetup(TUESDAY)
    const card = await pick(user, 'C-1001')
    expect(within(card).getByText('Online interview')).toBeInTheDocument()
    expect(within(card).getByText(/You become the moderator/)).toBeInTheDocument()
    expect(within(card).queryByRole('link', { name: /meet\.example/ })).not.toBeInTheDocument()
    expect(within(card).queryByText(/Google or GitHub/)).not.toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Open the interview room' })).toBeInTheDocument()
    spy.mockRestore()
  })

  it('opens the room in a new tab with the host link, kept nowhere', async () => {
    const { api, user, tab, spy } = await ownServerSetup(TUESDAY, new Date(Date.now() - 60_000).toISOString())
    const card = await pick(user, 'C-1001')
    await user.click(within(card).getByRole('button', { name: 'Open the interview room' }))
    await waitFor(() => expect(tab.location.href).toMatch(/^https:\/\/meet\.example\.test:8443\/room-1-.*\?jwt=fake-host-token$/))
    expect(spy).toHaveBeenCalledWith('about:blank', '_blank')
    expect(tab.opener).toBeNull()
    expect(api.hostLinkCalls).toEqual([1])
    // The token is not written anywhere on the page.
    expect(document.body.textContent).not.toContain('fake-host-token')
    spy.mockRestore()
  })

  it('offers no room once it has closed', async () => {
    const api = new FakeApi()
    api.server = 'https://meet.example.test:8443'
    await onlineInvitation(api, 'C-1001', TUESDAY)
    api.roomClosesAt = new Date(Date.now() - 60_000).toISOString()
    renderWithProviders(<Interviews api={api} />)
    const card = await pick(userEvent.setup(), 'C-1001')
    expect(within(card).getByText(/The interview is over and the room is closed/)).toBeInTheDocument()
    expect(within(card).queryByText(/You become the moderator/)).not.toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: 'Open the interview room' })).not.toBeInTheDocument()
    expect(api.hostLinkCalls).toEqual([])
  })

  it('says when the room opens and opens no tab before that', async () => {
    const opens = new Date(Date.now() + 3_600_000).toISOString()
    const { user, tab, spy } = await ownServerSetup(TUESDAY, opens)
    const closed = vi.spyOn(tab, 'close')
    const card = await pick(user, 'C-1001')
    await user.click(within(card).getByRole('button', { name: 'Open the interview room' }))
    expect(await screen.findByText(/The room is not open yet\. It opens:/)).toBeInTheDocument()
    expect(tab.location.href).toBe('')
    expect(closed).toHaveBeenCalled()
    spy.mockRestore()
  })

  it('says so when the browser blocks the new tab', async () => {
    const { user, spy } = await ownServerSetup(TUESDAY, new Date(Date.now() - 60_000).toISOString())
    spy.mockImplementation(() => null)
    const card = await pick(user, 'C-1001')
    await user.click(within(card).getByRole('button', { name: 'Open the interview room' }))
    expect(await screen.findByText(/The browser blocked the new tab/)).toBeInTheDocument()
    spy.mockRestore()
  })

  it('has no room button for a public address', async () => {
    const api = new FakeApi()
    await onlineInvitation(api, 'C-1001', TUESDAY)
    renderWithProviders(<Interviews api={api} />)
    const user = userEvent.setup()
    const card = await pick(user, 'C-1001')
    expect(within(card).queryByRole('button', { name: 'Open the interview room' })).not.toBeInTheDocument()
    expect(within(card).getByRole('link', { name: /^https:\/\/meet\.jit\.si\// })).toBeInTheDocument()
  })
})

describe('moving an interview', () => {
  it('adds a reschedule to the approval queue and marks the interview as waiting', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', SOON))
    const card = await openFull(user, 'C-1001', 'Reschedule')
    const minutes = within(card).getByLabelText('Length (minutes)')
    await user.clear(minutes)
    await user.type(minutes, '30')
    await user.click(within(card).getByRole('button', { name: 'Add the change to the queue' }))
    expect(await screen.findByText('The new time for C-1001 is in the approval queue.')).toBeInTheDocument()
    const sent = api.approvals[1]
    expect(sent).toMatchObject({ action: 'reschedule', parent_id: 1, minutes: 30, status: 'pending' })
    // The window closed; the box of the meeting says the change waits.
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const box = await pick(user, 'C-1001')
    expect(within(box).getByText('Change waiting')).toBeInTheDocument()
    expect(within(box).getByText(/A new time is waiting in the approval queue/)).toBeInTheDocument()
    // While a change waits, no second one can be started.
    expect(within(box).queryByRole('button', { name: 'Reschedule' })).not.toBeInTheDocument()
    // The interview itself did not move: it is the approval that sends it.
    expect(api.sends).toEqual([1])
  })

  it('closes the form without asking for anything', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', SOON))
    const card = await openFull(user, 'C-1001', 'Reschedule')
    await user.click(within(card).getByRole('button', { name: 'Back' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(api.approvals).toHaveLength(1)
  })
})

describe('cancelling an interview', () => {
  it('asks first and does nothing when the person keeps it', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', SOON))
    const card = await openFull(user, 'C-1001', 'Propose cancellation')
    expect(within(card).getByText(/Cancel the interview with C-1001\?/)).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Keep it' }))
    expect(api.approvals).toHaveLength(1)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('adds a cancel to the approval queue after the question', async () => {
    const { api, user } = await setup((a) => sentInvitation(a, 'C-1001', SOON))
    const card = await openFull(user, 'C-1001', 'Propose cancellation')
    await user.click(within(card).getByRole('button', { name: 'Yes, propose cancellation' }))
    expect(await screen.findByText('The cancellation for C-1001 is in the approval queue.')).toBeInTheDocument()
    expect(api.approvals[1]).toMatchObject({ action: 'cancel', parent_id: 1, status: 'pending' })
    const box = await pick(user, 'C-1001')
    expect(within(box).getByText(/A cancellation is waiting in the approval queue/)).toBeInTheDocument()
  })

  it('leaves a cancelled interview off the calendar', async () => {
    await setup(async (api) => {
      const early = await sentInvitation(api, 'C-1001', TUESDAY)
      await sentInvitation(api, 'C-1002', WEDNESDAY)
      const cancel = await api.requestCancel(early.id)
      await api.decide(cancel.id, true, 'Reviewer')
      await api.sendInvitation(cancel.id)
    })
    expect(await screen.findByRole('button', { name: /^C-1002,/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^C-1001,/ })).not.toBeInTheDocument()
    expect(screen.getByText('1 interview')).toBeInTheDocument()
  })

  it('says when every interview was cancelled', async () => {
    await setup(async (api) => {
      const only = await sentInvitation(api, 'C-1001', TUESDAY)
      const cancel = await api.requestCancel(only.id)
      await api.decide(cancel.id, true, 'Reviewer')
      await api.sendInvitation(cancel.id)
    })
    expect(await screen.findByText(/every invitation sent was cancelled/)).toBeInTheDocument()
    expect(screen.queryByText(/No invitation has been sent yet/)).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Week calendar' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^C-1001,/ })).not.toBeInTheDocument()
  })

  it('keeps an interview whose cancellation still waits', async () => {
    await setup(async (api) => {
      const only = await sentInvitation(api, 'C-1001', TUESDAY)
      await api.requestCancel(only.id)
    })
    expect(await screen.findByRole('button', { name: /^C-1001,.*Change waiting$/ })).toBeInTheDocument()
  })
})

describe('a refusal of the API', () => {
  it('is shown in the language of the screen', async () => {
    const { api, user } = await setup(
      async (a) => {
        await sentInvitation(a, 'C-1001', SOON, 'tr')
      },
      { lang: 'tr' },
    )
    const card = await openFull(user, 'C-1001', 'İptal önerin')
    // Someone else asked for a change meanwhile.
    await api.requestCancel(1)
    await user.click(within(card).getByRole('button', { name: 'Evet, iptal önerin' }))
    expect(
      await screen.findByText('İşlem başarısız oldu: 1 numaralı görüşmenin bekleyen bir değişikliği var.'),
    ).toBeInTheDocument()
  })
})

describe('the approval queue with changes', () => {
  it('names a reschedule and a cancel and says what the preview is', async () => {
    const api = new FakeApi()
    await sentInvitation(api, 'C-1001', SOON)
    await api.requestReschedule(1, { starts_at: LATER, minutes: 30, location: 'B', online: false })
    renderWithProviders(<Approvals api={api} />)
    const user = userEvent.setup()
    // The reschedule waits, so it is the request open first.
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Reschedule', { selector: '.chip' })).toBeInTheDocument()
    expect(within(card).getByText('New time')).toBeInTheDocument()
    expect(within(card).getByText('E-mail preview')).toBeInTheDocument()
    // The sent invitation is the other request of the list.
    await user.click(screen.getByRole('button', { name: /^All/ }))
    const list = screen.getByRole('region', { name: 'Requests' })
    expect(within(list).getAllByRole('button', { name: /^C-1001/ })).toHaveLength(2)
  })
})

describe('the names and positions of the interviews', () => {
  // A sent invitation for a posting with a title, whose candidate has a name
  // in the fake identity store; the tab works as the recruiter.
  async function named(api: FakeApi) {
    api.postingTitles = { 'P-1': 'Backend Developer' }
    api.candidateNames = { 'C-1': 'Elif Kaya' }
    const made = await api.requestApproval({
      pseudonym: 'C-1',
      reason: 'first interview',
      starts_at: TUESDAY,
      minutes: 60,
      location: 'Room 4',
      online: false,
      language: 'en',
      posting_id: 'P-1',
    })
    await api.decide(made.id, true, 'Reviewer')
    await api.sendInvitation(made.id)
  }

  it('calls a meeting by the name and says the position', async () => {
    const { api, user } = await setup(named)
    const meeting = await screen.findByRole('button', { name: /^Elif Kaya,/ })
    expect(within(meeting).getByText('Backend Developer')).toBeInTheDocument()
    expect(api.shownTo).toContain('recruiter')
    await user.click(meeting)
    const box = await screen.findByRole('dialog', { name: 'Elif Kaya' })
    expect(within(box).getByRole('heading', { name: 'Elif Kaya' })).toBeInTheDocument()
    expect(within(box).getByText('First interview for the Backend Developer role')).toBeInTheDocument()
    // The code stays, small, for the card's link and the approval queue.
    expect(getByTip('Candidate code C-1', box)).toHaveTextContent('C-1')
  })

  it('writes the position phrase in Turkish', async () => {
    const { user } = await setup(named, { lang: 'tr' })
    await user.click(await screen.findByRole('button', { name: /^Elif Kaya,/ }))
    const box = await screen.findByRole('dialog', { name: 'Elif Kaya' })
    expect(within(box).getByText('Backend Developer pozisyonu için ilk görüşme')).toBeInTheDocument()
  })

  it('shows the manager the names and offers no change', async () => {
    const { api, user } = await setup(named, { role: 'manager' })
    await user.click(await screen.findByRole('button', { name: /^Elif Kaya,/ }))
    const box = await screen.findByRole('dialog', { name: 'Elif Kaya' })
    expect(api.shownTo).toContain('manager')
    expect(within(box).queryByRole('button', { name: 'Reschedule' })).not.toBeInTheDocument()
    expect(within(box).queryByRole('button', { name: 'Propose cancellation' })).not.toBeInTheDocument()
  })

  it('names no position for an invitation without a posting', async () => {
    const { user } = await setup((api) => sentInvitation(api, 'C-2', TUESDAY))
    await user.click(await screen.findByRole('button', { name: /^C-2,/ }))
    const box = await screen.findByRole('dialog', { name: 'C-2' })
    expect(within(box).queryByText(/role$/)).not.toBeInTheDocument()
    expect(within(box).getByText('First interview')).toBeInTheDocument()
  })
})
