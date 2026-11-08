# TicketDesk — the React face of the ticketing platform

One dark-theme SPA that drives the whole stack **through real HTTP calls** — the same
endpoints the Postman collection hits (`../postman/`). Nothing mocked: seat grid from
inventory, the booking saga with a live status timeline, outbox-delivered notifications,
4-service health dots, and a **⚡ flash-sale drill** that fires 15 parallel bookings so you
can WATCH the Redis rate limiter (429) and load shed (503) refuse in real time.

## Run it

```bash
# 1. backing stores
cd ticketing-platform && docker compose up -d postgres redis

# 2. services (each in its own terminal — §7: don't compose-up the services)
cd inventory-service    && ./mvnw spring-boot:run     # :8081
cd booking-service      && ./mvnw spring-boot:run     # :8082
cd payment-service      && ./mvnw spring-boot:run     # :8083
cd notification-service && ./mvnw spring-boot:run     # :8084

# 3. frontend
cd frontend && npm install && npm run dev             # http://localhost:5173
```

**No CORS config anywhere** — on purpose. The Vite dev server proxies `/api/<service>/*`
to each port (see `vite.config.js`), so the browser sees one origin. That proxy is the
local stand-in for the API gateway this platform gets in the AWS week; when the gateway
exists, the proxy table becomes its route table.

## What to try (each maps to a shipped mechanism)

| Click | What you're actually testing |
|---|---|
| Pick seats → Book | The full sync saga: hold → authorize+capture → confirm → outbox |
| Watch the timeline | `GET /bookings/{id}` polling — GETs are never shed/limited, polling is the sanctioned incident behavior |
| ⚡ Flash-sale drill | 15 parallel POSTs as one client: Redis token bucket (cap 10) → 429s with Retry-After; histogram rendered from real status codes |
| Change `X-Client-Id` and book again | Per-client isolation — the scalper's empty bucket is not yours |
| Notifications panel | The outbox poller (SKIP LOCKED claim) delivered BookingConfirmed; dedup by event_id |
| Kill a service | Its health dot goes red; refusals land in the event log with the real problem+json detail |

Node 16 on this machine → Vite 4 pinned (Vite 5 needs Node 18+).
