import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { ApiError, MAX_TEXT_CHARS } from '../api/client'
import { SAMPLE_CVS, sampleFiles } from '../test/sampleCvs'
import { FakeApi, renderWithProviders, getByTip, findByTip } from '../test/render'
import { FILES, addFiles, openPanel, sendListed } from '../test/pool'
import { Pool } from './Pool'

const CV = `Ayşe Örnek
ayse.ornek@example.com | +90 532 000 00 01

Backend developer, 5 years. Python and PostgreSQL.`

function setup() {
  const api = new FakeApi()
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />, { api })
  return { api, user }
}

// A picture whose text the stand-in reading model gives back as it is.
const picture = (text: string, name = 'cv.png') =>
  new File([text], name, { type: 'image/png' })

async function addCv(user: ReturnType<typeof userEvent.setup>, text = CV) {
  await addFiles(user, picture(text))
}

async function inspect(user: ReturnType<typeof userEvent.setup>, pseudonym: string) {
  await user.click(
    screen.getByRole('button', { name: `Inspect the anonymous text of candidate ${pseudonym}` }),
  )
}

describe('the CV pool screen', () => {
  it('starts with an empty pool and says so', async () => {
    setup()
    expect(await screen.findByText(/The pool is empty/)).toBeInTheDocument()
  })

  it('shows an added CV by its pseudonym', async () => {
    const { user } = setup()
    await addCv(user)
    expect(await screen.findByText('1 CVs added.')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Inspect the anonymous text of candidate C-1000' }),
    ).toBeInTheDocument()
  })

  it('shows no identity on the screen once the CV is in', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const shown = await screen.findByText(/Backend developer, 5 years/)
    expect(shown.textContent).toContain('name hidden')
    const page = document.body.textContent ?? ''
    for (const value of ['Ayşe', 'Örnek', 'ayse.ornek@example.com', '532 000 00 01']) {
      expect(page).not.toContain(value)
    }
    // The page has no box to paste a CV text into.
    expect(screen.queryByLabelText('CV text')).not.toBeInTheDocument()
  })

  it('shows what the agent sees when a candidate is chosen', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const content = await screen.findByText(/Backend developer, 5 years/)
    expect(content).toHaveAttribute('translate', 'no')
  })

  it('says the identity is kept apart from the agent', async () => {
    setup()
    expect(await screen.findByText(/the agent sees only the anonymous content/)).toBeInTheDocument()
  })

  it('leads on to the shortlist, the next step', async () => {
    setup()
    const link = await screen.findByRole('link', { name: 'Go to the shortlist' })
    expect(link).toHaveAttribute('href', '/shortlist')
  })

  it('adds six sample files as CVs', async () => {
    const { api, user } = setup()
    await addFiles(user, sampleFiles())
    expect(await screen.findByText('6 CVs added.')).toBeInTheDocument()
    expect(api.uploads).toHaveLength(6)
    expect(screen.getAllByRole('button', { name: /Inspect the anonymous text of candidate C-/ })).toHaveLength(6)
  })

  it('does not add the same six files twice', async () => {
    const { user } = setup()
    await addFiles(user, sampleFiles())
    await screen.findByText('6 CVs added.')
    await addFiles(user, sampleFiles())
    expect(
      await screen.findByText('6 CVs were already in the pool and were not added again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/CVs added/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Inspect the anonymous text of candidate C-/ })).toHaveLength(6)
  })

  it('tells new, updated and known CVs apart in one report', async () => {
    const { user } = setup()
    await addCv(user, 'Ada Test\nPython developer.')
    await screen.findByText('1 CVs added.')
    await addFiles(user, [
      picture('Ada Test\nPython and SQL developer.'),
      picture('Ada Test\nPython and SQL developer.'),
      picture('Bo New\nAnalyst.'),
    ])
    expect(
      await screen.findByText(
        '1 CVs added. 1 CVs updated. 1 CVs were already in the pool and were not added again.',
      ),
    ).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Inspect the anonymous text of candidate C-/ })).toHaveLength(2)
  })

  it('reports what went in when some CVs fail', async () => {
    const { api, user } = setup()
    api.failFrom = 3
    await addFiles(user, sampleFiles())
    expect(await screen.findByText('2 CVs added, 4 could not be added.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Inspect the anonymous text of candidate C-/ })).toHaveLength(2)
  })

  it('says so when the API cannot be reached', async () => {
    const api = new FakeApi()
    api.unreachable = true
    renderWithProviders(<Pool api={api} />, { api })
    expect(await screen.findByText(/The API cannot be reached/)).toBeInTheDocument()
  })

  it('lists the size, source and output of every candidate', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    const table = screen.getByRole('table')
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Candidate', 'Added▼', 'Size▲▼', 'Source▲▼', 'Identity▲▼', 'Anonymous text', 'Erase'])
    expect(within(table).getByText(/characters/)).toBeInTheDocument()
  })

  it('shows no window and no agent card until a candidate is inspected', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByText(/\[NAME\]/)).not.toBeInTheDocument()
    await inspect(user, 'C-1000')
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
  })

  it('opens a window that names the candidate and explains the output', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const dialog = await screen.findByRole('dialog', { name: /C-1000 · Anonymous Text/ })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    await user.click(within(dialog).getByRole('button', { name: 'Explanation: Anonymous Text' }))
    expect(within(dialog).getByRole('note')).toHaveTextContent('The agent and the scoring see only this text')
    expect(await within(dialog).findByText(/Backend developer, 5 years/)).toBeInTheDocument()
  })

  it('closes with its close button and gives the focus back', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    const opener = screen.getByRole('button', { name: 'Inspect the anonymous text of candidate C-1000' })
    await user.click(opener)
    await screen.findByRole('dialog')
    await user.click(screen.getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(opener).toHaveFocus()
  })

  it('stays open on Escape and on a click on the dimmed page', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    await screen.findByRole('dialog')
    await user.keyboard('{Escape}')
    await user.click(document.querySelector('.backdrop') as Element)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('keeps the page behind from scrolling while open and frees it again', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    await screen.findByRole('dialog')
    expect(document.body.style.overflow).toBe('hidden')
    await user.click(screen.getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(document.body.style.overflow).toBe('')
  })

  it('keeps the focus inside the window when Tab goes round', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const dialog = await screen.findByRole('dialog')
    await screen.findByText(/Backend developer, 5 years/)
    for (let i = 0; i < 8; i += 1) {
      await user.tab()
      expect(dialog).toContainElement(document.activeElement as HTMLElement)
    }
  })

  it('zooms the text in and out and back to the normal size', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const text = await screen.findByText(/Backend developer, 5 years/)
    expect(text).toHaveStyle({ fontSize: '15px' })
    expect(screen.getByRole('button', { name: 'Back to the original size' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(screen.getByRole('button', { name: 'Back to the original size' })).toHaveTextContent('125%')
    expect(text).toHaveStyle({ fontSize: '18.75px' })
    await user.click(screen.getByRole('button', { name: 'Zoom out' }))
    await user.click(screen.getByRole('button', { name: 'Zoom out' }))
    expect(text).toHaveStyle({ fontSize: '13.5px' })
    await user.click(screen.getByRole('button', { name: 'Back to the original size' }))
    expect(text).toHaveStyle({ fontSize: '15px' })
  })

  it('stops zooming at the smallest and the largest size', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    await screen.findByText(/Backend developer, 5 years/)
    const out = screen.getByRole('button', { name: 'Zoom out' })
    const zoomIn = screen.getByRole('button', { name: 'Zoom in' })
    for (let i = 0; i < 10; i += 1) await user.click(out)
    expect(out).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Back to the original size' })).toHaveTextContent('60%')
    for (let i = 0; i < 10; i += 1) await user.click(zoomIn)
    expect(zoomIn).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Back to the original size' })).toHaveTextContent('200%')
  })

  it('zooms with the plus, minus and zero keys, but leaves the browser zoom alone', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const text = await screen.findByText(/Backend developer, 5 years/)
    await user.keyboard('+')
    expect(text).toHaveStyle({ fontSize: '18.75px' })
    await user.keyboard('{Control>}+{/Control}')
    expect(text).toHaveStyle({ fontSize: '18.75px' })
    await user.keyboard('0')
    expect(text).toHaveStyle({ fontSize: '15px' })
    await user.keyboard('-')
    expect(text).toHaveStyle({ fontSize: '13.5px' })
  })

  it('does not open the window by itself when CVs are added', async () => {
    const { user } = setup()
    await addFiles(user, sampleFiles())
    await screen.findByText('6 CVs added.')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('shows the lines of a CV as they are, without joining them', async () => {
    const { user } = setup()
    await addCv(user, 'Ada Test\nLine one of the text\nline two of the text')
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const text = await screen.findByText(/Line one of the text/)
    expect(text.textContent).toContain('Line one of the text\nline two of the text')
  })

  it('ends the sample pool with a long CV to try the scroll and the zoom', () => {
    const lengths = SAMPLE_CVS.map((cv) => cv.length)
    const last = lengths[lengths.length - 1]
    expect(last).toBeGreaterThan(1500)
    expect(last).toBe(Math.max(...lengths))
    expect(last).toBeLessThanOrEqual(MAX_TEXT_CHARS)
  })
})

