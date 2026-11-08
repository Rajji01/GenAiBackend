import React, { useCallback, useEffect, useRef, useState } from 'react'
import { inventory, booking, notification, health, uuid } from './api.js'

const SHOW_ID = 1
const SERVICES = ['inventory', 'booking', 'payment', 'notification']
const TERMINAL = ['CONFIRMED', 'FAILED', 'EXPIRED']

export default function App() {
  const [seats, setSeats] = useState([])
  const [selected, setSelected] = useState([])
  const [holderId, setHolderId] = useState('rajat')
  const [clientId, setClientId] = useState('web-ui')
  const [myBookings, setMyBookings] = useState([])
  const [notes, setNotes] = useState([])
  const [log, setLog] = useState([])
  const [up, setUp] = useState({})
  const [busy, setBusy] = useState(false)
  const [sale, setSale] = useState(null)
  const pollers = useRef({})

  const addLog = useCallback((kind, msg) => {
    setLog((l) => [{ t: new Date().toLocaleTimeString(), kind, msg }, ...l].slice(0, 60))
  }, [])

  const loadSeats = useCallback(() => {
    inventory.availability(SHOW_ID).then(setSeats).catch((e) => addLog('err', `seats: ${e.message}`))
  }, [addLog])

  const loadNotes = useCallback(() => {
    notification.byHolder(holderId).then(setNotes).catch(() => {})
  }, [holderId])

  const checkHealth = useCallback(() => {
    SERVICES.forEach((s) => health.check(s).then((ok) => setUp((u) => ({ ...u, [s]: ok }))))
  }, [])

  useEffect(() => {
    loadSeats(); loadNotes(); checkHealth()
    const i1 = setInterval(loadSeats, 5000)
    const i2 = setInterval(checkHealth, 7000)
    return () => { clearInterval(i1); clearInterval(i2) }
  }, [loadSeats, loadNotes, checkHealth])

  function toggleSeat(seat) {
    if (seat.status !== 'AVAILABLE') return
    setSelected((sel) =>
      sel.includes(seat.id) ? sel.filter((x) => x !== seat.id)
        : sel.length >= 6 ? sel : [...sel, seat.id])
  }

  // Poll a booking until the saga lands in a terminal state — the UI does
  // exactly what we tell users to do in an incident: poll, never re-submit.
  function trackBooking(b) {
    setMyBookings((list) => [b, ...list.filter((x) => x.bookingId !== b.bookingId)])
    if (TERMINAL.includes(b.status) || pollers.current[b.bookingId]) return
    pollers.current[b.bookingId] = setInterval(async () => {
      try {
        const fresh = await booking.get(b.bookingId)
        setMyBookings((list) => list.map((x) => (x.bookingId === fresh.bookingId ? fresh : x)))
        if (TERMINAL.includes(fresh.status)) {
          clearInterval(pollers.current[fresh.bookingId])
          delete pollers.current[fresh.bookingId]
          addLog(fresh.status === 'CONFIRMED' ? 'ok' : 'warn', `booking #${fresh.bookingId} → ${fresh.status}`)
          loadSeats(); loadNotes()
        }
      } catch { /* next tick */ }
    }, 1000)
  }

  async function book() {
    if (!selected.length || busy) return
    setBusy(true)
    const key = uuid()
    addLog('info', `POST /bookings seats=[${selected.join(',')}] key=${key.slice(0, 8)}…`)
    try {
      const b = await booking.create({ showId: SHOW_ID, seatIds: selected, holderId, clientId, idempotencyKey: key })
      addLog('ok', `booking #${b.bookingId} accepted → ${b.status}`)
      trackBooking(b)
      setSelected([])
      loadSeats()
    } catch (e) {
      const extra = e.retryAfter ? ` (Retry-After: ${e.retryAfter}s)` : ''
      addLog('err', `${e.status || ''} ${e.message}${extra}`)
    } finally {
      setBusy(false)
    }
  }

  // The guards, made visible: 15 parallel POSTs from ONE client id. The
  // Redis token bucket (capacity 10) + in-flight shed turn the burst into a
  // histogram of 201/409/429/503 — the flash-sale story in one click.
  async function flashSale() {
    setSale({ running: true, counts: {} })
    addLog('warn', 'FLASH SALE: 15 parallel POSTs as client "scalper-bot-ui"…')
    const results = await Promise.all(
      Array.from({ length: 15 }, () =>
        booking
          .create({ showId: SHOW_ID, seatIds: [9], holderId: 'scalper', clientId: 'scalper-bot-ui', idempotencyKey: uuid() })
          .then((b) => ({ code: 201, status: b.status }))
          .catch((e) => ({ code: e.status || 0 }))
      )
    )
    const counts = {}
    results.forEach((r) => { counts[r.code] = (counts[r.code] || 0) + 1 })
    setSale({ running: false, counts })
    const summary = Object.entries(counts).map(([c, n]) => `${n}× ${label(c)}`).join(' · ')
    addLog('warn', `flash sale result: ${summary}`)
    loadSeats()
  }

  const sel = new Set(selected)

  return (
    <div className="shell">
      <header>
        <div>
          <h1>Ticket<span>Desk</span></h1>
          <p className="sub">show #{SHOW_ID} · live from inventory :8081 → saga :8082 → payment :8083 → notify :8084</p>
        </div>
        <div className="health">
          {SERVICES.map((s) => (
            <span key={s} className={`dot ${up[s] === undefined ? '' : up[s] ? 'up' : 'down'}`} title={s}>
              {s}
            </span>
          ))}
        </div>
      </header>

      <main>
        <section className="card">
          <h2>Pick your seats <small>(max 6 — the real BookingRequest cap)</small></h2>
          <div className="screen">SCREEN</div>
          <div className="grid">
            {seats.map((s) => (
              <button
                key={s.id}
                className={`seat ${s.status.toLowerCase()} ${sel.has(s.id) ? 'selected' : ''}`}
                onClick={() => toggleSeat(s)}
                title={`seat ${s.seatNumber} · ${s.status} · id ${s.id}`}
              >
                {s.seatNumber}
              </button>
            ))}
            {!seats.length && <p className="muted">No seats — is inventory-service up on :8081?</p>}
          </div>
          <div className="legend">
            <i className="seat available" /> available <i className="seat selected" /> selected
            <i className="seat held" /> held <i className="seat booked" /> booked
          </div>

          <div className="bookbar">
            <label>holder <input value={holderId} onChange={(e) => setHolderId(e.target.value)} /></label>
            <label>X-Client-Id <input value={clientId} onChange={(e) => setClientId(e.target.value)} /></label>
            <button className="primary" disabled={!selected.length || busy} onClick={book}>
              {busy ? 'Booking…' : `Book ${selected.length || ''} seat${selected.length === 1 ? '' : 's'}`}
            </button>
            <button className="danger" onClick={flashSale} disabled={sale?.running}>
              {sale?.running ? 'Firing…' : '⚡ Flash-sale drill (15 parallel)'}
            </button>
          </div>
          {sale?.counts && (
            <div className="salebar">
              {Object.entries(sale.counts).map(([code, n]) => (
                <span key={code} className={`chip c${code}`}>{n}× {label(code)}</span>
              ))}
              <span className="muted">per-client Redis bucket (cap 10) + in-flight shed, live</span>
            </div>
          )}
        </section>

        <section className="card">
          <h2>My bookings <small>(polling — never re-submit)</small></h2>
          {!myBookings.length && <p className="muted">Book something — the saga status streams here.</p>}
          {myBookings.map((b) => (
            <div key={b.bookingId} className="bookingrow">
              <span className="bid">#{b.bookingId}</span>
              <span>seats [{(b.seatIds || []).join(', ')}]</span>
              <Timeline status={b.status} />
              <span className={`chip st-${b.status}`}>{b.status}</span>
            </div>
          ))}
        </section>

        <div className="cols">
          <section className="card half">
            <h2>Notifications <small>(outbox → consumer, dedup by event_id)</small></h2>
            <button className="ghost" onClick={loadNotes}>refresh</button>
            {!notes.length && <p className="muted">Confirm a booking — the outbox delivers within ~2s.</p>}
            {notes.slice(0, 6).map((n) => (
              <div key={n.id || n.eventId} className="noterow">
                <span className="chip st-CONFIRMED">{n.eventType || 'event'}</span>
                <span>booking #{n.bookingId}</span>
                <span className="muted">{n.receivedAt?.replace('T', ' ').slice(0, 19)}</span>
              </div>
            ))}
          </section>

          <section className="card half">
            <h2>Event log</h2>
            <div className="loglist">
              {log.map((l, i) => (
                <div key={i} className={`logline ${l.kind}`}>
                  <span className="muted">{l.t}</span> {l.msg}
                </div>
              ))}
              {!log.length && <p className="muted">Actions and refusals (429/503/409) land here.</p>}
            </div>
          </section>
        </div>
      </main>

      <footer className="muted">
        GETs are never shed or rate-limited — poll freely. POST /bookings sits behind
        correlation → load-shed (503) → per-client Redis token bucket (429). Postman twin:
        ticketing-platform/postman/.
      </footer>
    </div>
  )
}

function Timeline({ status }) {
  const steps = ['PENDING', 'SEATS_HELD', 'PAYMENT_INITIATED', 'CONFIRMED']
  const failed = status === 'FAILED' || status === 'EXPIRED'
  const idx = failed ? steps.length : steps.indexOf(status)
  return (
    <span className={`timeline ${failed ? 'failed' : ''}`}>
      {steps.map((s, i) => (
        <i key={s} className={i <= idx ? 'on' : ''} title={s} />
      ))}
    </span>
  )
}

function label(code) {
  const c = String(code)
  if (c === '201' || c === '200') return `${c} booked`
  if (c === '409') return '409 seat conflict'
  if (c === '429') return '429 rate-limited'
  if (c === '503') return '503 load-shed'
  if (c === '0') return 'network'
  return c
}
