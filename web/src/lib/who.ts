import type { Interview } from '../api/client'

// What an interview is called on the screen of the interviews: the
// candidate's name once the server gave it (a sent invitation, asked for by
// a role of the application), else the pseudonym. A name is easier to keep in
// mind than a code, and the team meets the person by name.
export function whoOf(interview: Interview): string {
  return interview.name ?? interview.pseudonym
}
