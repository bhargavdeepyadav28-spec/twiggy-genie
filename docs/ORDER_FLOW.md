# Order flow
Example: "spicy, under ₹300, within 30 minutes, vegetarian, no peanuts".

```mermaid
sequenceDiagram
  User->>Genie: request
  Genie->>Tools: search with filters
  Tools->>Database: open restaurants and dishes
  Genie-->>User: choices
  User->>Genie: add the first one, place my order
  Genie->>Tools: add_to_cart, preview_order
  Genie-->>User: total and confirmation request
  User->>Genie: yes, confirm my order
  Genie->>Tools: place_order with confirmation ID
  User->>Genie: track my order
```
Check the shown results against every constraint during a demo.
