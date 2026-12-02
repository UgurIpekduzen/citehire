// The name of the person of the team this tab works as, remembered for the
// open tab so it is not picked again on every screen. It is a label, not a
// login: see team/TeamProvider.
export const APPROVER_KEY = 'citehire.approver'

export function storedApprover(): string {
  try {
    return window.sessionStorage.getItem(APPROVER_KEY) ?? ''
  } catch {
    return ''
  }
}
