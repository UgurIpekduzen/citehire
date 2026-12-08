import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { Job } from '../pages/Job'
import { Status } from '../pages/Status'
import { FakeApi, HEALTHY, renderWithProviders } from '../test/render'

const KEY = `sk-${'k'.repeat(30)}`
const TITLE = 'Reading postings in the cloud'

function status(api = new FakeApi(), token = true) {
  api.health = HEALTHY
  renderWithProviders(<Status api={api} />, { lang: 'en', token: token ? 'key' : null })
  return { api, user: userEvent.setup() }
}

describe('the cloud reading block', () => {
  it('is off and cannot be turned on without a key', async () => {
    const { user } = status()
    const block = await screen.findByRole('region', { name: TITLE })
    expect(within(block).getByText('Off')).toBeInTheDocument()
    expect(within(block).getByRole('switch', { name: TITLE })).toBeDisabled()
    // What may not be assumed stays on the page, the rest is behind the (i).
    expect(within(block).getByText(/a CV never does/)).toBeInTheDocument()
    expect(within(block).getByText(/Not every name in a posting/)).toBeInTheDocument()
    await user.click(within(block).getByRole('button', { name: `Explanation: ${TITLE}` }))
    expect(within(block).getByRole('note')).toHaveTextContent('is read by the local model')
  })

  it('takes a key, turns on and never shows the key', async () => {
    const { api, user } = status()
    const block = await screen.findByRole('region', { name: TITLE })
    await user.type(within(block).getByLabelText('Your OpenAI key'), KEY)
    await user.click(within(block).getByRole('button', { name: 'Save the key' }))
    expect(await within(block).findByText('Your OpenAI key is saved.')).toBeInTheDocument()
    expect(within(block).queryByLabelText('Your OpenAI key')).not.toBeInTheDocument()
    await user.click(within(block).getByRole('switch', { name: TITLE }))
    expect(await within(block).findByText('On')).toBeInTheDocument()
    expect(api.cloudChanges).toEqual([{ key: KEY }, { enabled: true }])
    expect(block).not.toHaveTextContent(KEY)
  })

  it('erases the key only after the window says yes', async () => {
    const api = new FakeApi()
    api.cloud = { ...api.cloud, enabled: true, has_key: true }
    const { user } = status(api)
    const block = await screen.findByRole('region', { name: TITLE })
    await user.click(within(block).getByRole('button', { name: 'Erase' }))
    const asked = screen.getByRole('dialog', { name: 'Erase the Key?' })
    await user.click(within(asked).getByRole('button', { name: 'Cancel' }))
    expect(api.cloud.has_key).toBe(true)
    await user.click(within(block).getByRole('button', { name: 'Erase' }))
    await user.click(screen.getByRole('button', { name: 'Erase the key' }))
    expect(await within(block).findByText('Off')).toBeInTheDocument()
    expect(api.cloud.has_key).toBe(false)
  })

  it('opens the box again to change a saved key', async () => {
    const api = new FakeApi()
    api.cloud = { ...api.cloud, has_key: true }
    const { user } = status(api)
    const block = await screen.findByRole('region', { name: TITLE })
    await user.click(within(block).getByRole('button', { name: 'Change' }))
    expect(within(block).getByLabelText('Your OpenAI key')).toHaveValue('')
    await user.click(within(block).getByRole('button', { name: 'Cancel' }))
    expect(within(block).getByText('Your OpenAI key is saved.')).toBeInTheDocument()
    expect(api.cloudChanges).toEqual([])
  })

  it('stays away without the access key', async () => {
    status(new FakeApi(), false)
    expect(screen.queryByRole('region', { name: TITLE })).not.toBeInTheDocument()
  })
})

describe('the posting screen with the cloud', () => {
  it('says the text leaves when it is on', async () => {
    const api = new FakeApi()
    api.cloud.enabled = true
    renderWithProviders(<Job api={api} />, { lang: 'en' })
    expect(await screen.findByText(/is sent to OpenAI/)).toBeInTheDocument()
  })

  it('says who read a posting it kept at home', async () => {
    const api = new FakeApi()
    api.cloud.enabled = true
    api.cloudSkipped = 'identity'
    renderWithProviders(<Job api={api} />, { lang: 'en' })
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Job description'), 'We need Python.')
    await user.click(screen.getByRole('button', { name: 'Extract requirements' }))
    expect(await screen.findByText(/seems to name a person/)).toBeInTheDocument()
  })
})
