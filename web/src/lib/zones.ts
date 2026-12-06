// How a time zone's code reads for a person, for the header of the
// calendar card; the box that picks a zone is components/ZoneField.tsx.
import type { TextKey } from '../locales'

// A zone's place for a person: its city and region in the screen's
// language ("Istanbul, Avrupa"), or the code itself when it has no region.
export function placeOf(code: string, t: (key: TextKey) => string): string {
  const segments = code.split('/')
  if (segments.length < 2) return code
  const city = segments[segments.length - 1].replace(/_/g, ' ')
  return `${city}, ${t(`common.zone.${segments[0]}` as TextKey)}`
}
