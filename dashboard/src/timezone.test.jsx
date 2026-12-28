import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { api, hasToken, setToken } from './api.js'
import Logs from './components/Logs.jsx'
import Passes from './components/Passes.jsx'
import { siteDayBoundary, siteInput, siteInstant } from './format.js'
import { usePolling } from './hooks.js'

const site = { site_id: 'site', timezone: 'Asia/Kolkata', role: 'resident', unit: 'A-101' }
const json = data => Promise.resolve(Response.json(data))

afterEach(() => {
  vi.unstubAllGlobals()
  setToken(null)
})

describe('site time', () => {
  it('round trips fractional UTC offsets across midnight', () => {
    const instant = '2026-06-30T18:15:00.000Z'
    expect(siteInput(new Date(instant), 'Asia/Kathmandu')).toBe('2026-07-01T00:00')
    expect(siteInstant('2026-07-01T00:00', 'Asia/Kathmandu')).toBe(instant)
  })

  it('prevents skipped and repeated clock times from silently changing access', () => {
    expect(() => siteInstant('2026-03-08T02:30', 'America/New_York')).toThrow('does not exist')
    expect(() => siteInstant('2026-11-01T01:30', 'America/New_York')).toThrow('occurs twice')
    expect(siteDayBoundary('2026-03-08', 'America/New_York')).toBe('2026-03-08T05:00:00.000Z')
    expect(siteDayBoundary('2026-03-08', 'America/New_York', true)).toBe('2026-03-09T03:59:59.999999Z')
  })

  it('sends the complete selected date to the visits endpoint', async () => {
    const fetch = vi.fn(() => json([]))
    vi.stubGlobal('fetch', fetch)
    render(<Logs user={site} />)
    await screen.findByText('No visits match.')
    for (const name of ['From', 'To']) {
      fireEvent.change(screen.getByLabelText(name), { target: { value: '2026-01-02' } })
    }
    fireEvent.click(screen.getByText('Search'))
    await screen.findByText('No visits match.')
    const query = new URL(fetch.mock.lastCall[0], 'http://localhost').searchParams
    expect(query.get('date_from')).toBe('2026-01-01T18:30:00.000Z')
    expect(query.get('date_to')).toBe('2026-01-02T18:29:59.999999Z')
  })

  it('creates passes using the site clock and refreshes the pass list', async () => {
    const fetch = vi.fn((url, options) => json(options.method === 'POST' ? { plate: 'TEST1' } : []))
    vi.stubGlobal('fetch', fetch)
    render(<Passes user={site} />)
    await screen.findByText('No passes yet.')
    fireEvent.change(screen.getByLabelText('Vehicle number'), { target: { value: 'TEST1' } })
    fireEvent.change(screen.getByLabelText('Valid from'), { target: { value: '2099-06-01T08:30' } })
    fireEvent.change(screen.getByLabelText('Valid until'), { target: { value: '2099-06-01T10:00' } })
    fireEvent.click(screen.getByText('Approve'))
    await screen.findByText('Pass approved for TEST1.')
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toMatchObject({
      valid_from: '2099-06-01T03:00:00.000Z', valid_until: '2099-06-01T04:30:00.000Z',
    })
    expect(fetch.mock.lastCall[1].method).toBe('GET')
  })
})

describe('stale responses', () => {
  it('keeps the latest filter results if an earlier search returns late', async () => {
    let resolve
    const delayed = new Promise(done => { resolve = done })
    const { result, rerender } = renderHook(filter => usePolling(
      () => filter === 'old' ? delayed : Promise.resolve('new'), 0, [filter],
    ), { initialProps: 'old' })
    rerender('new')
    await waitFor(() => expect(result.current.data).toBe('new'))
    await act(async () => resolve('old'))
    expect(result.current.data).toBe('new')
  })

  it('does not sign a new session out on a previous session’s 401', async () => {
    setToken('old')
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ detail: 'expired' }, { status: 401 })))
    const pending = api('/auth/me')
    setToken('new')
    await expect(pending).rejects.toThrow('expired')
    expect(hasToken()).toBe(true)
  })
})
