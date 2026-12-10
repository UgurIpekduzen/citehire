import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect } from 'react'
import { Route, Routes } from 'react-router'
import { describe, expect, it } from 'vitest'
import { ApiError, type Posting } from '../api/client'
import { usePosting } from '../posting/context'
import { FakeApi, renderWithProviders } from '../test/render'
import { Job } from './Job'

const POSTING = `We need a backend engineer.
Required: Python, 3 years; SQL. Preferred: Docker.`

function setup(prepare?: (api: FakeApi) => void, options: { posting?: string | null } = {}) {
  const api = new FakeApi()
  prepare?.(api)
  const user = userEvent.setup()
  renderWithProviders(
    <Routes>
      <Route path="/" element={<Job api={api} />} />
      <Route path="/shortlist" element={<p>the shortlist</p>} />
    </Routes>,
    options,
  )
  return { api, user }
}

async function extract(user: ReturnType<typeof userEvent.setup>, text = POSTING) {
  await user.click(screen.getByLabelText('Job description'))
  await user.paste(text)
  await user.click(screen.getByRole('button', { name: 'Extract requirements' }))
}

// The requirements card: the text of the posting above it marks the same
// words, so a name is looked for inside the card.
function list() {
  return within(screen.getByRole('region', { name: 'Extracted Requirements' }))
}

