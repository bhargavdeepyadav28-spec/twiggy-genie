# Hackathon compliance
V10.6 verification is recorded in reports/QA-V10.6.md. The matrix below is the inherited V10.5 assessment.
PASS means the named automated check passed offline.

## M1 Auth and profiles: PASS
- Code: security.hash_password, main.py and routes/
- Evidence and limits: test_security_v104, test_profile_preferences_saved_addresses_suggest_and_dev_endpoints
## M2 Commerce, ETA, lifecycle: PASS
- Code: commerce.search_dishes, track_order, cancel_order
- Evidence and limits: test_suite.py; ETA accuracy not separately audited
## M3 MCP over Streamable HTTP: PASS
- Code: mcp_server.py
- Evidence and limits: test_all_14_tools, test_real_mcp_streamable_http_client
## M4 Multi-turn agent, confirmation: PASS
- Code: genie_agent.run_genie_turn
- Evidence and limits: test_order_only_after_confirmation; offline only
## M5 Guardrails: PASS
- Code: commerce.py
- Evidence and limits: test_guardrails_diet_allergen_closed_budget_high_value_and_confirmation
## M6 Evaluations: PASS
- Code: evals/run_eval.py
- Evidence and limits: 40/40 offline
## G1 Streaming and tool activity: PARTIAL
- Code: genie_agent.py, assets/js/genie.js
- Evidence and limits: streaming not separately verified this session
## G2 Memory from past orders: PARTIAL
- Code: reorder.py
- Evidence and limits: test_reorder_never_places; 'my usual' not handled as a preference
## G3 Live tracking in chat: NOT TESTED
- Code: assets/js/genie.js, orders.js
- Evidence and limits: no dedicated check
## Voice: NOT TESTED
- Code: stt.py, genie.js
- Evidence and limits: no real microphone test
## Hinglish and Telugu: PARTIAL
- Code: talk.py, i18n.py
- Evidence and limits: test_telugu_correction_to_one; limited phrasing
## Group ordering: PASS
- Code: main.py and routes/, assets/js/groups.js
- Evidence and limits: test_cart_commands_and_group_permissions, browser run
## Time-aware recommendations: NOT TESTED
- Code: assets/js/home.js
- Evidence and limits: not checked

## Checked in v10.5 (tests/test_security_v104.py)
- Confirmation ownership and single order per confirmation; cart edits invalidate a preview.
- Password change ends other sessions; expired tokens rejected; login rate limited.
- /api/eval/token accepts the brief's payload; "peanuts" is filtered. It also returns user_id and profile besides token.

Not checked: budget enforcement through an eval-token session, transaction rollback, XSS, stream cleanup, endpoint behaviour outside judging mode.