describe('adding a CV as a file', () => {
  const pdf = (name = 'cv.pdf') => new File(['%PDF-1.4'], name, { type: 'application/pdf' })

  it('sends a PDF as a file, not as text, and reports it like any CV', async () => {
    const { api, user } = setup()
    await addFiles(user, pdf('ada.pdf'))
    expect(await screen.findByText('1 CVs added.')).toBeInTheDocument()
    expect(api.fileUploads).toEqual(['ada.pdf'])
    expect(api.uploads).toHaveLength(1)
  })

  it('sends an image as a file too', async () => {
    const { api, user } = setup()
    const image = new File(['x'], 'scan.png', { type: 'image/png' })
    await addFiles(user, image)
    await screen.findByText('1 CVs added.')
    expect(api.fileUploads).toEqual(['scan.png'])
  })

  it('keeps the order of the files', async () => {
    const { api, user } = setup()
    await addFiles(user, [picture('Bo New\nAnalyst.', 'bo.png'), pdf()])
    await screen.findByText('2 CVs added.')
    expect(api.fileUploads).toEqual(['bo.png', 'cv.pdf'])
  })

  it('takes no text file: the CV text comes from the reading model', async () => {
    const { user } = setup()
    await openPanel(user)
    const input = screen.getByLabelText(FILES) as HTMLInputElement
    expect(input.accept).not.toContain('text/plain')
    expect(input.accept).not.toContain('.txt')
  })

  it('says a broken or protected PDF cannot be opened, in the screen language', async () => {
    const { api, user } = setup()
    api.fileError = new ApiError(422, 'the PDF cannot be opened: it is broken or needs a password')
    await addFiles(user, pdf())
    expect(
      (await screen.findAllByText(/The PDF cannot be opened: it is broken or needs a password/)).length,
    ).toBeGreaterThan(0)
  })

  it('says a file with no text, a file too big and a model that does not answer', async () => {
    const { api, user } = setup()
    for (const [detail, shown] of [
      ['no text was found in the file', /No readable text was found/],
      ['the file is over 10485760 bytes', /cannot be larger than 10485760 bytes/],
      ['the OCR model did not give a usable answer: URLError', /reading model did not answer/],
    ] as const) {
      api.fileError = new ApiError(422, detail)
      await addFiles(user, pdf())
      expect((await screen.findAllByText(shown)).length).toBeGreaterThan(0)
    }
  })

  it('accepts the file types the API reads', async () => {
    const { user } = setup()
    await openPanel(user)
    const input = screen.getByLabelText(FILES) as HTMLInputElement
    expect(input.accept).toContain('application/pdf')
    expect(input.accept).toContain('image/png')
    expect(input.accept).toContain('image/jpeg')
  })
})