describe('the job screen', () => {
  it('extracts the requirements and shows them by importance with the weights', async () => {
    const { api, user } = setup()
    await extract(user)
    expect(await screen.findByText('Python, at least 3 years')).toBeInTheDocument()
    expect(screen.getByText(/Required · \d+ · weight 2/)).toBeInTheDocument()
    expect(screen.getByText(/Preferred · \d+ · weight 1/)).toBeInTheDocument()
    expect(list().getByText('Docker')).toBeInTheDocument()
    expect(api.postingUploads).toEqual([POSTING])
    expect(screen.getByText('Not approved yet')).toBeInTheDocument()
  })

  it('shows every requirement with the words it was read from', async () => {
    const { user } = setup()
    await extract(user)
    await screen.findByText('Python, at least 3 years')
    // None sits behind a scroll: both groups are drawn in full.
    expect(document.querySelector('.scroll-y')).toBeNull()
    expect(list().getByText('“Python, 3 years”')).toBeInTheDocument()
    await user.type(screen.getByLabelText('New requirement'), 'Kubernetes')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(list().getByText('Added by hand')).toBeInTheDocument()
  })

  it('asks for a text before sending anything', async () => {
    const { api, user } = setup()
    await user.click(screen.getByRole('button', { name: 'Extract requirements' }))
    expect(await screen.findByText('Write the job description first.')).toBeInTheDocument()
    expect(api.postingUploads).toHaveLength(0)
  })

  it('lets the person remove, change and add requirements', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')

    await user.click(screen.getByRole('button', { name: 'Remove the SQL requirement' }))
    expect(list().queryByText('SQL')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Make the Docker requirement required' }))
    const required = screen.getByText(/Required · \d+ · weight 2/).parentElement as HTMLElement
    expect(within(required).getByText('Docker')).toBeInTheDocument()
    // The group stays on the screen and says that it is empty.
    expect(list().getByText('No requirements in this group.')).toBeInTheDocument()

    await user.type(screen.getByLabelText('New requirement'), 'Kubernetes')
    await user.selectOptions(screen.getByLabelText('Importance'), 'preferred')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    const preferred = screen.getByText(/Preferred · \d+ · weight 1/).parentElement as HTMLElement
    expect(within(preferred).getByText('Kubernetes')).toBeInTheDocument()
  })

  it('offers to extract again when none is left', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')
    expect(screen.queryByRole('button', { name: 'Extract the requirements again' })).not.toBeInTheDocument()
    for (const button of screen.getAllByRole('button', { name: /^Remove the .* requirement$/ })) {
      await user.click(button)
    }
    await user.click(await screen.findByRole('button', { name: 'Extract the requirements again' }))
    expect(await list().findByText('SQL')).toBeInTheDocument()
  })

  it('says when a long list will slow the scan', async () => {
    const { user } = setup((api) => {
      api.extracted = Array.from({ length: 26 }, (_, i) => ({
        skill: `Skill ${i}`,
        importance: 'required' as const,
        min_years: null,
        quote: 'Python',
      }))
    })
    await extract(user)
    expect(await screen.findByText(/^The list has 26 requirements\./)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove the Skill 0 requirement' }))
    expect(screen.queryByText(/^The list has/)).not.toBeInTheDocument()
  })

  it('does not take the same requirement twice', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')
    await user.type(screen.getByLabelText('New requirement'), 'sql')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    expect(await screen.findByText('“sql” is already in the list.')).toBeInTheDocument()
  })

  it('sends the confirmed list and goes to the shortlist', async () => {
    const { api, user } = setup()
    await extract(user)
    await list().findByText('SQL')
    await user.click(screen.getByRole('button', { name: 'Remove the Docker requirement' }))
    await user.type(screen.getByLabelText('New requirement'), 'Kubernetes')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await user.click(screen.getByRole('button', { name: 'Approve and create the shortlist' }))
    expect(await screen.findByText('the shortlist')).toBeInTheDocument()
    expect(api.confirmed).toHaveLength(1)
    expect(api.confirmed[0].map((i) => [i.skill, i.importance])).toEqual([
      ['Python', 'required'],
      ['SQL', 'required'],
      ['Kubernetes', 'required'],
    ])
    // The words of the posting go back with what was extracted; an added one has none.
    expect(api.confirmed[0][0].quote).toBe('Python, 3 years')
    expect(api.confirmed[0][2].quote).toBeNull()
  })

  it('cannot be approved without a requirement', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')
    for (const skill of ['Python', 'SQL', 'Docker']) {
      await user.click(screen.getByRole('button', { name: `Remove the ${skill} requirement` }))
    }
    expect(screen.getByRole('button', { name: 'Approve and create the shortlist' })).toBeDisabled()
    expect(screen.getByText(/No requirements yet/)).toBeInTheDocument()
  })

  it('shows what was left out as protected, with the reason, in the language', async () => {
    const { user } = setup((api) => {
      api.excluded = [
        { skill: 'male candidates', categories: ['gender', 'military_service'], quote: 'Male candidates preferred' },
      ]
    })
    await extract(user)
    expect(await screen.findByText('We did not include this statement in the evaluation')).toBeInTheDocument()
    expect(
      screen.getByText(/“Male candidates preferred” contains protected attributes \(gender, military service status\)/),
    ).toBeInTheDocument()
  })

  it('is written in Turkish too, reason included', async () => {
    const api = new FakeApi()
    api.excluded = [
      { skill: 'male candidates', categories: ['gender', 'military_service'], quote: 'Male candidates preferred' },
    ]
    const user = userEvent.setup()
    renderWithProviders(<Job api={api} />, { lang: 'tr' })
    await user.click(screen.getByLabelText('İş tanımı'))
    await user.paste(POSTING)
    await user.click(screen.getByRole('button', { name: 'Gereksinimleri çıkarın' }))
    expect(await screen.findByText('Bu ifadeyi değerlendirmeye almadık')).toBeInTheDocument()
    expect(screen.getByText(/cinsiyet, askerlik durumu/)).toBeInTheDocument()
    expect(screen.getByText(/Zorunlu · \d+ · ağırlık 2/)).toBeInTheDocument()
    expect(screen.getByText('Python, en az 3 yıl')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Onaylayın ve kısa listeyi oluşturun' }),
    ).toBeInTheDocument()
  })

  it('shows the API’s refusal of a protected requirement the person added', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')
    await user.type(screen.getByLabelText('New requirement'), 'male only')
    await user.click(screen.getByRole('button', { name: 'Add' }))
    await user.click(screen.getByRole('button', { name: 'Approve and create the shortlist' }))
    expect(await screen.findByText(/touches a protected attribute/)).toBeInTheDocument()
    expect(screen.queryByText('the shortlist')).not.toBeInTheDocument()
  })

  it('lists what the checks dropped', async () => {
    const { user } = setup((api) => {
      api.dropped = [{ skill: 'Rust', reason: 'quote is not in the posting' }]
    })
    await extract(user)
    expect(
      await screen.findByText('1 items dropped because they could not be verified'),
    ).toBeInTheDocument()
    expect(screen.getByText('Rust: quote is not in the posting')).toBeInTheDocument()
  })

  it('opens an earlier posting with its text and its approval', async () => {
    const api = new FakeApi()
    await api.uploadPosting('an earlier posting')
    await api.confirmRequirements('P-1', [{ skill: 'Go', importance: 'required', min_years: null }])
    const user = userEvent.setup()
    renderWithProviders(<Job api={api} />)
    const picker = await screen.findByLabelText('Earlier jobs')
    await user.selectOptions(picker, 'P-1')
    expect(await list().findByText('Go')).toBeInTheDocument()
    expect(screen.getByRole('document', { name: 'Job description' })).toHaveTextContent('an earlier posting')
    expect(screen.getByText('Approved')).toBeInTheDocument()
  })

  it('opens the shortlist of an approved list without approving again', async () => {
    const api = new FakeApi()
    await api.uploadPosting('an earlier posting')
    await api.confirmRequirements('P-1', [{ skill: 'Go', importance: 'required', min_years: null }])
    const user = userEvent.setup()
    renderWithProviders(
      <Routes>
        <Route path="/" element={<Job api={api} />} />
        <Route path="/shortlist" element={<p>the shortlist</p>} />
      </Routes>,
    )
    await user.selectOptions(await screen.findByLabelText('Earlier jobs'), 'P-1')
    await list().findByText('Go')
    await user.click(screen.getByRole('button', { name: 'Open the shortlist' }))
    expect(await screen.findByText('the shortlist')).toBeInTheDocument()
    expect(api.confirmed).toHaveLength(1)
  })

  it('marks the requirements in the text and lights the one pointed at', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')
    const doc = screen.getByRole('document', { name: 'Job description' })
    const marks = [...doc.querySelectorAll('mark')]
    expect(marks.map((m) => [m.textContent, m.classList.contains('pref')])).toEqual([
      ['Python, 3 years', false],
      ['SQL', false],
      ['Docker', true],
    ])
    await user.hover(list().getByText('SQL'))
    expect(marks[1]).toHaveClass('current')
    await user.unhover(list().getByText('SQL'))
    expect(marks[1]).not.toHaveClass('current')
  })

  it('opens the text for editing and extracts again from it', async () => {
    const { api, user } = setup()
    await extract(user)
    await list().findByText('SQL')
    await user.click(screen.getByRole('button', { name: 'Edit the text' }))
    const box = screen.getByLabelText('Job description')
    expect(box).toHaveValue(POSTING)
    await user.type(box, ' Also Go.')
    await user.click(screen.getByRole('button', { name: 'Extract the requirements again' }))
    expect(api.postingUploads).toEqual([POSTING, `${POSTING} Also Go.`])
    expect(await screen.findByRole('document', { name: 'Job description' })).toBeInTheDocument()
  })

  it('gives up an edit and starts a new posting', async () => {
    const { user } = setup()
    await extract(user)
    await list().findByText('SQL')
    await user.click(screen.getByRole('button', { name: 'Edit the text' }))
    await user.type(screen.getByLabelText('Job description'), ' more')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByRole('document', { name: 'Job description' })).toHaveTextContent(/Docker\.$/)
    await user.click(screen.getByRole('button', { name: 'New job' }))
    expect(screen.getByLabelText('Job description')).toHaveValue('')
    expect(screen.getByText(/No requirements yet/)).toBeInTheDocument()
  })

  it('shows the pool size and says when the pool is empty', async () => {
    setup()
    expect(await screen.findByText('The pool is empty: add CVs first.')).toBeInTheDocument()
  })

  it('says so when the API cannot be reached', async () => {
    const api = new FakeApi()
    api.unreachable = true
    renderWithProviders(<Job api={api} />)
    await waitFor(() =>
      expect(screen.getByText(/The API cannot be reached/)).toBeInTheDocument(),
    )
  })
})

