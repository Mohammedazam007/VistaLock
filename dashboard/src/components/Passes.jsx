import { useState } from 'react'
import { api } from '../api.js'
import { fmtDate, fmtTime, prettyPlate, siteInput, siteInstant } from '../format.js'
import { usePolling } from '../hooks.js'
import { Badge, Card, Empty, ErrorBox } from './ui.jsx'

const freshForm = (tz, now = Date.now()) => ({
  plate: '', visitor_name: '', host_unit: '',
  from: siteInput(now, tz), until: siteInput(now + 3 * 3600 * 1000, tz),
})

export default function Passes({ user, go, passPlate = '' }) {
  const isResident = user.role === 'resident'
  const tz = user.timezone
  const [form, setForm] = useState(() => ({ ...freshForm(tz), plate: passPlate }))
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const { data, error: loadError, loading, reload } = usePolling(() => api(`/sites/${user.site_id}/passes`), 10000, [user.site_id])
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  async function create(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setStatus('')
    try {
      const from = siteInstant(form.from, tz)
      const until = siteInstant(form.until, tz)
      if (until <= from) throw new Error('Choose an end time after the start time.')
      if (Date.parse(until) <= Date.now()) throw new Error('Choose an end time in the future.')
      const pass = await api(`/sites/${user.site_id}/passes`, {
        method: 'POST',
        body: {
          plate: form.plate,
          visitor_name: form.visitor_name.trim() || null,
          host_unit: isResident ? null : form.host_unit.trim() || null,
          valid_from: from,
          valid_until: until,
        },
      })
      setForm(freshForm(tz))
      setStatus(`Pass approved for ${prettyPlate(pass.plate)}.`)
      await reload()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  async function revoke(pass) {
    setBusy(true)
    setError('')
    setStatus('')
    try {
      await api(`/sites/${user.site_id}/passes/${pass.id}/revoke`, { method: 'POST' })
      setStatus(`Pass revoked for ${prettyPlate(pass.plate)}.`)
      await reload()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <>
      <Card title="Approve a visitor vehicle" actions={passPlate && <button onClick={() => go('camera')}>Back to video</button>}>
        {passPlate && !status && <p>Check the recognized plate against the vehicle before approving this pass.</p>}
        <p className="muted small">Set the visitor’s entry window in site time ({tz}).</p>
        <form className="filters" onSubmit={create}>
          <label>Vehicle number<input required placeholder="TS09AB1234" value={form.plate} onChange={set('plate')} /></label>
          <label>Visitor name<input value={form.visitor_name} onChange={set('visitor_name')} /></label>
          {!isResident && <label>Host unit<input placeholder="A-101" value={form.host_unit} onChange={set('host_unit')} /></label>}
          <label>Valid from<input type="datetime-local" required value={form.from} onChange={set('from')} /></label>
          <label>Valid until<input type="datetime-local" required min={form.from} value={form.until} onChange={set('until')} /></label>
          <button className="primary" disabled={busy}>Approve</button>
        </form>
        <ErrorBox msg={error} />
        {status && <p role="status">{status}</p>}
      </Card>

      <Card title={isResident ? `Passes for ${user.unit}` : 'All visitor passes'}>
        <ErrorBox msg={loadError} />
        {loading && <Empty>Loading passes…</Empty>}
        {data?.length === 0 && <Empty>No passes yet.</Empty>}
        {data?.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Plate</th><th>Visitor</th><th>Unit</th><th>From</th><th>Until</th><th>State</th><th /></tr></thead>
              <tbody>
                {data.map((p) => (
                  <tr key={p.id}>
                    <td className="plate">{prettyPlate(p.plate)}</td>
                    <td>{p.visitor_name || '—'}</td>
                    <td>{p.host_unit || '—'}</td>
                    <td>{fmtDate(p.valid_from, user.timezone)} {fmtTime(p.valid_from, user.timezone).slice(0, 5)}</td>
                    <td>{fmtDate(p.valid_until, user.timezone)} {fmtTime(p.valid_until, user.timezone).slice(0, 5)}</td>
                    <td><Badge>{p.state}</Badge></td>
                    <td>{(p.state === 'active' || p.state === 'upcoming') && <button disabled={busy} onClick={() => revoke(p)}>Revoke</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  )
}
