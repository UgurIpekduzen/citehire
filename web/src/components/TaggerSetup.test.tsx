import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { TaggerState } from '../api/client'
import { Status } from '../pages/Status'
import { FakeApi, HEALTHY, renderWithProviders } from '../test/render'

const MISSING: TaggerState = {
  install: 'missing',
  step: null,
  steps: ['environment', 'packages', 'model'],
  failure: null,
  enabled: false,
  fixed: false,
  server: 'off',
}

async function block(tagger: Partial<TaggerState> = {}) {
  const api = new FakeApi()
  api.health = HEALTHY
  api.tagger = { ...MISSING, ...tagger }
  renderWithProviders(<Status api={api} />, { lang: 'en', token: 'key' })
  const found = await screen.findByRole('region', { name: 'Name tagger' })
  return { api, user: userEvent.setup(), view: within(found) }
}

describe('the name tagger block', () => {
  it('installs only after the size is confirmed', async () => {
    const { api, user, view } = await block()
    await user.click(view.getByRole('button', { name: 'Install' }))
    expect(screen.getByRole('dialog', { name: 'Install the name tagger?' })).toHaveTextContent('about 9 GB')
    expect(api.taggerCalls).toEqual([])
    await user.click(view.getByRole('button', { name: 'Download and install' }))
    expect(await view.findByText(/Step 1 of 3/)).toBeInTheDocument()
    expect(api.taggerCalls).toEqual(['install'])
  })

  it('can be left without installing', async () => {
    const { api, user, view } = await block()
    await user.click(view.getByRole('button', { name: 'Install' }))
    await user.click(view.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(view.getByRole('button', { name: 'Install' })).toBeInTheDocument()
    expect(api.taggerCalls).toEqual([])
  })

  it('names the step that failed', async () => {
    const { view } = await block({ install: 'failed', failure: 'packages' })
    expect(view.queryByRole('switch')).not.toBeInTheDocument()
    expect(view.getByRole('alert')).toHaveTextContent('packages could not be installed')
    expect(view.getByRole('button', { name: 'Install again' })).toBeInTheDocument()
  })

  it('turns on and off once installed', async () => {
    const { api, user, view } = await block({ install: 'installed' })
    await user.click(view.getByRole('switch', { name: 'Name tagger' }))
    expect(await view.findByText('Starting')).toBeInTheDocument()
    await user.click(view.getByRole('switch', { name: 'Name tagger' }))
    expect(await view.findByText('Off')).toBeInTheDocument()
    expect(api.taggerCalls).toEqual(['on', 'off'])
  })

  it('says CVs are refused when it does not answer', async () => {
    const { api, user, view } = await block({ install: 'installed', enabled: true, server: 'stopped' })
    expect(view.getByRole('alert')).toHaveTextContent('No new CV is taken')
    await user.click(view.getByRole('button', { name: 'Start again' }))
    expect(api.taggerCalls).toEqual(['on'])
  })

  it('offers no way off when the installation keeps it on', async () => {
    const { view } = await block({ install: 'installed', enabled: true, fixed: true, server: 'running' })
    expect(view.getByRole('switch', { name: 'Name tagger' })).toBeDisabled()
    expect(view.getByText(/cannot be turned off here/)).toBeInTheDocument()
  })
})
