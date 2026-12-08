import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import { I18nProvider } from '../i18n/I18nProvider'
import { InfoTip } from './InfoTip'
import { Modal } from './Modal'

it('closes only the note with Escape in a window', async () => {
  const user = userEvent.setup()
  const close = vi.fn()
  render(
    <I18nProvider>
      <Modal labelledBy="title" onClose={close} variant="side">
        <h2 id="title">Window</h2>
        <InfoTip label="Files">The note</InfoTip>
      </Modal>
    </I18nProvider>,
  )

  await user.click(screen.getByRole('button', { name: /Files/ }))
  expect(screen.getByRole('note')).toHaveTextContent('The note')
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('note')).not.toBeInTheDocument()
  expect(close).not.toHaveBeenCalled()

  // With no note open the key is the window's again.
  await user.keyboard('{Escape}')
  expect(close).toHaveBeenCalledOnce()
})
