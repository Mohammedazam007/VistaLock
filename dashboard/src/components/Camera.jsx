import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CircleAlert, CircleDashed, LoaderCircle, LogIn, LogOut, ScanLine, Ticket, Video } from 'lucide-react'
import { api } from '../api.js'
import { fmtDateTime, prettyPlate } from '../format.js'
import { usePolling } from '../hooks.js'
import { Badge, Card, ErrorBox } from './ui.jsx'
import VideoSource from './VideoSource.jsx'
import './camera.css'

export const videoJobKey = user => `vl_video_${user.site_id}_${user.id}`
const directions = { entry: 'Entry', exit: 'Exit', both: 'Automatic' }
const causes = {
  unknown_plate: 'No matching registration or visitor pass',
  blacklisted: 'Blacklisted vehicle',
  no_pass: 'No active pass',
  expired_pass: 'Outside the pass window',
  valid_pass: 'Visitor pass',
  resident: 'Resident vehicle',
  staff: 'Staff vehicle',
  exit_without_entry: 'No open visit for this plate',
  double_entry: 'Previous visit automatically closed',
  out_of_order: 'A newer event is already on record',
}
const decisions = { allow: 'Allowed', deny: 'Denied', flag: 'Flagged', ignore: 'Ignored' }
const canInvite = read => read.decision === 'deny' && ['unknown_plate', 'expired_pass', 'no_pass'].includes(read.reason)

function useVideoJob(user, onRecord) {
  const path = '/sites/' + user.site_id + '/video-jobs'
  const key = videoJobKey(user)
  const [job, setJob] = useState(() => {
    const id = sessionStorage.getItem(key)
    return id ? { id, status: 'restoring' } : null
  })
  const [error, setError] = useState('')
  const onComplete = useRef(onRecord)
  onComplete.current = onRecord
  const waiting = ['restoring', 'processing', 'queued'].includes(job?.status)
  const busy = waiting || job?.status === 'uploading'
  const id = job?.id

  // A lost progress request must never resubmit footage and create another visit.
  useEffect(() => {
    if (!waiting || !id) return
    let stopped = false
    let timer
    async function check() {
      try {
        const current = await api(path + '/' + encodeURIComponent(id))
        if (stopped) return
        setError('')
        setJob(current)
        if (current.status === 'completed') onComplete.current?.()
        if (['queued', 'processing'].includes(current.status)) timer = setTimeout(check, 2000)
      } catch (err) {
        if (stopped) return
        if ([403, 404, 410].includes(err.status)) {
          sessionStorage.removeItem(key)
          setJob(null)
          setError('This video result is unavailable. Check Decisions for any recorded events.')
        } else {
          setError('Reconnecting to the video processor. Your clip will not be resubmitted.')
          timer = setTimeout(check, 4000)
        }
      }
    }
    check()
    return () => { stopped = true; clearTimeout(timer) }
  }, [id, key, path, waiting])

  function clear() {
    sessionStorage.removeItem(key)
    setJob(null)
    setError('')
  }

  async function process(file, gate) {
    if (!gate || !file || busy) return
    clear()
    setJob({ status: 'uploading', gate_id: gate.id, direction: gate.direction })
    try {
      const next = await api(path + '?gate_id=' + encodeURIComponent(gate.id), { method: 'POST', body: file })
      sessionStorage.setItem(key, next.id)
      setJob(next)
      if (next.status === 'completed') onComplete.current?.()
    } catch (err) {
      setJob(null)
      setError(err.message)
    }
  }

  return { job, process, busy, error, clear }
}

