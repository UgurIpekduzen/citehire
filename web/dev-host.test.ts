import { describe, expect, it } from 'vitest'
import { devHost } from './dev-host.ts'

describe('the address of the dev server', () => {
  it('is the loopback on the host network whatever DEV_HOST says', () => {
    expect(devHost({ CITEHIRE_NETWORK: 'host', DEV_HOST: '0.0.0.0' })).toBe('127.0.0.1')
    expect(devHost({ CITEHIRE_NETWORK: ' host ' })).toBe('127.0.0.1')
  })

  it('follows DEV_HOST in a container of its own', () => {
    expect(devHost({ CITEHIRE_NETWORK: '', DEV_HOST: '0.0.0.0' })).toBe('0.0.0.0')
    expect(devHost({ DEV_HOST: '0.0.0.0' })).toBe('0.0.0.0')
  })

  it('is the loopback when nothing is set', () => {
    expect(devHost({})).toBe('127.0.0.1')
    expect(devHost({ DEV_HOST: '' })).toBe('127.0.0.1')
  })
})
