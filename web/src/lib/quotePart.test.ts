import { describe, expect, it } from 'vitest'
import { quotePart } from './quotePart'

describe('quotePart', () => {
  it('keeps a quote of one line whole', () => {
    expect(quotePart('Wrote Python services and REST endpoints.')).toBe(
      'Wrote Python services and REST endpoints.',
    )
  })

  it('cuts at the first joined bullet', () => {
    expect(
      quotePart('Builds Python microservices. - Works with Postgres and ships Docker containers.'),
    ).toBe('Builds Python microservices. …')
  })

  it('cuts at a line break', () => {
    expect(quotePart('Led the backend team\nShipped the billing service')).toBe(
      'Led the backend team …',
    )
  })

  it('leaves a range of years alone', () => {
    expect(quotePart('Software Developer, Redfern Labs, 2019 - 2021')).toBe(
      'Software Developer, Redfern Labs, 2019 - 2021',
    )
  })

  it('drops a leading bullet mark', () => {
    expect(quotePart('- Wrote Python scripts.')).toBe('Wrote Python scripts.')
  })

  it('cuts before a Turkish capital', () => {
    expect(quotePart('Python servisleri yazdı. - İzmir ofisinde çalıştı.')).toBe(
      'Python servisleri yazdı. …',
    )
  })
})
