# How Genie handles a message
1. `genie_agent.run_genie_turn` splits multiple instructions (`compose.split`).
2. `talk.canonical` normalizes phrases, e.g. "cart lo add chey" to "add it to my cart".
3. `dialogue.followup` checks whether the message refers to dishes already shown.
4. `dialogue.respond` calls tools such as `search_dishes`, `add_to_cart`, `preview_order`.

`selection` is the short-term memory: `choices` (shown), `picked` (current), `pending` (quantity awaiting a choice).

**Ask or act:** one clear dish means act; several means ask. Ordering needs a preview, then your confirmation.

## A real failure and its fix
"Is it spicy?" started a new search and lost the dish. `followup` now treats it as a question about the current dish (`tests/test_followups.py`).
