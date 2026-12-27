# Twiggy Genie architecture

## Request flow

```mermaid
flowchart TD
  Web[Browser] -->|Chat| Agent[Genie agent]
  Web -->|REST| API[FastAPI routes]
  Agent -. Optional language assistance .-> Gemini[Gemini]
  Client[External MCP client] -->|Bearer token| MCP[Streamable HTTP /mcp]
  MCP --> Tools[Authenticated tools]
  Agent --> Tools
  Tools --> Commerce[Commerce rules and order simulator]
  API --> Commerce
  Commerce --> DB[(SQLite)]
  Commerce -->|Order status events| Web
```

## Data model

- Users own saved addresses, carts, orders and chat sessions. Chat messages belong to a session.
- Restaurants supply dishes. Cart items associate a dish and quantity with a cart. Order items record the purchase separately from the editable cart.
- Order confirmations bind a preview to the account and cart. A cart edit invalidates the old preview. The server checks expiry and rejects replay.
- Group orders have members and individual selections. The host imports selections into a cart before checkout.

## Trade-offs

SQLite simplifies setup and seeding. Local state can disappear after a free-host restart, so durable multi-instance deployment needs shared storage. Offline routing keeps the judging flow usable without a provider key but misses unfamiliar phrasing. Optional Gemini adds language flexibility and network latency. The commerce layer independently validates actions so a model reply cannot authorize checkout.


## Boundaries

The browser serves a single document from FastAPI. frontend/app.js manages hash routes, account state, fetch requests, stream cancellation and rendering. A tab stores its token and active chat identifier in sessionStorage. A token is still accessible to JavaScript. Session ownership is enforced by the server on history reads and new turns. Logging out revokes the presented session and clears local conversation state. Account transitions discard stale responses.

backend/main.py exposes REST, event streams and the authenticated Streamable HTTP mount. backend/mcp_server.py binds each request to the authenticated user. Browser and MCP callers share backend/commerce.py for profile, catalogue, cart, previews, order lifecycle and audit access. backend/security.py handles authentication and data checks. The Developer page contains the client-facing MCP reference.

## Conversation

backend/dialogue.py classifies requests and extracts dish, price, diet and other filters. Selection metadata associates offered dishes with a session and city. A multi-result reference needs a choice. Availability queries check open catalogue entries across configured cities with the current preferences. backend/genie_agent.py handles the session, streams tool events and responses and routes explicit mutations through the commerce tools. The optional Gemini branch is restricted to read operations. Recognized requests can be served locally even with credentials. Check provider metadata per turn.

A preview is distinct from an order. The server checks the current confirmation, account, cart, constraints and delivery information. Changes can invalidate the preview. Above the configured threshold the user must reconfirm. Only the backend computes order totals. Order progress uses a simulated clock.

## Storage and search

backend/db.py initializes SQLite, uses WAL and seeds from the immutable files under data. backend/catalogue.py supplies derived categories for unclassified rows and normalizes search terms. Category queries filter the stored taxonomy. Named food queries can use dish text. Images represent food groups, with generic artwork where a reliable photo is unavailable. The authenticated profile controls location for storefront searches. Coordinates inform distance and ETA estimates. Local city matching cannot verify doorstep delivery.

## Operations

Use a persistent SQLite volume, a stable environment secret and one server instance. Process-local throttling is intended for a demo. Production scaling needs shared rate limits and transactional persistence across replicas. Never log bearer credentials. Keep local evaluation access disabled in production and limit access to the volume and backups. Browser test databases and evaluation users are disposable. Inspect QA.md before judging readiness.

## V9.1 reorder
backend/reorder.py handles repeat-order requests before Gemini or the offline router. It only previews.

## V9.3
backend/extra.py handles spending caps, fee questions, suggestions and off-topic replies in offline mode.

## Frontend layout (v10.4)
Startup is `frontend/app.js`; feature scripts are in `frontend/assets/js/`. See `docs/FOLDER_STRUCTURE.md`.
