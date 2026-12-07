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
    status()
    const block = await screen.findByRole('region', { name: TITLE })
    expect(within(block).getByText('Off')).toBeInTheDocument()
    expect(within(block).getByRole('button', { name: 'Turn on' })).toBeDisabled()
    expect(within(block).getByText(/A CV is never sent/)).toBeInTheDocument()
  })

  it('takes a key, turns on and never shows the key', async () => {
    const { api, user } = status()
    const block = await screen.findByRole('region', { name: TITLE })
    await user.type(within(block).getByLabelText('Your OpenAI key'), KEY)
    await user.click(within(block).getByRole('button', { name: 'Save the key' }))
    expect(within(block).getByLabelText('Your OpenAI key')).toHaveValue('')
    await user.click(await within(block).findByRole('button', { name: 'Turn on' }))
    expect(await within(block).findByText('On')).toBeInTheDocument()
    expect(api.cloudChanges).toEqual([{ key: KEY }, { enabled: true }])
    expect(block).not.toHaveTextContent(KEY)
    await user.click(within(block).getByRole('button', { name: 'Erase the key' }))
    expect(await within(block).findByText('Off')).toBeInTheDocument()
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
