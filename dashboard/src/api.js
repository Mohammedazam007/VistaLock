// Tiny fetch wrapper. The JWT lives in sessionStorage (cleared when the tab closes).
let token = sessionStorage.getItem('gs_token')

export function setToken(t) {
  token = t
  if (t) sessionStorage.setItem('gs_token', t)
  else sessionStorage.removeItem('gs_token')
}

export const hasToken = () => Boolean(token)

export async function api(path, { method = 'GET', body } = {}) {
  const session = token
  const upload = body instanceof Blob
  let res
  try {
    res = await fetch('/api' + path, {
      method,
      signal: AbortSignal.timeout?.(upload ? 300000 : 15000),
      headers: {
        'Content-Type': upload ? 'application/octet-stream' : 'application/json',
        ...(session ? { Authorization: `Bearer ${session}` } : {}),
      },
      body: upload ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch (err) {
    if (err.name === 'TimeoutError') throw new Error('VistaLock took too long to respond. Please try again.')
    throw new Error('Could not reach VistaLock. Check your connection and try again.')
  }
  if (res.status === 401 && session && session === token) {
    setToken(null)
    window.dispatchEvent(new Event('gs-logout'))   // expired or revoked session
  }
  if (res.status === 204) return null
  const result = await res.json().catch(() => null)
  if (res.ok && result !== null) return result
  let detail = result?.detail
  if (Array.isArray(detail)) detail = detail.map(d => d.msg?.replace(/^Value error, /, '')).join('. ')
  if (res.status === 413 && !detail) detail = 'Video too large. Choose a file up to 200 MB.'
  if (detail) throw Object.assign(new Error(detail), { status: res.status })
  if (res.ok || res.status >= 500) throw new Error('VistaLock is temporarily unavailable. Please try again.')
  throw Object.assign(new Error(res.statusText || `Request failed (${res.status}).`), { status: res.status })
}
