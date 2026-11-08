// Thin fetch layer. Every call goes through the Vite dev proxy
// (vite.config.js) — the browser only ever talks to :5173, so no service
// needs CORS. Errors come back as RFC-7807 problem+json from the services
// (or hand-written problem+json from the booking filters), so parse the
// body either way and surface `status` + `detail`.

async function parse(res) {
  let body = null
  try { body = await res.json() } catch { /* 204s and empty bodies */ }
  if (!res.ok) {
    const detail = body?.detail || body?.title || res.statusText
    const err = new Error(detail)
    err.status = res.status
    err.retryAfter = res.headers.get('Retry-After')
    throw err
  }
  return body
}

export const inventory = {
  availability: (showId) =>
    fetch(`/api/inventory/shows/${showId}/seats/availability`).then(parse),
  release: (showId, seatId, holderId) =>
    fetch(`/api/inventory/shows/${showId}/seats/${seatId}/release`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ holderId }),
    }).then(parse),
}

export const booking = {
  create: ({ showId, seatIds, holderId, clientId, idempotencyKey }) =>
    fetch('/api/booking/bookings', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': idempotencyKey,
        'X-Client-Id': clientId,
      },
      body: JSON.stringify({ showId, seatIds, holderId }),
    }).then(parse),
  get: (id) => fetch(`/api/booking/bookings/${id}`).then(parse),
}

export const payment = {
  get: (id) => fetch(`/api/payment/payments/${id}`).then(parse),
}

export const notification = {
  byHolder: (holderId) =>
    fetch(`/api/notification/notifications/holder/${encodeURIComponent(holderId)}`).then(parse),
}

export const health = {
  // Proxy prefix per service — all four are the same actuator shape.
  check: (service) =>
    fetch(`/api/${service}/actuator/health`)
      .then((r) => r.ok)
      .catch(() => false),
}

export function uuid() {
  // crypto.randomUUID needs a secure context; localhost qualifies, but
  // keep a fallback so a LAN-IP demo doesn't die.
  if (window.crypto?.randomUUID) return window.crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
  })
}
