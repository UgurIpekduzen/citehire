import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'

async function open(identity: 'guessed' | 'uncertain') {
  const api = new FakeApi()
  api.nextIdentity = identity
  await api.uploadCvFile(new File(['Developer'], 'cv.png', { type: 'image/png' }))
  renderWithProviders(<Approvals api={api} />, { route: '/?candidate=C-1000' })
}

describe('an invitation for a candidate with an uncertain identity', () => {
  it('warns that the stored name may be wrong', async () => {
    await open('uncertain')
    expect(await screen.findByText(/stored name may be wrong/)).toBeInTheDocument()
  })

  it('says nothing otherwise', async () => {
    await open('guessed')
    await screen.findByRole('option', { name: 'C-1000' })
    expect(screen.queryByText(/stored name may be wrong/)).not.toBeInTheDocument()
  })
})
