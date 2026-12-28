import { useCallback, useEffect, useRef, useState } from 'react'

const initial = { data: null, error: null, loading: true }

// Load data now and then every `ms` milliseconds. `deps` re-trigger a load (e.g. filters).
export function usePolling(fn, ms = 0, deps = []) {
  const [state, setState] = useState(initial)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const sequence = useRef(0)
  const pending = useRef(false)
  const active = useRef(false)

  const load = useCallback(async () => {
    if (!active.current) return
    const request = ++sequence.current
    pending.current = true
    try {
      const data = await fnRef.current()
      if (request === sequence.current) setState({ data, error: null, loading: false })
    } catch (e) {
      if (request === sequence.current) setState((s) => ({ ...s, error: e.message, loading: false }))
    } finally {
      if (request === sequence.current) pending.current = false
    }
  }, [])

  useEffect(() => {
    active.current = true
    setState(initial)
    load()
    // Manual refreshes can supersede a pending poll. Scheduled polls wait for it.
    const id = ms ? setInterval(() => { if (!pending.current) load() }, ms) : null
    return () => {
      active.current = false
      sequence.current++
      clearInterval(id)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, ms, ...deps])

  return { ...state, reload: load }
}