function GateSettings({ user, gateId, setGateId, job, busy, hasClip, onStart }) {
  const base = '/sites/' + user.site_id
  const gates = usePolling(() => api(base + '/gates'))
  const service = usePolling(() => api(base + '/video-jobs/status'), 10000)
  const ready = Boolean(service.data?.ready && !service.error)
  const all = gates.data || []
  const gate = all.find(g => g.id === gateId) || all.find(g => g.direction === 'entry') || all[0]
  const matching = all.filter(g => g.direction === gate?.direction)
  const options = Object.keys(directions).filter(dir => all.some(g => g.direction === dir))
  const repeat = job?.results?.length > 0 && gate?.id === job.gate_id && hasClip

  return <section className="card gate-settings">
    <header className="row">
      <h2>Gate direction</h2>
      <span className={'service ' + (ready ? 'live' : 'muted small')}>
        {ready ? 'Processor ready' : service.loading ? 'Checking…' : 'Waiting for processor'}
      </span>
    </header>
    {options.length > 0 && <div className="gate-choices" role="group" aria-label="Gate direction">
      {options.map(dir => {
        const Icon = dir === 'entry' ? LogIn : dir === 'exit' ? LogOut : CircleDashed
        return <button key={dir} disabled={busy} aria-pressed={gate?.direction === dir}
          onClick={() => setGateId(all.find(g => g.direction === dir).id)}>
          <Icon />{directions[dir]}
        </button>
      })}
    </div>}
    {matching.length > 1
      ? <label>Gate<select value={gate.id} disabled={busy} onChange={e => setGateId(e.target.value)}>
        {matching.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
      </select></label>
      : gate && <div className="gate-name"><Video />{gate.name}</div>}
    {gate?.direction === 'both' && <p className="small muted">This gate records an exit for plates already inside and an entry for all others.</p>}
    {gates.loading && <span className="muted">Loading gates…</span>}
    {gates.error && <button onClick={gates.reload}>Reload gates</button>}
    <ErrorBox msg={gates.error || (gates.data && !all.length && 'No gates configured for this site.')} />
    {!ready && !service.loading && !busy && <p className="small muted">Recognition is unavailable. This page checks again automatically.</p>}
    <div className="record-note">
      <CircleAlert />
      <span>{repeat ? 'Processing this clip again can record another event at the same gate.' :
        'Processing records real gate events using the current time. The site’s access rules apply to every plate.'}</span>
    </div>
    <button className="primary" disabled={busy || !hasClip || !ready || !gate} onClick={() => onStart(gate)}>
      {busy ? <><LoaderCircle className="spin" />{job.status === 'uploading' ? 'Uploading…' : 'Processing…'}</> :
        <><ScanLine />Process video</>}
    </button>
  </section>
}

function Progress({ job }) {
  const progress = job.status === 'processing' ? Math.round(job.progress || 0) : null
  const labels = {
    restoring: 'Retrieving the last video result…',
    uploading: 'Uploading video…',
    queued: 'Waiting for recognition…',
    processing: 'Reading number plates…',
  }
  return <section className="card job-progress" role="status">
    <div className="row"><h2>{labels[job.status]}</h2><strong>{progress !== null && progress + '%'}</strong></div>
    <progress aria-label="Video processing" max="100" value={progress ?? undefined} />
    <p className="muted small">{job.status === 'uploading' ? 'Keep this tab open while the file uploads.' :
      'You can view other dashboard pages while this runs. Return here for results.'}</p>
  </section>
}

function Outcome({ result, tz, go }) {
  const { crop, plate, direction, decision, reason, duplicate, alerts, confidence, first_seen_s, captured_at } = result
  return <article className="video-read">
    {crop ? <img src={'data:image/jpeg;base64,' + crop} alt="Detected plate crop" /> :
      <div className="no-crop"><ScanLine /></div>}
    <div>
      <strong className="plate">{prettyPlate(plate)}</strong>
      <p className="small muted">{Number(first_seen_s).toFixed(1)}s into clip · {Math.round(confidence * 1000) / 10}% confidence</p>
    </div>
    <div className="video-decision">
      <div><Badge kind={decision}>{decisions[decision] || decision}</Badge>
        <strong>{directions[direction]}</strong></div>
      <p>{causes[reason] || reason?.replaceAll('_', ' ')}</p>
      {duplicate && <p className="muted">Previous decision shown for a repeat read. No new event.</p>}
      {alerts?.length > 0 && <p className="video-alert">Alert · {alerts.join(', ').replaceAll('_', ' ')}</p>}
    </div>
    {canInvite(result) ? <button onClick={() => go('passes', plate)}><Ticket />Create pass</button> :
      <span className="muted small">{fmtDateTime(captured_at, tz)}</span>}
  </article>
}

export default function Camera({ user, go, active = true, onRecord }) {
  const { job, busy, error, clear, process } = useVideoJob(user, onRecord)
  const [clip, setClip] = useState(null)
  const [selected, setSelected] = useState(null)
  if (!active) return null
  const complete = job?.status === 'completed'
  const reads = job?.results || []
  const nextGate = complete && job.direction === 'entry' && reads.every(r => r.visit_id)
  let guidance = 'Review flagged movements in Alerts. Check the visit history for entry and exit times.'
  if (nextGate && clip) guidance = 'To test departure with this clip, select Exit and process again.'
  if (reads.some(canInvite)) guidance = 'Verify the plate before approving a visitor pass. Process the clip again after approval to record entry.'
  function choose(file) {
    setClip(file)
    clear()
  }

  return <>
    <div className="video-workspace">
      <VideoSource file={clip} onChoose={choose} busy={busy} />
      <GateSettings user={user} gateId={selected || job?.gate_id} setGateId={setSelected} job={job}
        busy={busy} hasClip={!!clip} onStart={gate => { setSelected(gate.id); process(clip, gate) }} />
    </div>
    <ErrorBox msg={error || job?.error} />
    {busy && <Progress job={job} />}
    {!busy && <Card title={complete ? 'Recognition results' : 'Plate recognition'}
      actions={complete && <button onClick={() => go('decisions')}>View decisions <ArrowRight /></button>}>
      {complete && reads.length > 0 ? <>
        {reads.map((r, i) => <Outcome key={i} result={r} tz={user.timezone} go={go} />)}
        <div className="video-result-footer">
          <span className="small muted">{guidance}</span>
          <button onClick={() => go('logs')}>Entry / exit log <ArrowRight /></button>
        </div>
      </> : <div className="no-reads">
        {complete ? <CircleAlert /> : <ScanLine />}
        <div><strong>{complete ? 'No plates confirmed' : clip ? 'Review your gate selection' : 'Waiting for a video'}</strong>
          <p className="muted small">{complete ? 'No gate events were recorded. Try a clearer clip with the full plate visible for several frames.' :
            'Plate images, confidence scores and access decisions will appear here.'}</p></div>
      </div>}
    </Card>}
  </>
}
