import { describe, expect, it } from 'vitest'
import { answer } from './dev-key.ts'

const own = { 'sec-fetch-site': 'same-origin', host: '127.0.0.1:5173', 'x-signin-code': 'c-1' }

describe('the development key route', () => {
  it('gives the key to the page of its own origin on the loopback', () => {
    expect(answer(own, 'GET', 'k-1', 'c-1')).toEqual({ status: 200, body: 'k-1' })
    expect(answer({ ...own, host: 'localhost:5173' }, 'GET', 'k-1', 'c-1').status).toBe(200)
  })

  it.each([
    ['another site', { ...own, 'sec-fetch-site': 'cross-site' }],
    ['no mark of the browser', { host: '127.0.0.1:5173', 'x-signin-code': 'c-1' }],
    ['a program that knows the header', { ...own, 'x-signin-code': undefined }],
    ['a wrong code', { ...own, 'x-signin-code': 'c-2' }],
    ['a rebinding host name', { ...own, host: 'evil.example:5173' }],
    ['another port', { ...own, host: '127.0.0.1:8000' }],
  ])('answers nothing to %s', (_name, headers) => {
    expect(answer(headers, 'GET', 'k-1', 'c-1')).toEqual({ status: 404, body: '' })
  })

  it('answers nothing without a key or to another method', () => {
    expect(answer(own, 'GET', undefined, 'c-1').status).toBe(404)
    expect(answer(own, 'GET', '', 'c-1').status).toBe(404)
    expect(answer(own, 'POST', 'k-1', 'c-1').status).toBe(404)
    expect(answer({ ...own, 'x-signin-code': '' }, 'GET', 'k-1', '').status).toBe(404)
  })
})
