import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { ApiError, MAX_TEXT_CHARS } from '../api/client'
import { SAMPLE_CVS } from '../sample/sampleCvs'
import { FakeApi, renderWithProviders } from '../test/render'
import { Pool } from './Pool'

const CV = `Ayşe Örnek
ayse.ornek@example.com | +90 532 000 00 01

Backend developer, 5 years. Python and PostgreSQL.`

function setup() {
  const api = new FakeApi()
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />)
  return { api, user }
}

async function addCv(user: ReturnType<typeof userEvent.setup>, text = CV) {
  await user.click(screen.getByLabelText('CV text'))
  await user.paste(text)
  await user.click(screen.getByRole('button', { name: 'Add to the pool' }))
}

async function inspect(user: ReturnType<typeof userEvent.setup>, pseudonym: string) {
  await user.click(
    screen.getByRole('button', { name: `Inspect the output of candidate ${pseudonym}` }),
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
      screen.getByRole('button', { name: 'Inspect the output of candidate C-1000' }),
    ).toBeInTheDocument()
  })

  it('shows no identity on the screen once the CV is in', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const shown = await screen.findByText(/Backend developer, 5 years/)
    expect(shown.textContent).toContain('[NAME]')
    const page = document.body.textContent ?? ''
    for (const value of ['Ayşe', 'Örnek', 'ayse.ornek@example.com', '532 000 00 01']) {
      expect(page).not.toContain(value)
    }
    // What was pasted is gone from the box as well.
    expect(screen.getByLabelText('CV text')).toHaveValue('')
  })

  it('shows what the agent sees when a candidate is chosen', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await inspect(user, 'C-1000')
    const content = await screen.findByText(/Backend developer, 5 years/)
    expect(content).toHaveAttribute('translate', 'no')
  })

  it('keeps the identity fields locked', async () => {
    setup()
    expect(await screen.findByText('Locked · the agent cannot access')).toBeInTheDocument()
    expect(screen.getAllByText('••••••••')).toHaveLength(3)
  })

  it('loads the sample pool of six made-up CVs', async () => {
    const { api, user } = setup()
    await user.click(screen.getByRole('button', { name: 'Load the sample pool' }))
    expect(await screen.findByText('6 CVs added.')).toBeInTheDocument()
    expect(api.uploads).toHaveLength(6)
    expect(screen.getAllByRole('button', { name: /Inspect the output of candidate C-/ })).toHaveLength(6)
  })

  it('does not add the sample pool twice', async () => {
    const { user } = setup()
    const load = screen.getByRole('button', { name: 'Load the sample pool' })
    await user.click(load)
    await screen.findByText('6 CVs added.')
    await user.click(load)
    expect(
      await screen.findByText('6 CVs were already in the pool and were not added again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/CVs added/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Inspect the output of candidate C-/ })).toHaveLength(6)
  })

  it('tells new, updated and known CVs apart in one report', async () => {
    const { user } = setup()
    await addCv(user, 'Ada Test\nPython developer.')
    await screen.findByText('1 CVs added.')
    const file = (text: string) => new File([text], 'cv.txt', { type: 'text/plain' })
    await user.upload(screen.getByLabelText('Choose files (.txt, .pdf, .png, .jpg)'), [
      file('Ada Test\nPython and SQL developer.'),
      file('Ada Test\nPython and SQL developer.'),
      file('Bo New\nAnalyst.'),
    ])
    expect(
      await screen.findByText(
        '1 CVs added. 1 CVs updated. 1 CVs were already in the pool and were not added again.',
      ),
    ).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Inspect the output of candidate C-/ })).toHaveLength(2)
  })

  it('asks for a text before sending anything', async () => {
    const { api, user } = setup()
    await user.click(screen.getByRole('button', { name: 'Add to the pool' }))
    expect(await screen.findByText('Write a CV text or choose a file first.')).toBeInTheDocument()
    expect(api.uploads).toHaveLength(0)
  })

  it('refuses a text the API would refuse', async () => {
    const { api, user } = setup()
    await addCv(user, 'x'.repeat(MAX_TEXT_CHARS + 1))
    expect(await screen.findByText(/at most 20,000 characters/)).toBeInTheDocument()
    expect(api.uploads).toHaveLength(0)
  })

  it('reports what went in when some CVs fail', async () => {
    const { api, user } = setup()
    api.failFrom = 3
    await user.click(screen.getByRole('button', { name: 'Load the sample pool' }))
    expect(await screen.findByText('2 CVs added, 4 could not be added.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Inspect the output of candidate C-/ })).toHaveLength(2)
  })

  it('says so when the API cannot be reached', async () => {
    const api = new FakeApi()
    api.unreachable = true
    renderWithProviders(<Pool api={api} />)
    expect(await screen.findByText(/The API cannot be reached/)).toBeInTheDocument()
  })

  it('lists the size and the output of every candidate in one table', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    const table = screen.getByRole('table')
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Candidate', 'Size', 'Output'])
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
    const dialog = await screen.findByRole('dialog', { name: /C-1000 · What does the agent see\?/ })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    expect(within(dialog).getByText(/The agent and the scoring see only this text/)).toBeInTheDocument()
    expect(await within(dialog).findByText(/Backend developer, 5 years/)).toBeInTheDocument()
  })

  it('closes with its close button and gives the focus back', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    const opener = screen.getByRole('button', { name: 'Inspect the output of candidate C-1000' })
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
    await user.click(screen.getByRole('button', { name: 'Load the sample pool' }))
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
  const FILES = 'Choose files (.txt, .pdf, .png, .jpg)'
  const pdf = (name = 'cv.pdf') => new File(['%PDF-1.4'], name, { type: 'application/pdf' })

  it('sends a PDF as a file, not as text, and reports it like any CV', async () => {
    const { api, user } = setup()
    await user.upload(screen.getByLabelText(FILES), pdf('ada.pdf'))
    expect(await screen.findByText('1 CVs added.')).toBeInTheDocument()
    expect(api.fileUploads).toEqual(['ada.pdf'])
    expect(api.uploads).toHaveLength(1)
  })

  it('sends an image as a file too', async () => {
    const { api, user } = setup()
    const image = new File(['x'], 'scan.png', { type: 'image/png' })
    await user.upload(screen.getByLabelText(FILES), image)
    await screen.findByText('1 CVs added.')
    expect(api.fileUploads).toEqual(['scan.png'])
  })

  it('keeps the order of a text file and a PDF', async () => {
    const { api, user } = setup()
    const text = new File(['Bo New\nAnalyst.'], 'bo.txt', { type: 'text/plain' })
    await user.upload(screen.getByLabelText(FILES), [text, pdf()])
    await screen.findByText('2 CVs added.')
    expect(api.fileUploads).toEqual(['cv.pdf'])
    expect(api.uploads[0]).toBe('Bo New\nAnalyst.')
  })

  it('says a broken or protected PDF cannot be opened, in the screen language', async () => {
    const { api, user } = setup()
    api.fileError = new ApiError(422, 'the PDF cannot be opened: it is broken or needs a password')
    await user.upload(screen.getByLabelText(FILES), pdf())
    expect(await screen.findByText(/The PDF cannot be opened: it is broken or needs a password/)).toBeInTheDocument()
  })

  it('says a file with no text, a file too big and a model that does not answer', async () => {
    const { api, user } = setup()
    for (const [detail, shown] of [
      ['no text was found in the file', /No readable text was found/],
      ['the file is over 10485760 bytes', /cannot be larger than 10485760 bytes/],
      ['the OCR model did not give a usable answer: URLError', /reading model did not answer/],
    ] as const) {
      api.fileError = new ApiError(422, detail)
      await user.upload(screen.getByLabelText(FILES), pdf())
      expect(await screen.findByText(shown)).toBeInTheDocument()
    }
  })

  it('accepts the file types the API reads', () => {
    setup()
    const input = screen.getByLabelText(FILES) as HTMLInputElement
    expect(input.accept).toContain('application/pdf')
    expect(input.accept).toContain('image/png')
    expect(input.accept).toContain('image/jpeg')
  })
})

