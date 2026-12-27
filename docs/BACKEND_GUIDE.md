# Backend guide
- `backend/main.py`: app setup, middleware, rate limits, health, MCP mount, static files.
- `backend/routes/`: HTTP endpoints. auth, addresses, catalogue, cart, orders, chat, groups, system.
- `backend/routes/deps.py`: finds the signed-in user for a request.
- `backend/commerce.py`: business rules shared by the website, Genie and MCP.
- `backend/genie_agent.py`: chat handling. `backend/mcp_server.py`: MCP tools.
- `backend/db.py`: SQLite. `backend/security.py`: password hashing and tokens.

Request path: browser → route → deps (who are you?) → commerce (is it allowed?) → SQLite.