// Puts a shortlist in the memory of the screens, as if it had been read.
function Seed({ id }: { id: string }) {
  const { snapshots } = usePosting()
  useEffect(() => {
    snapshots.set({
      postingId: id,
      posting: {} as Posting,
      ranking: { posting_id: id, applicants: 0, candidates: [] },
    })
  }, [snapshots, id])
  return null
}

// What the memory holds for a posting, shown as text.
function Memory({ id }: { id: string }) {
  const { snapshots } = usePosting()
  return <p>{snapshots.get(id) ? 'a shortlist is kept' : 'no shortlist is kept'}</p>
}

describe('the shortlist kept for a posting', () => {
  it('is dropped when the requirements are approved, so the new scan shows as it runs', async () => {
    const api = new FakeApi()
    const user = userEvent.setup()
    renderWithProviders(
      <Routes>
        <Route
          path="/"
          element={
            <>
              <Seed id="P-1" />
              <Job api={api} />
            </>
          }
        />
        <Route path="/shortlist" element={<Memory id="P-1" />} />
      </Routes>,
    )
    await extract(user)
    await user.click(await screen.findByRole('button', { name: 'Approve and create the shortlist' }))
    expect(await screen.findByText('no shortlist is kept')).toBeInTheDocument()
  })
})

describe('alternatives on the job screen', () => {
  const grouped = (api: FakeApi) => {
    const upload = api.uploadPosting.bind(api)
    api.uploadPosting = async (text: string) => {
      const made = await upload(text)
      return {
        ...made,
        requirements: made.requirements.map((r, at) => (at < 2 ? { ...r, group: 'alt-1' } : r)),
      }
    }
  }

  it('frames them as one and sends the group back', async () => {
    const { api, user } = setup(grouped)
    await extract(user)
    expect(await list().findByText('One is enough')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Approve/ }))
    await waitFor(() => expect(api.confirmed).toHaveLength(1))
    expect(api.confirmed[0].map((i) => i.group)).toEqual(['alt-1', 'alt-1', undefined])
  })

  it('separates them on request', async () => {
    const { user } = setup(grouped)
    await extract(user)
    await user.click(await list().findByRole('button', { name: /separate requirements/ }))
    expect(list().queryByText('One is enough')).not.toBeInTheDocument()
  })
})

describe('a posting read in the cloud', () => {
  const on = () => {
    const api = new FakeApi()
    api.cloud = { enabled: true, has_key: true, model: 'gpt-test', paused: false }
    return api
  }

  it('asks to sign in before it can be uploaded', async () => {
    renderWithProviders(<Job api={on()} />, { token: null })
    expect(await screen.findByText(/Cloud reading costs money/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Extract requirements' })).toBeDisabled()
    expect(screen.getByText(/open the sign-in link/)).toBeInTheDocument()
  })

  it('asks again when the key is refused', async () => {
    const api = on()
    api.uploadPosting = async () => {
      throw new ApiError(401, 'the approval endpoints need the API token')
    }
    const user = userEvent.setup()
    renderWithProviders(<Job api={api} />)
    await user.type(screen.getByLabelText('Job description'), 'We need Python.')
    await user.click(screen.getByRole('button', { name: 'Extract requirements' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/not accepted/)
  })

  it('asks for none while the local model reads', async () => {
    renderWithProviders(<Job api={new FakeApi()} />, { token: null })
    expect(await screen.findByRole('button', { name: 'Extract requirements' })).toBeEnabled()
    expect(screen.queryByText('Not signed in on this browser')).not.toBeInTheDocument()
  })
})
