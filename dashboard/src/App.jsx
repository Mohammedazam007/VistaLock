import { useEffect, useState } from 'react'
import { Activity, Bell, Building2, CarFront, ChartNoAxesColumn, ChevronRight, Clock3, LayoutDashboard, ListTodo, LogOut, Menu, ScanLine, Ticket, Video, X } from 'lucide-react'
import { api, hasToken, setToken } from './api.js'
import { fmtDate, fmtTime } from './format.js'
import Alerts from './components/Alerts.jsx'
import Analytics from './components/Analytics.jsx'
import Brand from './components/Brand.jsx'
import Camera, { videoJobKey } from './components/Camera.jsx'
import Decisions from './components/Decisions.jsx'
import Login from './components/Login.jsx'
import Logs from './components/Logs.jsx'
import Overview from './components/Overview.jsx'
import Passes from './components/Passes.jsx'
import Vehicles from './components/Vehicles.jsx'
import ManualRead from './components/ManualRead.jsx'

const staffTabs = [
  ['overview', 'Overview', Overview, LayoutDashboard],
  ['camera', 'Camera & video', Camera, Video],
  ['logs', 'Entry / exit log', Logs, ListTodo],
  ['decisions', 'Decisions', Decisions, Activity],
  ['alerts', 'Alerts', Alerts, Bell],
  ['passes', 'Visitor passes', Passes, Ticket],
  ['vehicles', 'Vehicles', Vehicles, CarFront],
  ['analytics', 'Analytics', Analytics, ChartNoAxesColumn],
]

function SiteClock({ tz }) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  return <span className="clock" title={tz}><Clock3 />{fmtDate(now, tz)}<b>{fmtTime(now, tz)}</b></span>
}

export default function App() {
  const [user, setUser] = useState(null)
  const [booting, setBooting] = useState(hasToken())
  const [bootError, setBootError] = useState('')
  const [tab, setTab] = useState(location.hash.slice(1))
  const [menu, setMenu] = useState(false)
  const [manual, setManual] = useState(false)
  const [revision, setRevision] = useState(0)
  const [passPlate, setPassPlate] = useState('')

  function signOut() {
    if (user) sessionStorage.removeItem(videoJobKey(user))
    setToken(null)
    setUser(null)
    setBootError('')
    setMenu(false)
    setManual(false)
    setTab('')
    setPassPlate('')
    history.replaceState(null, '', location.pathname)
  }

  useEffect(() => {
    if (hasToken()) api('/auth/me').then(setUser).catch(e => { if (hasToken()) setBootError(e.message) }).finally(() => setBooting(false))
    const changeTab = () => { setTab(location.hash.slice(1)); setMenu(false); document.documentElement.scrollTop = 0 }
    const escape = e => { if (e.key === 'Escape') setMenu(false) }
    window.addEventListener('hashchange', changeTab)
    window.addEventListener('gs-logout', signOut)
    window.addEventListener('keydown', escape)
    return () => {
      window.removeEventListener('hashchange', changeTab)
      window.removeEventListener('gs-logout', signOut)
      window.removeEventListener('keydown', escape)
    }
  }, [])

  if (booting) return <p className="empty">Loading…</p>
  if (bootError) return <div className="empty">
    <p>{bootError}</p>
    <button onClick={() => location.reload()}>Retry</button> <button onClick={signOut}>Sign out</button>
  </div>
  if (!user) return <Login onLogin={setUser} />
  const staff = user.role !== 'resident'
  const tabs = staff ? staffTabs : staffTabs.filter(([id]) => id === 'passes')
  const [current, title, Active] = tabs.find(([id]) => id === tab) || tabs[0]
  const name = user.full_name || user.email

  function go(id, plate = '') {
    setPassPlate(id === 'passes' ? plate : '')
    setMenu(false)
    location.hash = id
  }

  return (
    <div className="app">
      {menu && <div className="scrim" onClick={() => setMenu(false)} />}
      <aside className={menu ? 'sidebar open' : 'sidebar'}>
        <div className="row"><Brand /><button className="mobile icon" aria-label="Close menu" onClick={() => setMenu(false)}><X /></button></div>
        <nav aria-label="Main">
          {tabs.map(([id, label, , Icon]) => (
            <button key={id} aria-current={current === id ? 'page' : undefined}
              className={current === id ? 'tab active' : 'tab'} onClick={() => go(id)}>
              <Icon />{label}
            </button>
          ))}
        </nav>
        <div className="account">
          <span className="avatar">{name.split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase()}</span>
          <div><strong>{name}</strong><div>{user.role}{user.unit && ' · ' + user.unit}</div></div>
          <button className="icon" onClick={signOut} title="Sign out" aria-label="Sign out"><LogOut /></button>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button className="mobile icon" aria-label="Open menu" onClick={() => setMenu(true)}><Menu /></button>
          <Building2 />{user.site_name}<ChevronRight className="crumb" /><span>{title}</span>
          <SiteClock tz={user.timezone} />
          {staff && <button className="icon" aria-label="View notifications" onClick={() => go('alerts')}><Bell /></button>}
        </header>
        <main>
          <div className="row heading">
            <h1>{current === 'overview' ? 'Gate overview' : current === 'camera' ? 'Camera & video testing' : title}</h1>
            {staff && current !== 'camera' && <button className="primary" onClick={() => setManual(true)}><ScanLine />Record plate</button>}
          </div>
          {/* Keep the selected clip and its job while the operator checks a pass or log. */}
          {staff && <Camera active={current === 'camera'} user={user} go={go} onRecord={() => setRevision(v => v + 1)} />}
          {Active !== Camera && <Active user={user} go={go} revision={revision} passPlate={passPlate} />}
        </main>
      </div>
      {manual && <ManualRead user={user} onClose={() => setManual(false)} onRecord={() => setRevision(v => v + 1)} />}
    </div>
  )
}
