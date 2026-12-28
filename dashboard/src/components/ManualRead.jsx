import { useEffect, useRef, useState } from 'react'
import { ScanLine, X } from 'lucide-react'
import { api } from '../api.js'
import { prettyPlate } from '../format.js'
import { usePolling } from '../hooks.js'
import { Badge, ErrorBox } from './ui.jsx'

export default function ManualRead({ user, onClose, onRecord }) {
  const dialog = useRef()
  const [plate, setPlate] = useState('')
  const [gate, setGate] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const base = '/sites/' + user.site_id
  const gates = usePolling(() => api(base + '/gates'))
  useEffect(() => {
    dialog.current.showModal()
  }, [])

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      setResult(await api(base + '/manual-reads', { method: 'POST', body: { plate, gate_id: gate } }))
      onRecord()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <dialog ref={dialog} onCancel={onClose} aria-labelledby="record-title">
      <div className="row">
        <h2 id="record-title">Record a plate</h2>
        <button className="icon" aria-label="Close" onClick={onClose}><X /></button>
      </div>
      {result ? <div className="read-result" role="status">
        <Badge>{result.decision}</Badge>
        <h2 className="plate">{prettyPlate(result.plate)}</h2>
        <p>{result.direction} · {result.reason.replaceAll('_', ' ')}</p>
        {result.duplicate && <p className="muted">Recent repeat read. The previous decision is shown.</p>}
        {result.alerts.length > 0 && <p>Alert raised · {result.alerts.join(', ').replaceAll('_', ' ')}</p>}
        <button className="primary" onClick={onClose}>Done</button>
      </div> :
      <form onSubmit={submit}>
        <p className="muted">Use this when a camera misses a vehicle. This records a real gate event under your account and applies the site’s access rules.</p>
        <label>Gate<select required value={gate} onChange={e => setGate(e.target.value)}>
          <option value="">Choose gate</option>
          {gates.data?.map(g => <option key={g.id} value={g.id}>{g.name} · {g.direction}</option>)}
        </select></label>
        <label>Vehicle number<input required placeholder="TS09AB1234" value={plate}
          onChange={e => setPlate(e.target.value.toUpperCase())} /></label>
        <ErrorBox msg={error || gates.error || (gates.data?.length === 0 && 'No gates configured.')} />
        <button className="primary" disabled={busy || !gate || !plate.trim()}><ScanLine />{busy ? 'Recording…' : 'Record and check access'}</button>
      </form>}
    </dialog>
  )
}
