import { useState } from 'react'
import { ArrowRight, Eye, EyeOff, House, KeyRound, Mail, ShieldCheck, UserRoundCog } from 'lucide-react'
import { api, setToken } from '../api.js'
import { ErrorBox } from './ui.jsx'
import Brand from './Brand.jsx'
import GateScene from './GateScene.jsx'

const demos = (import.meta.env.DEV || import.meta.env.VITE_DEMO === 'true') && [
  ['Admin', UserRoundCog, 'admin', 'admin123'],
  ['Security', ShieldCheck, 'guard', 'guard123'],
  ['Resident', House, 'ravi', 'resident123'],
]

export default function Login({ onLogin }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function signIn(email, password) {
    setBusy(true)
    setError('')
    try {
      const r = await api('/auth/login', { method: 'POST', body: { email, password } })
      setToken(r.access_token)
      onLogin(r.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <section className="scene">
        <GateScene />
        <Brand />
        <div className="intro">
          <h1>Vehicle access,<br /><span>under control.</span></h1>
          <p>Monitor entries, manage visitor passes and respond to gate alerts in one place.</p>
        </div>
      </section>
      <div className="login-panel">
        <form className="login" onSubmit={e => { e.preventDefault(); signIn(email.trim(), password) }}>
          <h2>Welcome back</h2>
          <p className="muted">Sign in to your VistaLock account</p>
          <label htmlFor="email">Email address</label>
          <div className="field">
            <Mail />
            <input id="email" type="email" autoComplete="username" placeholder="you@example.com"
              value={email} onChange={e => setEmail(e.target.value)} required />
          </div>
          <label htmlFor="password">Password</label>
          <div className="field">
            <KeyRound />
            <input id="password" type={visible ? 'text' : 'password'} autoComplete="current-password"
              placeholder="Enter your password" value={password} onChange={e => setPassword(e.target.value)} required />
            <button type="button" className="icon" aria-label={visible ? 'Hide password' : 'Show password'}
              onClick={() => setVisible(!visible)}>{visible ? <EyeOff /> : <Eye />}</button>
          </div>
          <ErrorBox msg={error} />
          <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <ArrowRight /></button>
          {demos && ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) && <>
            <div className="divider">Try a demo account</div>
            <div className="demo">
              {demos.map(([name, Icon, username, pass]) =>
                <button key={name} type="button" disabled={busy}
                  onClick={() => signIn(username + '@sunrise.test', pass)}>
                  <Icon />{name}
                </button>)}
            </div>
          </>}
        </form>
      </div>
    </div>
  )
}
