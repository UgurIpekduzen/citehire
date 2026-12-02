import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Pool } from './Pool'

const FILES = 'Choose files (.pdf, .png, .jpg)'

async function addFile(apart: boolean) {
  const api = new FakeApi()
  api.nextApart = apart
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />, { token: 'a-token' })
  await user.upload(screen.getByLabelText(FILES), new File(['Developer'], 'cv.png', { type: 'image/png' }))
  await screen.findByText('1 CVs added.')
}

describe('a CV with dates apart from its jobs', () => {
  it('is marked in the pool and said above the list', async () => {
    await addFile(true)
    expect(await screen.findByText('Dates apart')).toBeInTheDocument()
    expect(screen.getByText(/1 CVs have dates apart from their jobs/)).toBeInTheDocument()
  })

  it('is not marked when every date stands with a job', async () => {
    await addFile(false)
    expect(screen.queryByText('Dates apart')).not.toBeInTheDocument()
    expect(screen.queryByText(/dates apart from their jobs/)).not.toBeInTheDocument()
  })
})
