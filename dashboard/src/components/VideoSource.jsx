import { useEffect, useRef, useState } from 'react'
import { Camera, CloudUpload, FileVideo, LoaderCircle, Video, X } from 'lucide-react'
import { ErrorBox } from './ui.jsx'

const allowed = /\.(mp4|mov|webm|avi|mkv)$/i
const maxBytes = 200 * 1024 * 1024
const stopTracks = stream => stream?.getTracks().forEach(track => track.stop())

// Mount the recorder only after the operator explicitly requests camera access.
function Recorder({ onClose, onFile }) {
  const preview = useRef()
  const recorder = useRef()
  const [ready, setReady] = useState(false)
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')

  useEffect(() => {
    let stream
    let closed = false
    async function connect() {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        setError('Camera recording requires a supported browser on localhost or HTTPS. You can still upload a video.')
        return
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        })
        if (closed) return stopTracks(stream)
        preview.current.srcObject = stream
        stream.getVideoTracks()[0].onended = () => {
          if (!closed) setError('The camera disconnected. Close it and try again.')
        }
        setReady(true)
      } catch {
        if (!closed) setError('Could not open the camera. Check browser permissions or upload a video instead.')
      }
    }
    connect()
    return () => {
      closed = true
      const active = recorder.current
      if (active) {
        active.onstop = active.ondataavailable = active.onerror = null
        if (active.state === 'recording') active.stop()
      }
      stopTracks(stream)
    }
  }, [])

  useEffect(() => {
    if (!recording) return
    const startTime = Date.now()
    const interval = setInterval(() => setSeconds(Math.floor((Date.now() - startTime) / 1000)), 1000)
    const timeout = setTimeout(stop, 60000)
    return () => { clearInterval(interval); clearTimeout(timeout) }
  }, [recording])

  function stop() {
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }

  function start() {
    try {
      const parts = []
      const capture = new MediaRecorder(preview.current.srcObject, { videoBitsPerSecond: 4000000 })
      recorder.current = capture
      capture.ondataavailable = e => { if (e.data.size) parts.push(e.data) }
      capture.onstop = () => {
        const ext = capture.mimeType.startsWith('video/mp4') ? 'mp4' : 'webm'
        onFile(new File(parts, 'Camera recording.' + ext, { type: capture.mimeType }))
      }
      capture.onerror = () => {
        capture.onstop = null
        setError('The recording failed. Close the camera and try again.')
        stopTracks(preview.current?.srcObject)
      }
      capture.start()
      setRecording(true)
    } catch {
      setError('This browser could not record the video. Try uploading a clip instead.')
      stopTracks(preview.current?.srcObject)
    }
  }

  return <div className="recorder">
    {!ready && !error && <p><LoaderCircle className="spin" /> Waiting for camera permission…</p>}
    <video aria-label="Camera preview" hidden={!ready || !!error} ref={preview} muted autoPlay playsInline />
    <ErrorBox msg={error} />
    <div className="video-source-actions">
      <button onClick={onClose}>Close camera</button>
      {recording
        ? <button className="record" disabled={!!error} onClick={stop}>Stop recording · {seconds}s</button>
        : <button className="primary" disabled={!ready || !!error} onClick={start}><Video />Start recording</button>}
    </div>
  </div>
}

function Clip({ file, busy, onRemove, onTooLong }) {
  const [preview, setPreview] = useState('')
  const [unplayable, setUnplayable] = useState(false)
  useEffect(() => {
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  return <>
    {unplayable
      ? <div className="no-preview"><FileVideo /><p>Preview unavailable for this format. You can still process the file.</p></div>
      : <video src={preview || undefined} controls muted playsInline preload="metadata" aria-label="Video preview"
        onLoadedMetadata={e => {
          const duration = e.currentTarget.duration
          if (Number.isFinite(duration) && duration > 300 && !busy) onTooLong()
        }}
        onError={() => setUnplayable(true)} />}
    <div className="video-file">
      <FileVideo /><strong title={file.name}>{file.name}</strong>
      <span className="muted small">{(file.size / 1048576).toFixed(1)} MB</span>
      <button className="icon" aria-label="Remove video" disabled={busy} onClick={onRemove}><X /></button>
    </div>
  </>
}

export default function VideoSource({ file, onChoose, busy }) {
  const input = useRef()
  const [camera, setCamera] = useState(false)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)

  function choose(files) {
    if (busy || !files.length) return
    const item = files[0]
    setCamera(false)
    if (files.length !== 1) return setError('Choose one video at a time.')
    if (!allowed.test(item.name)) return setError('Choose an MP4, MOV, WebM, AVI or MKV file.')
    if (!item.size) return setError('This video is empty. Choose another clip.')
    if (item.size > maxBytes) return setError('This video is too large. Choose a file up to 200 MB.')
    setError('')
    onChoose(item)
  }

  return <section className="card video-source">
    <header className="row"><h2>Video source</h2>
      {camera ? <span className="small muted">Up to 60s · No audio</span>
        : !file && <button disabled={busy} onClick={() => { setError(''); setCamera(true) }}><Camera />Use camera</button>}
    </header>
    {camera ? <Recorder onClose={() => setCamera(false)} onFile={recording => choose([recording])} /> :
      file ? <Clip file={file} busy={busy} onRemove={() => onChoose(null)}
        onTooLong={() => { onChoose(null); setError('Choose a clip up to 5 minutes long.') }} /> : <>
        <input ref={input} type="file" hidden aria-label="Video file" accept=".mp4,.mov,.webm,.avi,.mkv"
          onChange={event => { choose(event.target.files); event.target.value = '' }} disabled={busy} />
        <button className={'video-drop' + (dragging ? ' dragging' : '')} disabled={busy}
          onDragOver={e => { e.preventDefault(); setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={e => { e.preventDefault(); setDragging(false); choose(e.dataTransfer.files) }}
          onClick={() => input.current.click()}>
          <span className="upload-icon"><CloudUpload /></span>
          <strong>Drop a video here or <span>browse files</span></strong>
          <span className="muted">MP4, MOV, WebM, AVI or MKV</span>
          <span className="muted">Up to 5 minutes · 200 MB</span>
        </button>
      </>}
    <ErrorBox msg={error} />
  </section>
}
