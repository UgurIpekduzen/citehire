import { useEffect, useState } from 'react'
import type { Api, Schedule } from './client'

// The working hours of the server, read once (and replaced when they are
// changed on a screen). A screen still works when they
// cannot be read: it only shows no hours (the server refuses a bad time).
export function useSchedule(api: Api): [Schedule | null, (schedule: Schedule) => void] {
  const [schedule, setSchedule] = useState<Schedule | null>(null)
  useEffect(() => {
    let current = true
    api
      .readSchedule()
      .then((found) => {
        if (current) setSchedule(found)
      })
      .catch(() => {})
    return () => {
      current = false
    }
  }, [api])
  return [schedule, setSchedule]
}