describe('adding many CVs at once', () => {
  const FOLDER = 'Choose a folder of CV files'
  const pdf = (name: string) => new File(['%PDF-1.4'], name, { type: 'application/pdf' })
  const many = (count: number) =>
    Array.from({ length: count }, (_, index) => pdf(`cv-${index + 1}.pdf`))

  it('says that many files can be added, by drop, choice or folder', async () => {
    const { user } = setup()
    await openPanel(user)
    expect(screen.getByText('Drop CV files here')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Explanation: Drop CV files here' }))
    expect(screen.getByRole('note')).toHaveTextContent('You can add many CVs at once')
    expect(screen.getByRole('button', { name: 'Choose files' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Choose a folder' })).toBeInTheDocument()
    const input = screen.getByLabelText(FILES) as HTMLInputElement
    expect(input.multiple).toBe(true)
    expect(screen.getByLabelText(FOLDER)).toHaveAttribute('webkitdirectory')
  })

  it('closes the panel and reports on the page when every file went in', async () => {
    const { api, user } = setup()
    await addFiles(user, many(3))
    expect(await screen.findByText('3 CVs added.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Add CVs' })).not.toBeInTheDocument()
    expect(api.fileUploads).toEqual(['cv-1.pdf', 'cv-2.pdf', 'cv-3.pdf'])
    expect(screen.getAllByRole('button', { name: /Inspect the anonymous text of candidate C-/ })).toHaveLength(3)
  })

  it('keeps the list of a batch with a failure in a box that scrolls', async () => {
    const { api, user } = setup()
    api.failFrom = 2
    await addFiles(user, many(3))
    expect(await screen.findByText('3 of 3 files')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'Files of this batch' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(3)
    expect(list).toHaveClass('scroll-y')
    expect(list).toHaveAttribute('tabindex', '0')
  })

  it('takes files dropped on the area and leaves out the others', async () => {
    const { api, user } = setup()
    await openPanel(user)
    const zone = document.querySelector('.drop-zone') as HTMLElement
    const notes = new File(['x'], 'notes.txt', { type: 'text/plain' })
    fireEvent.drop(zone, { dataTransfer: { files: [pdf('a.pdf'), notes, pdf('b.pdf')] } })
    await sendListed(user)
    expect(await screen.findByText(/2 CVs added\. 1 files were left out/)).toBeInTheDocument()
    expect(api.fileUploads).toEqual(['a.pdf', 'b.pdf'])
  })

  it('says so when only unsupported files were dropped', async () => {
    const { api, user } = setup()
    await openPanel(user)
    const zone = document.querySelector('.drop-zone') as HTMLElement
    const notes = new File(['x'], 'notes.txt', { type: 'text/plain' })
    fireEvent.drop(zone, { dataTransfer: { files: [notes] } })
    expect(await screen.findByText('1 files were left out (not a PDF, PNG or JPEG).')).toBeInTheDocument()
    expect(api.fileUploads).toEqual([])
  })

  it('marks the file that failed and goes on with the others', async () => {
    const { api, user } = setup()
    const send = api.uploadCvFile.bind(api)
    api.uploadCvFile = async (file: File) => {
      if (file.name === 'cv-2.pdf') throw new ApiError(422, 'no text was found in the file')
      return send(file)
    }
    await addFiles(user, many(3))
    expect(await screen.findByText('2 CVs added, 1 could not be added.')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'Files of this batch' })
    expect(within(list).getByText('Failed')).toBeInTheDocument()
    expect(within(list).getAllByText('Added')).toHaveLength(2)
  })

  it('stops when the pool is full and marks the rest as not tried', async () => {
    const { api, user } = setup()
    const send = api.uploadCvFile.bind(api)
    api.uploadCvFile = async (file: File) => {
      if (file.name === 'cv-2.pdf') throw new ApiError(409, 'the pool holds at most 500 CVs')
      return send(file)
    }
    await addFiles(user, many(4))
    await screen.findByText('1 CVs added, 1 could not be added.')
    const list = screen.getByRole('list', { name: 'Files of this batch' })
    expect(within(list).getAllByText('Not tried')).toHaveLength(2)
  })

  it('clears the list when the batch is done', async () => {
    const { api, user } = setup()
    api.failFrom = 2
    await addFiles(user, many(2))
    await screen.findByText('2 of 2 files')
    await user.click(screen.getByRole('button', { name: 'Clear the list' }))
    expect(screen.queryByRole('list', { name: 'Files of this batch' })).not.toBeInTheDocument()
  })

  it('chooses the files of a folder and keeps the CV files only', async () => {
    const { api, user } = setup()
    await openPanel(user)
    const folder = screen.getByLabelText(FOLDER)
    const inside = [pdf('a.pdf'), new File(['x'], 'readme.md'), new File(['x'], 'b.png', { type: 'image/png' })]
    fireEvent.change(folder, { target: { files: inside } })
    await sendListed(user)
    expect(await screen.findByText(/2 CVs added\. 1 files were left out/)).toBeInTheDocument()
    expect(api.fileUploads).toEqual(['a.pdf', 'b.png'])
  })
})

describe('where a CV came from', () => {
  it('marks a CV the recruiter added as HR', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    expect(await screen.findByText('HR')).toHaveAttribute('data-tip', 'Added by HR')
  })

  it('marks an application and names the posting on hover', async () => {
    const api = new FakeApi()
    const made = await api.uploadPosting('text')
    await api.uploadCv(CV)
    api.origins.set('C-1000', [
      {
        source: 'application',
        posting_id: made.posting_id,
        added_at: '2026-11-24T10:00:00+00:00',
        consent: '2-tr',
      },
    ])
    renderWithProviders(<Pool api={api} />, { api })
    const chip = await findByTip('Applied to Backend Engineer · consent 2-tr')
    expect(chip).toHaveTextContent('Candidate')
    expect(screen.queryByText('HR')).not.toBeInTheDocument()
  })

  it('falls back to the posting id when titles cannot be read', async () => {
    const api = new FakeApi()
    await api.uploadCv(CV)
    api.origins.set('C-1000', [
      {
        source: 'application',
        posting_id: 'P-9',
        added_at: '2026-11-24T10:00:00+00:00',
        consent: '2-en',
      },
    ])
    renderWithProviders(<Pool api={api} />, { api })
    expect(await findByTip('Applied to P-9 · consent 2-en')).toHaveTextContent('Candidate')
  })

  it('shows both when a person was added and also applied', async () => {
    const api = new FakeApi()
    await api.uploadCv(CV)
    api.origins.set('C-1000', [
      { source: 'recruiter', posting_id: '', added_at: '2026-11-24T10:00:00+00:00', consent: '' },
      {
        source: 'application',
        posting_id: 'P-9',
        added_at: '2026-11-24T11:00:00+00:00',
        consent: '2-tr',
      },
    ])
    renderWithProviders(<Pool api={api} />, { api, lang: 'tr' })
    expect(await screen.findByText('İK')).toHaveAttribute('data-tip', 'İK ekledi')
    expect(getByTip('P-9 ilanına başvurdu · onam 2-tr')).toHaveTextContent('Aday')
  })
})
