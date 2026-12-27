# Submission record | V9.5
Use README.md for setup. Prior V9.4 reports are historical.

## Review of the brief
- Auth and commerce use per-account state. Retain the original six-city seed for judging. Use a new database and the three switches documented in README.md. The existing default desktop launch retains extension mode.
- backend/tool_contracts.py and backend/mcp_server.py expose validated top-level success and error shapes while preserving optional payload fields. Nested item records remain extensible.
- scripts/verify_judging.py starts an isolated loopback server. scripts/judge_check.py uses the official MCP SDK with two bearer identities. The client checked 14 tool definitions and exercised a filtered search, profile budget, isolated carts, valid checkout, invalid confirmation attempts, tracking and cancellation.
- backend/commerce.py rejects confirmations at or beyond expiry and applies the lower of the saved and requested budgets with ENFORCE_PROFILE_BUDGET=1. The ordinary demo retains its legacy profile budget behavior. render-judging.yaml sets the strict mode for the separate judging service.
- backend/genie_agent.py handles the article in "swap the paneer for something less spicy", prefers a matching lower-spice dish, and only generates an updated preview after successful replacement. Another menu item can be chosen if no milder paneer exists. Review the replacement before confirming. Comparable spice levels do not qualify.
- tests/test_submission.py exercises both the milder swap and budget guardrails. The corrected swap passed with a strictly lower spice score, a preview and no placed order.
- Original competition inputs and scoring code are unchanged. Test logs under qa/v95 distinguish the pre-correction run from targeted judging checks.

## Before submitting
Publish a new public GitHub repo created after unlock. Provide accessible HTTPS URLs for the site and /mcp. Verify the token endpoint and an external client connection. Never commit credentials, local databases or private screenshots. The isolated public evaluation route is for the contest only. No public deployment, organizer hidden tests, live Gemini or real speech validation is claimed.
