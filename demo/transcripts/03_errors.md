# Errors handled gracefully: unknown product id, invalid quantity

Model: `nvidia/nemotron-3-ultra-550b-a55b:free` (via OpenRouter, temperature 0)

---

**User:** Add 3 of product P-0999 to my shortlist.

> tool call `search_products({"query": "P-0999"})`

<details><summary>tool result `search_products`</summary>

```json
{
 "status": "no_results",
 "message": "Nothing in the catalogue matches 'P-0999' closely enough.",
 "suggestion": "Try another wording, a product code, or one of these categories.",
 "valid_categories": [
  "Adhesives & Sealants",
  "Cables & Wiring",
  "Circuit Protection",
  "Electrical",
  "Fasteners",
  "Hand Tools",
  "Plumbing",
  "Power Tools",
  "Safety Equipment"
 ]
}
```
</details>

**Agent:** I couldn't find any product matching "P-0999" in the catalogue. You could try:
- A different product code or description
- Searching by product name or category (e.g., "Cables & Wiring", "Fasteners", "Power Tools", etc.)

Would you like to try another search?

---

**User:** Find TORQMAX and add 0 of it.

> tool call `search_products({"query": "TORQMAX"})`

<details><summary>tool result `search_products`</summary>

```json
{
 "status": "selected",
 "confidence": 1.76,
 "results": [
  {
   "id": "P-0043",
   "code": "TORQMAX",
   "name": "Torque Wrench 1/2 inch Drive 40-210Nm",
   "category": "Hand Tools",
   "price": "265.00 MYR per PCS",
   "stock": "40",
   "description": "Click-type torque wrench, half inch drive, 40 to 210 Nm, calibrated."
  }
 ]
}
```
</details>

**Agent:** Found: **TORQMAX** (P-0043) – Torque Wrench 1/2 inch Drive 40-210Nm, 265.00 MYR per PCS.

Adding 0 would not change the shortlist. Did you want to add a positive quantity (e.g., 1, 2, 3…)?

---

**User:** OK, add -2 then.

**Agent:** Quantities must be a positive whole number (1, 2, 3…). A negative quantity isn’t allowed.

How many of the **TORQMAX Torque Wrench (P-0043)** would you like to add?

---

**Shortlist in agent state at the end:**

- (empty)
