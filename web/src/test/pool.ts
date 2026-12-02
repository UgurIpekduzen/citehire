import { screen } from '@testing-library/react'
import type userEvent from '@testing-library/user-event'

// Steps of the pool page that many tests share: open the side panel, choose
// files, and send the files listed.

type User = ReturnType<typeof userEvent.setup>

export const FILES = 'Choose files (.pdf, .png, .jpg)'

// Open the side panel that adds CVs, unless it is open.
export async function openPanel(user: User): Promise<void> {
  if (screen.queryByRole('dialog', { name: 'Add CVs' }) !== null) return
  await user.click(await screen.findByRole('button', { name: '+ Add CVs' }))
  await screen.findByRole('dialog', { name: 'Add CVs' })
}

// Choose files in the panel; they are listed, not sent.
export async function pickFiles(user: User, files: File | File[]): Promise<void> {
  await openPanel(user)
  await user.upload(screen.getByLabelText(FILES), files)
}

// Send the files listed in the panel.
export async function sendListed(user: User): Promise<void> {
  await user.click(screen.getByRole('button', { name: /^Add \d+ CVs$/ }))
}

// Choose files and send them.
export async function addFiles(user: User, files: File | File[]): Promise<void> {
  await pickFiles(user, files)
  await sendListed(user)
}
