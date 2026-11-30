// The name a person decides under, remembered for the open tab so it is not
// typed for every request. It is a label, not a login.
export const APPROVER_KEY = 'citehire.approver'

export function storedApprover(): string {
  try {
    return window.sessionStorage.getItem(APPROVER_KEY) ?? ''
  } catch {
    return ''
  }
}
