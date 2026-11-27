import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Pool } from './Pool'

const FILES = 'Choose files (.pdf, .png, .jpg)'

async function addFile(partly: boolean) {
  const api = new FakeApi()
  api.nextPartly = partly
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />, { token: 'a-token' })
  await user.upload(screen.getByLabelText(FILES), new File(['Developer'], 'cv.png', { type: 'image/png' }))
  await screen.findByText('1 CVs added.')
}

describe('a CV read only in part', () => {
  it('is marked in the pool and said after the upload', async () => {
    await addFile(true)
    expect(await screen.findByText('Read in part')).toBeInTheDocument()
    expect(screen.getByText(/1 CVs were read only in part/)).toBeInTheDocument()
  })

  it('is not marked when the file was read whole', async () => {
    await addFile(false)
    expect(screen.queryByText('Read in part')).not.toBeInTheDocument()
    expect(screen.queryByText(/read only in part/)).not.toBeInTheDocument()
  })
})
