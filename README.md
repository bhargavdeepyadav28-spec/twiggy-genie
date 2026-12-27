# Twiggy Genie

[Live Genie demo](https://twiggy-genie-y4og.onrender.com) · [Judging instance](https://twiggy-genie-judging.onrender.com) · [Judging health](https://twiggy-genie-judging.onrender.com/api/health)

## Test logins and feature status

For the web app, sign up with a unique test email, a new password and a fictional address in Bengaluru. Sign in with those credentials. There is no shared password. For MCP, use the fresh test token procedure below. Never reuse a personal password.

- Verified on the judging host on 27 December 2026: token issuance, discovery of 14 tools and an authenticated cart read.
- Implemented: dish search, cart edits, confirmation, simulated tracking, cancellation and group ordering. The judging chat uses offline routing. Gemini is optional on the demo. Voice input depends on browser support and permissions.
- Limits: no payments or real deliveries. Free hosting can sleep and reset local data. The full remote scenario suite was not verified.

## AI usage log

- Development: Claude assisted with code generation, Genie follow-ups, voice controls, refactoring, tests and documentation.
- Debugging and release: ChatGPT and Codex assisted with catalogue corrections, deployment, MCP checks and submission documentation.
- Runtime: Gemini can interpret conversational requests when configured. Backend code owns cart changes, validates constraints and checks confirmation before placement.

For local configuration, copy [.env.example](.env.example) to an untracked .env file, generate a unique signing secret and keep optional provider keys private. See [architecture](ARCHITECTURE.md) for the data flow and trade-offs.

## Hackathon judging

Use the judging host for both token creation and MCP. The demo has a separate database and an expanded catalogue. All orders are simulated.

- Streamable HTTP endpoint — `https://twiggy-genie-judging.onrender.com/mcp`
- Core catalogue — 120 restaurants and 3,000 dishes. The health response also counts supported locations outside the seeded catalogue.
- The free service can take a minute to wake up. Test accounts and carts are temporary. Use fictional profiles only.

Run this in PowerShell to get a fresh test token without printing it.

```powershell
$base = 'https://twiggy-genie-judging.onrender.com'
$profile = '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $profile).token
```

Set the MCP client's Authorization header to `Bearer <token>` using the returned token. Start with `view_cart`. Call `preview_order` and show the user the total before requesting confirmation. Only then pass the current confirmation ID to `place_order`. Preview again after any cart change.

## Local setup

Extract the project and open `Start Twiggy Genie.bat` on Windows. Use the URL printed by the launcher. For manual startup from this directory run `python -m pip install -r requirements.txt` then `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8010`.

Start with [the V10.6 walkthrough](docs/V106.md) and [current verification](reports/QA-V10.6.md). Older version numbers, scores and screenshots below and under qa are historical.

Simulated food ordering with a FastAPI commerce API, SQLite, official Python MCP SDK and a streaming web chat. No payments or deliveries. The competition configuration uses six cities, 120 restaurants and 3,000 dishes on a fresh database. The optional extension is separate.

## Start a judging instance on Windows

From the extracted twiggy-genie directory in PowerShell, use Python 3.14. The isolated judging database must never point at your personal database.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
$env:ENABLE_EVAL_TOKEN="1"
$env:ENABLE_EXTENSION_DATASET="0"
$env:ENFORCE_PROFILE_BUDGET="1"
$env:DB_PATH="$PWD\judging.db"
$env:SECRET_KEY = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Regenerating the local secret invalidates old sessions. The normal double-click launcher uses the extended catalogue and legacy budget defaults. Use the judging configuration above for the scored demo. Start from a new DB path when switching datasets.

## Connect an MCP client

In a second PowerShell terminal, change the base to your deployed HTTPS origin for remote testing.

```powershell
$base="http://127.0.0.1:8000"
$profile=@{diet="veg";allergens=@("peanut");city="Bengaluru";budget=300} | ConvertTo-Json
$token=(Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType "application/json" -Body $profile).token
```

In MCP Inspector use Streamable HTTP, URL `$base/mcp` with the actual base substituted, and Authorization header `Bearer <token>`. Use the value of $token locally. Do not commit or share it. Every POST creates a new isolated user. Use the same token for every step in one journey. Diet values are veg, jain, eggetarian and nonveg.

Start with get_my_profile. Use search_restaurants and get_menu, or search_dishes with min_spice, max_eta, max_price and exclude_allergens. The item price excludes fees. Check view_cart and preview_order with max_budget before asking for approval. Pass the latest confirmation_id to place_order only after the user says yes. Above INR 2,000 ask again before passing confirm_high_value=true. Use track_order and cancel_order while cancellation is permitted. Additional tools are update_cart_item, remove_from_cart, replace_cart_item and clear_cart. All fourteen tools use the bearer identity.

## Reproduce results

Use the virtual environment Python. Keep GEMINI_API_KEY absent from the environment and .env. Exclude localhost and 127.0.0.1 from proxies. Run the default regression suite in a separate terminal without the three judging overrides. The legacy high-value fixture assumes a soft profile budget. Strict mode has its own budget checks.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.verify_judging
$env:ENFORCE_PROFILE_BUDGET="1"
.\.venv\Scripts\python.exe -m evals.run_eval
```

The local official SDK client uses port 18672, a disposable database and production settings. For a public endpoint, repeat manually with Inspector. Run the separate browser flows per QA_V94.md. The original evaluator uses a temporary core-only seed.

### M6 results

Windows offline run on the core data before the paneer correction — 40/40 intents passed, zero constraint violations, 1.25 mean MCP tool calls per intent, 280.6 ms mean latency and USD 0.00 model cost. The new paneer and strict-budget regression checks subsequently passed in the judging configuration.

These are offline simulator checks, not live Gemini results or the organizer's hidden tests. The evaluator runs the agent in process. The separate SDK check exercises the HTTP transport.

## Public submission

Create a new public GitHub repository after the brief unlock. Inspect staged files for credentials, databases and private data. Publish only the contents of twiggy-genie. On Render use render-judging.yaml for a dedicated temporary judging service with its own empty persistent disk and random secret. The blueprint specifies paid infrastructure. Review charges before deploying. The default render.yaml intentionally disables public token minting. Keep a single process, test /api/health and the exact /mcp route over HTTPS, and verify token minting externally before submission. Disable evaluation access and retire the isolated instance after judging. Do not enable that route on a real customer service.

## Walkthrough

- **Why confirmation lives in code.** A model can misunderstand consent. SQLite stores the owner, snapshot, cart version, expiry and consumed state. Placement rechecks these in a write transaction. A changed cart needs another preview. The external client is responsible for obtaining actual human consent.
- **Ask versus act.** A vague request such as "something nice" needs clarification. An explicit cart edit uses authenticated tools. A specific order request produces a review step. The cart preview includes fees. The stricter of the profile and requested budget applies at checkout in judging mode.
- **A real regression.** "Swap the paneer for something less spicy" searched for the literal phrase "the paneer" and unnecessarily asked for both names. The router now strips the leading article, requires a unique source and filters for strictly lower spice. See tests/test_submission.py. The original 40 samples are separate from this added test.
- **Trust boundary.** Restaurant descriptions are untrusted. The backend checks the actual dish, restaurant, account and cart. Show the two-account SDK test, a budget rejection and a stale confirmation rejection during the demo.
- **Limitations.** Offline routing is pattern-based. Verify real speech and live Gemini separately. Real deployments and the organizer's hidden tasks were not tested here.

See ARCHITECTURE.md for component details and SUBMISSION.md for the current verification record. Older documents describe earlier iterations.


## Frontend layout (v10.4)
Startup is `frontend/app.js`; feature scripts are in `frontend/assets/js/`. See `docs/FOLDER_STRUCTURE.md`.
