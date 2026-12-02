# Ambiguous search, clarification, user picks, product details

Model: `nvidia/nemotron-3-ultra-550b-a55b:free` (via OpenRouter, temperature 0)

---

**User:** I need a hex bolt

> tool call `search_products({"query": "hex bolt"})`

<details><summary>tool result `search_products`</summary>

```json
{
 "status": "needs_clarification",
 "message": "Several products match. Show these options to the user and ask which one they mean.",
 "results": [
  {
   "id": "P-0001",
   "code": "FST-HB-M12X50",
   "name": "Hex Bolt M12 x 50mm",
   "category": "Fasteners",
   "price": "1.85 MYR per PCS",
   "stock": "420",
   "description": "Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank.",
   "score": 0.76
  },
  {
   "id": "P-0003",
   "code": "FST-HB-M10X40",
   "name": "Hex Bolt M10 x 40mm",
   "category": "Fasteners",
   "price": "1.40 MYR per PCS",
   "stock": "610",
   "descript
…
```
</details>

**Agent:** I found several hex bolts. Which one do you need?

1. **Hex Bolt M12 x 50mm** (FST-HB-M12X50) – 1.85 MYR/PCS  
2. **Hex Bolt M10 x 40mm** (FST-HB-M10X40) – 1.40 MYR/PCS  
3. **Hex Bolt M16 x 80mm** (FST-HB-M16X80) – 4.10 MYR/PCS  
4. **Hex Bolt M12 x 50mm HD** (hot-dip galvanised) (FST-HB-M12X50-HD) – 2.65 MYR/PCS  
5. **Hex Nut M12** (FST-HN-M12) – 0.35 MYR/PCS (not a bolt)

Reply with the number or the product code you want.

---

**User:** The heavy duty galvanised one, please.

> tool call `get_product_details({"product_id": "P-0002"})`

<details><summary>tool result `get_product_details`</summary>

```json
{
 "status": "ok",
 "product": {
  "id": "P-0002",
  "code": "FST-HB-M12X50-HD",
  "name": "Hex Bolt M12 x 50mm HD",
  "category": "Fasteners",
  "price": "2.65 MYR per PCS",
  "stock": "180",
  "description": "Hot-dip galvanised heavy-duty hexagon head bolt for outdoor structural use.",
  "unit": "PCS"
 }
}
```
</details>

**Agent:** That’s the **Hex Bolt M12 x 50mm HD** (FST-HB-M12X50-HD) – 2.65 MYR per PCS, 180 in stock.

How many would you like to add to your shortlist?

---

**Shortlist in agent state at the end:**

- (empty)
