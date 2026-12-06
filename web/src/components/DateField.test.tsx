import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { DateField, TimeField } from './DateField'
import { SuggestField } from './SuggestField'
import { ZoneField } from './ZoneField'
import { renderWithProviders } from '../test/render'

// A date box with its value shown, as a form keeps it.
function Day({ start = '' }: { start?: string }) {
  const [value, setValue] = useState(start)
  return (
    <>
      <DateField value={value} label="Day" onChange={setValue} />
      <output>{value || 'none'}</output>
    </>
  )
}

function Time() {
  const [value, setValue] = useState('')
  return (
    <>
      <TimeField value={value} label="When" onChange={setValue} />
      <output>{value || 'none'}</output>
    </>
  )
}

function Zone() {
  const [value, setValue] = useState('')
  return (
    <>
      <SuggestField value={value} aria-label="Zone" options={['Europe/Berlin', 'Europe/Istanbul', 'Asia/Tokyo']} onChange={setValue} />
      <output>{value || 'none'}</output>
    </>
  )
}

describe('the date box', () => {
  it('takes a day typed in the numbers of the screen', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Day />, { lang: 'tr' })
    const box = screen.getByLabelText('Day')
    expect(box).toHaveAttribute('placeholder', 'GG.AA.YYYY')
    await user.type(box, '09.12.2026')
    expect(screen.getByText('2026-12-09')).toBeInTheDocument()
  })

  it('picks a day on the month grid and closes it', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Day start="2026-12-09" />)
    await user.click(screen.getByRole('button', { name: 'Pick a day' }))
    const grid = screen.getByRole('dialog', { name: 'Pick a day' })
    expect(within(grid).getByText('December 2026')).toBeInTheDocument()
    expect(within(grid).getByRole('button', { name: 'Wednesday, December 9, 2026' })).toHaveFocus()
    await user.click(within(grid).getByRole('button', { name: 'Thursday, December 17, 2026' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Day')).toHaveValue('12/17/2026')
    expect(screen.getByText('2026-12-17')).toBeInTheDocument()
  })

  it('moves on the grid with the arrow keys and picks with Enter', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Day start="2026-12-31" />)
    await user.click(screen.getByRole('button', { name: 'Pick a day' }))
    await user.keyboard('{ArrowRight}')
    expect(screen.getByText('January 2027')).toBeInTheDocument()
    await user.keyboard('{Enter}')
    expect(screen.getByText('2027-01-01')).toBeInTheDocument()
  })

  it('refuses text that is not a day, with the reason', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Day />)
    const box = screen.getByLabelText('Day') as HTMLInputElement
    await user.type(box, '31/04/2026')
    expect(box.validationMessage).toMatch(/^This is not a day/)
    expect(screen.getByText('none')).toBeInTheDocument()
  })
})

describe('the time box', () => {
  it('reads a typed time on a 24-hour clock when left', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Time />)
    await user.type(screen.getByLabelText('When'), '930')
    await user.tab()
    expect(screen.getByLabelText('When')).toHaveValue('09:30')
  })

  it('offers the quarter hours and takes one', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Time />)
    await user.type(screen.getByLabelText('When'), '14')
    const list = screen.getByRole('listbox')
    expect(within(list).getAllByRole('option').map((o) => o.textContent)).toEqual(['14:00', '14:15', '14:30', '14:45'])
    await user.click(within(list).getByRole('option', { name: '14:30' }))
    expect(screen.getByText('14:30', { selector: 'output' })).toBeInTheDocument()
  })
})

describe('the suggestion box', () => {
  it('narrows the list as one types and takes the marked item on Enter', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Zone />)
    await user.type(screen.getByLabelText('Zone'), 'europe')
    expect(screen.getAllByRole('option')).toHaveLength(2)
    await user.keyboard('{ArrowDown}{Enter}')
    expect(screen.getByText('Europe/Istanbul', { selector: 'output' })).toBeInTheDocument()
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })

  it('closes the list on Escape and keeps what was typed', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Zone />)
    await user.type(screen.getByLabelText('Zone'), 'Asia')
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Zone')).toHaveValue('Asia')
  })
})

function Place() {
  const [value, setValue] = useState('')
  return (
    <>
      <ZoneField value={value} aria-label="Zone" onChange={setValue} />
      <output>{value || 'none'}</output>
    </>
  )
}

describe('the time zone box', () => {
  it('lists zones by city, region and offset, and keeps the code', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Place />, { lang: 'tr' })
    await user.type(screen.getByLabelText('Zone'), 'İstanbul')
    const option = screen.getByRole('option', { name: /^Istanbul/ })
    expect(option).toHaveTextContent('Avrupa · UTC+03:00')
    await user.click(option)
    expect(screen.getByLabelText('Zone')).toHaveValue('Istanbul · Avrupa · UTC+03:00')
    expect(screen.getByText('Europe/Istanbul', { selector: 'output' })).toBeInTheDocument()
  })

  it('puts a city that starts with the typed text first', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Place />)
    await user.type(screen.getByLabelText('Zone'), 'ist')
    expect(screen.getAllByRole('option')[0]).toHaveTextContent(/^Istanbul/)
  })

  it('writes a city of two words without underscores', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Place />)
    await user.type(screen.getByLabelText('Zone'), 'isle of')
    expect(screen.getByRole('option', { name: /^Isle of Man/ })).toHaveTextContent('Europe')
  })

  it('sends a typed code, or the text when it names no zone', async () => {
    const user = userEvent.setup()
    renderWithProviders(<Place />)
    await user.type(screen.getByLabelText('Zone'), 'europe/berlin')
    expect(screen.getByText('Europe/Berlin', { selector: 'output' })).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Zone'))
    await user.type(screen.getByLabelText('Zone'), 'Mars')
    expect(screen.getByText('Mars', { selector: 'output' })).toBeInTheDocument()
  })
})
