import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { setToken } from './api.js'
import App from './App.jsx'
import Camera, { videoJobKey } from './components/Camera.jsx'

const staff = { role: 'security', timezone: 'Asia/Kolkata', site_id: 'sunrise', id: 'guard',
  full_name: 'Security Guard', site_name: 'Sunrise Apartments' }
const entry = { id: 'in', name: 'Main Entry', direction: 'entry' }
const exit = { id: 'out', name: 'Main Exit', direction: 'exit' }
const read = {
  plate: 'AP9AX6044', confidence: 0.998, first_seen_s: 8.4, captured_at: '2026-12-27T12:00:00Z',
  direction: 'entry', decision: 'allow', reason: 'resident', visit_id: 'test', crop: 'aW1n',
}
const done = { id: 'job-1', status: 'completed', results: [read], gate_id: 'in', direction: 'entry' }
const start = () => screen.getByRole('button', { name: 'Process video' })
const chooseFile = file => fireEvent.change(screen.getByLabelText('Video file'), { target: { files: [file] } })
const clip = () => new File(['sample'], 'clip.mp4', { type: 'video/mp4' })
const jobPath = '/api/sites/sunrise/video-jobs'

function mockApi({ gates = [entry, exit], ready = true, upload, status, user = staff } = {}) {
  const fetch = vi.fn(async (url, options) => {
    if (url.endsWith('/auth/me')) return Response.json(user)
    if (url.endsWith('/gates')) return Response.json(gates)
    if (url.endsWith('/passes')) return Response.json([])
    if (url === jobPath + '/status') return Response.json({ ready })
    if (url.startsWith(jobPath + '?') && upload) return upload(url, options)
    if (url === jobPath + '/job-1' && status) return status()
    throw new Error('Unexpected request ' + url)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

beforeEach(() => {
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = vi.fn(() => 'blob:clip')
    static revokeObjectURL = vi.fn()
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  setToken(null)
  sessionStorage.clear()
  history.replaceState(null, '', '/')
})

describe('Camera and video testing', () => {
  it('posts the raw file once, polls the job, then lets staff process the same clip as an exit', async () => {
    const upload = vi.fn(() => Response.json({ ...done, status: 'queued', results: [] }, { status: 202 }))
    const status = vi.fn(() => Response.json(done))
    mockApi({ upload, status })
    const onRecord = vi.fn()
    const view = render(<Camera user={staff} onRecord={onRecord} />)
    await screen.findByText('Processor ready')
    expect(start().disabled).toBe(true)
    const file = clip()
    chooseFile(file)
    expect(upload).not.toHaveBeenCalled()
    fireEvent.click(start())
    expect(await screen.findByText('AP 9 AX 6044')).toBeTruthy()
    expect(screen.getByText(/99.8% confidence/)).toBeTruthy()
    expect(screen.getByAltText('Detected plate crop').src).toBe('data:image/jpeg;base64,aW1n')
    expect(upload).toHaveBeenCalledTimes(1)
    const [url, request] = upload.mock.calls[0]
    expect(url).toBe(jobPath + '?gate_id=in')
    expect(request.body).toBe(file)
    expect(request.method).toBe('POST')
    expect(request.headers['Content-Type']).toBe('application/octet-stream')
    expect(status).toHaveBeenCalledTimes(1)
    expect(onRecord).toHaveBeenCalledTimes(1)
    view.rerender(<Camera user={staff} active={false} />)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:clip')
    view.rerender(<Camera user={staff} />)
    await screen.findByText('Processor ready')
    expect(screen.getByText('clip.mp4')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Exit' }))
    expect(screen.getByText('Main Exit')).toBeTruthy()
    upload.mockResolvedValueOnce(Response.json({ ...done, id: 'job-2', results: [] }))
    fireEvent.click(start())
    expect(await screen.findByText('No plates confirmed')).toBeTruthy()
    expect(upload.mock.calls[1][0]).toBe(jobPath + '?gate_id=out')
    expect(upload.mock.calls[1][1].body).toBe(file)
  })

  it('resumes a job without uploading again and does not grant access for an unknown plate', async () => {
    sessionStorage.setItem(videoJobKey(staff), 'job-1')
    const result = { ...read, decision: 'deny', visit_id: null, reason: 'unknown_plate', alerts: ['unknown_plate'] }
    const fetch = mockApi({ status: () => Response.json({ ...done, results: [result] }) })
    history.replaceState(null, '', '/#camera')
    setToken('staff-token')
    render(<App />)
    await screen.findByText('Denied')
    fireEvent.click(screen.getByRole('button', { name: 'Create pass' }))
    expect((await screen.findByLabelText('Vehicle number')).value).toBe('AP9AX6044')
    expect(fetch.mock.calls.every(([, opts]) => opts.method === 'GET')).toBe(true)
  })

  it('handles an expired job and allows a new upload', async () => {
    sessionStorage.setItem(videoJobKey(staff), 'job-1')
    mockApi({ status: () => Response.json({ detail: 'Expired' }, { status: 404 }) })
    render(<Camera user={staff} />)
    await screen.findByText(/result is unavailable/)
    expect(sessionStorage.getItem(videoJobKey(staff))).toBeNull()
    chooseFile(clip())
    expect(start().disabled).toBe(false)
  })

  it('rejects unsupported, empty and oversized videos before upload', async () => {
    const upload = vi.fn()
    mockApi({ upload })
    render(<Camera user={staff} />)
    await screen.findByText('Processor ready')
    chooseFile(new File(['text'], 'not-a-video.txt'))
    expect(screen.getByText(/Choose an MP4/)).toBeTruthy()
    chooseFile(new File([], 'empty.mp4'))
    expect(screen.getByText(/video is empty/)).toBeTruthy()
    chooseFile({ name: 'too-big.mov', size: 200 * 1024 * 1024 + 1 })
    expect(screen.getByText(/too large/)).toBeTruthy()
    expect(upload).not.toHaveBeenCalled()
  })

  it('supports dropping a file, multiple entry gates and processor outages', async () => {
    const gates = [entry, { ...entry, id: 'side', name: 'Side Entrance' }, exit]
    mockApi({ gates, ready: false })
    render(<Camera user={staff} />)
    await screen.findByText('Waiting for processor')
    fireEvent.drop(screen.getByText(/browse files/), { dataTransfer: { files: [clip()] } })
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'side' } })
    expect(screen.getByRole('combobox').value).toBe('side')
    expect(screen.getByText('clip.mp4')).toBeTruthy()
    expect(start().disabled).toBe(true)
  })

  it('lets a staff member retry after a failed upload', async () => {
    mockApi({ upload: () => Response.json({ detail: 'Cannot decode this clip' }, { status: 422 }) })
    render(<Camera user={staff} />)
    await screen.findByText('Processor ready')
    chooseFile(clip())
    fireEvent.click(start())
    expect(await screen.findByText('Cannot decode this clip')).toBeTruthy()
    expect(start().disabled).toBe(false)
  })

  it('does not request camera access until clicked and releases late permission on navigation', async () => {
    mockApi()
    let allow
    const stream = new Promise(resolve => { allow = resolve })
    const stop = vi.fn()
    const getUserMedia = vi.fn(() => stream)
    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } })
    vi.stubGlobal('MediaRecorder', class {})
    const view = render(<Camera user={staff} />)
    await screen.findByText('Processor ready')
    expect(getUserMedia).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Use camera' }))
    expect(getUserMedia).toHaveBeenCalledTimes(1)
    view.rerender(<Camera user={staff} active={false} />)
    await act(async () => allow({ getTracks: () => [{ stop }] }))
    expect(stop).toHaveBeenCalledTimes(1)
  })

  it('stops camera capture before processing a recorded clip and never requests audio', async () => {
    const upload = vi.fn(() => Response.json(done))
    mockApi({ upload })
    const track = { stop: vi.fn() }
    const getUserMedia = vi.fn(async () => ({ getVideoTracks: () => [track], getTracks: () => [track] }))
    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } })
    vi.stubGlobal('MediaRecorder', class {
      mimeType = 'video/webm'
      start() { this.state = 'recording' }
      stop() {
        this.state = 'inactive'
        this.ondataavailable({ data: new Blob(['sample']) })
        this.onstop()
      }
    })
    render(<Camera user={staff} />)
    await screen.findByText('Processor ready')
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Use camera' })))
    expect(getUserMedia.mock.calls[0][0].audio).toBe(false)
    fireEvent.click(screen.getByText('Start recording'))
    fireEvent.click(screen.getByText(/Stop recording/))
    expect(track.stop).toHaveBeenCalledTimes(1)
    expect(upload).not.toHaveBeenCalled()
    expect(screen.getByText('Camera recording.webm')).toBeTruthy()
    fireEvent.click(start())
    await screen.findByText('Allowed')
    expect(upload.mock.calls[0][1].body.type).toBe('video/webm')
  })

  it('keeps the source and recognition endpoints away from a resident visiting #camera', async () => {
    const fetch = mockApi({ user: { ...staff, role: 'resident', unit: 'A-101' } })
    history.replaceState(null, '', '/#camera')
    setToken('resident-token')
    render(<App />)
    await screen.findByText('No passes yet.')
    expect(screen.queryByText('Camera & video')).toBeNull()
    expect(fetch.mock.calls.some(([url]) => url.includes('video-jobs') || url.endsWith('/gates'))).toBe(false)
  })
})
