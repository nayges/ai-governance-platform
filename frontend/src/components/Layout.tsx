import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { API_KEY } from '../api'
import { useApp } from '../state'

const NAV = [
  { to: '/', label: 'Dashboard', id: 'dashboard', end: true, icon: 'M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z' },
  { to: '/systems', label: 'AI system inventory', id: 'systems', icon: 'M4 4h16v4H4V4zm0 6h16v4H4v-4zm0 6h16v4H4v-4z' },
  { to: '/reviews', label: 'Reviews & approvals', id: 'reviews', icon: 'M9 16.2l-3.5-3.5L4 14.2l5 5 11-11-1.5-1.5L9 16.2z' },
  { to: '/incidents', label: 'Incidents', id: 'incidents', icon: 'M12 2l10 18H2L12 2zm-1 7v5h2V9h-2zm0 7v2h2v-2h-2z' },
  { to: '/controls', label: 'Control catalog', id: 'controls', icon: 'M12 2l8 3v6c0 5-3.4 9.4-8 11-4.6-1.6-8-6-8-11V5l8-3z' },
  { to: '/policies', label: 'Policy templates', id: 'policies', icon: 'M6 2h9l5 5v15H6V2zm8 1.5V8h4.5L14 3.5zM8 12h8v2H8v-2zm0 4h8v2H8v-2z' },
  { to: '/audit', label: 'Audit trail', id: 'audit', icon: 'M4 4h4v4H4V4zm6 0h10v4H10V4zM4 10h4v4H4v-4zm6 0h10v4H10v-4zM4 16h4v4H4v-4zm6 0h10v4H10v-4z' },
]

export function ThemeToggle() {
  const { theme, setTheme } = useApp()
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <button type="button" data-testid="theme-toggle" aria-label={`Switch to ${next} mode`} aria-pressed={theme === 'dark'}
      onClick={() => setTheme(next)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
      {theme === 'dark' ? 'Light' : 'Dark'}
    </button>
  )
}

function PersonaSwitcher() {
  const { meta, personaId, setPersona } = useApp()
  if (meta?.mode !== 'demo') return null
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="hidden text-slate-500 sm:inline">Acting as</span>
      <select data-testid="persona" aria-label="Demo persona" className="input w-auto py-1.5" value={personaId} onChange={(e) => setPersona(e.target.value)}>
        {meta.personas.map((p) => <option key={p.id} value={p.id}>{p.name} — {p.role}</option>)}
      </select>
    </label>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { meta, me } = useApp()
  return (
    <div className="flex h-full flex-col gap-5 bg-slate-900 py-5 text-slate-200">
      <div className="flex items-center gap-2 px-5 font-semibold text-white">
        <img src="/favicon.svg" alt="" className="h-7 w-7" />
        <span className="leading-tight">AI Governance<br />Platform</span>
      </div>
      <nav aria-label="Main" className="flex flex-1 flex-col gap-0.5 px-2">
        {NAV.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} onClick={onNavigate} data-testid={`nav-${n.id}`}
            className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${isActive ? 'bg-indigo-600 font-medium text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'}`}>
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden><path d={n.icon} /></svg>{n.label}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-1 px-5 text-xs text-slate-400">
        <div>Mode: <span data-testid="mode-label" className="font-medium text-slate-200">{meta?.mode ?? '…'}</span></div>
        <div>Signed in: <span data-testid="whoami" className="font-medium text-slate-200">{me ? `${me.name} (${me.role})` : '—'}</span></div>
        <div>Notifications: in-app only</div>
        <div>Questionnaire: {meta?.questionnaire_version ?? '…'}</div>
      </div>
    </div>
  )
}

function ApiKeyBar() {
  const [key, setKey] = useState(sessionStorage.getItem(API_KEY) ?? '')
  return (
    <div className="flex flex-wrap items-center justify-center gap-2 border-b border-slate-200 bg-slate-100 px-4 py-2 text-sm">
      <label htmlFor="api-key">Personal API key (kept for this browser session only)</label>
      <input id="api-key" type="password" autoComplete="off" className="input w-64" value={key} onChange={(e) => setKey(e.target.value)} />
      <button className="btn-secondary px-3 py-1" onClick={() => { sessionStorage.setItem(API_KEY, key); window.location.reload() }}>Save</button>
    </div>
  )
}

export function Layout({ children }: { children: ReactNode }) {
  const { meta, metaError } = useApp()
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])
  return (
    <div className="flex min-h-screen text-slate-800">
      <aside className="hidden w-60 shrink-0 bg-slate-900 lg:block"><div className="sticky top-0 h-screen overflow-y-auto"><Sidebar /></div></aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button className="absolute inset-0 bg-slate-900/60" aria-label="Close menu" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 max-w-[85%] shadow-xl"><Sidebar onNavigate={() => setOpen(false)} /></div>
        </div>
      )}
      <div className="min-w-0 flex-1 overflow-x-clip">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-2.5 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-slate-700 hover:bg-slate-100 lg:hidden" aria-label="Open menu" data-testid="menu-button" onClick={() => setOpen(true)}>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor" aria-hidden><path d="M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z" /></svg>
          </button>
          <span className="truncate font-semibold text-slate-900 lg:hidden">AI Governance</span>
          <div className="ml-auto flex items-center gap-2">
            <PersonaSwitcher />
            {meta && <span className={`badge hidden sm:inline-block ${meta.mode === 'demo' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>{meta.mode === 'demo' ? 'Demo mode' : 'Production mode'}</span>}
            <ThemeToggle />
          </div>
        </header>
        {meta?.mode === 'demo' && (
          <div data-testid="demo-banner" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs text-amber-900 sm:text-sm">
            <strong>Demonstration mode</strong> — all data is <strong>synthetic</strong> (Lumen Ridge Mutual and every person are fictional).
            No login: pick a persona to see role separation. No emails or messages are sent.
          </div>
        )}
        {meta?.mode === 'production' && <ApiKeyBar />}
        {metaError && <div role="alert" className="bg-rose-50 px-4 py-2 text-center text-sm text-rose-800">API unavailable: {metaError}</div>}
        <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 sm:py-8">{children}</main>
        <footer className="border-t border-slate-200 px-4 py-6 text-center text-xs text-slate-500">
          {meta?.disclaimer ?? 'Internal governance workflow tool. Not legal advice; not a certification.'}
        </footer>
      </div>
    </div>
  )
}
