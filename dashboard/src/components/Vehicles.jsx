import { useRef, useState } from 'react'
import { api } from '../api.js'
import { prettyPlate } from '../format.js'
import { usePolling } from '../hooks.js'
import { Badge, Card, Empty, ErrorBox } from './ui.jsx'

export default function Vehicles({ user }) {
  const plateInput = useRef(null)
  const canEdit = user.role === 'admin'
  const [form, setForm] = useState({ plate: '', owner_name: '', role: 'resident', unit: '' })
  const [editing, setEditing] = useState(null)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { data, error: loadError, reload, loading } = usePolling(() => api(`/sites/${user.site_id}/vehicles`), 0)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const filtered = data?.filter(v => [v.plate, v.owner_name, v.unit, v.role].some(
    value => value?.toLowerCase().replace(/\s/g, '').includes(query.toLowerCase().replace(/\s/g, ''))))
  function reset() {
    setEditing(null)
    setForm({ plate: '', owner_name: '', role: 'resident', unit: '' })
    setError('')
  }

  async function add(e) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await api(`/sites/${user.site_id}/vehicles${editing ? '/' + editing : ''}`, {
        method: editing ? 'PUT' : 'POST',
        body: { ...form, owner_name: form.owner_name || null, unit: form.unit || null },
      })
      reset()
      setQuery('')
      await reload()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <>
      {canEdit && (
        <Card title={editing ? 'Edit vehicle' : 'Register a vehicle'}>
          <form className="filters" onSubmit={add}>
            <label>Vehicle number<input ref={plateInput} required placeholder="TS09AB1234" value={form.plate} onChange={set('plate')} /></label>
            <label>Owner<input value={form.owner_name} onChange={set('owner_name')} /></label>
            <label>Unit / dept<input value={form.unit} onChange={set('unit')} /></label>
            <label>Role
              <select value={form.role} onChange={set('role')}>
                <option value="resident">Resident</option>
                <option value="staff">Staff</option>
                <option value="blacklisted">Blacklisted</option>
              </select>
            </label>
            <button className="primary" disabled={busy}>{editing ? 'Save changes' : 'Register'}</button>
            {editing && <button type="button" onClick={reset}>Cancel</button>}
          </form>
          <ErrorBox msg={error} />
        </Card>
      )}
      <Card title="Vehicle registry" actions={<input type="search" aria-label="Search registry" placeholder="Search plate, owner or unit" value={query} onChange={e => setQuery(e.target.value)} />}>
        <ErrorBox msg={loadError} />
        {loading && <Empty>Loading vehicles...</Empty>}
        {filtered?.length === 0 && <Empty>No matching vehicles.</Empty>}
        {filtered?.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Plate</th><th>Owner</th><th>Unit / dept</th><th>Role</th>{canEdit && <th />}</tr></thead>
              <tbody>
                {filtered.map((v) => (
                  <tr key={v.id}>
                    <td className="plate">{prettyPlate(v.plate)}</td>
                    <td>{v.owner_name || '—'}</td>
                    <td>{v.unit || '—'}</td>
                    <td><Badge kind={v.role === 'blacklisted' ? 'deny' : v.role}>{v.role}</Badge></td>
                    {canEdit && <td><button onClick={() => {
                      setEditing(v.id)
                      setError('')
                      setForm({ plate: v.plate, role: v.role, owner_name: v.owner_name || '', unit: v.unit || '' })
                      plateInput.current.focus()
                    }}>Edit</button></td>}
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
