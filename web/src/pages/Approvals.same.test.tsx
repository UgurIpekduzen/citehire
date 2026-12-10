import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'

async function open(same: string[]) {
  const api = new FakeApi()
  await api.uploadCvFile(new File(['Developer'], 'cv.png', { type: 'image/png' }))
  api.sameCvs.set('C-1000', same)
  renderWithProviders(<Approvals api={api} />, { route: '/?candidate=C-1000' })
}

describe('an invitation for a CV with a near copy in the pool', () => {
  it('names the copy before a second invitation', async () => {
    await open(['C-1007'])
    const sentence = await screen.findByText(/A nearly identical CV is in the pool\./)
    expect(sentence.closest('.notice')).toHaveTextContent('C-1007')
  })

  it('says nothing when the CV has no copy', async () => {
    await open([])
    await screen.findByRole('option', { name: 'C-1000' })
    expect(screen.queryByText(/nearly identical CV/)).not.toBeInTheDocument()
  })
})
