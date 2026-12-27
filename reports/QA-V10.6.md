# Twiggy Genie • V10.6 QA
## Source and scope
Rebuilt from the uploaded V10.5 archive. The other assistant's unsaved work was unavailable. V10.6 is a checkpoint. The original launch commands, MCP tool contracts and catalogue inputs remain in place.
## Verified offline
The evaluator recorded 40 of 40 intents passed, zero constraint violations, 1.25 average tool calls and 229 ms mean latency. All 40 used the local router. Model cost was USD 0. The run preceded the final date-specific reply wording change.

Ten targeted pytest checks passed for memory, time-aware meals, consent, cancellation and the existing 14-tool journey. Fifteen additional MCP dispatcher tests passed for profile diets, allergens, ETA, item prices, spice levels, sorting and empty results. These are filter cases, not fifteen complete external-client orders.

One additional TestClient test verified an unauthenticated rejection, all five simulated status stages and stream completion on reconnect. Node checks passed for duplicate subscriptions, navigation, logout, stale updates and English empty-order controls. Dependency check passed.
## Defects addressed
History used the latest order for “same as yesterday”. The date-specific request now checks Indian calendar dates. The old tracking action could target the latest order instead of the displayed one. Its cancellation button now includes the order ID. Chat previously rendered a static snapshot. Active cards now subscribe to the order stream.
## Verification limits
Automatic approval review interrupted broad regression testing because of possible Visual Studio telemetry. No complete pytest or 100-conversation result is claimed. No fresh browser screenshots, three-user group checkout, live Gemini, real speech, Windows launcher or remote MCP client verification. Historical reports and images are not current evidence.

Inspect the desktop and mobile chat after reload. Confirm only one stream per order, correct button actions and cleanup after logout. Rehearse voice and group checkout before judging. Group-specific tracking and past dinner preferences remain open. Treat the project as a simulated demo.
