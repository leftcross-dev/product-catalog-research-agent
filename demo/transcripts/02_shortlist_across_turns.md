# State across turns: quantities merge on the shortlist

Model: `nvidia/nemotron-3-ultra-550b-a55b:free` (via OpenRouter, temperature 0)

---

**User:** Find FST-HB-M12X50 and add 10 to my shortlist.

> tool call `search_products({"query": "FST-HB-M12X50"})`

<details><summary>tool result `search_products`</summary>

```json
{
 "status": "selected",
 "confidence": 1.81,
 "results": [
  {
   "id": "P-0001",
   "code": "FST-HB-M12X50",
   "name": "Hex Bolt M12 x 50mm",
   "category": "Fasteners",
   "price": "1.85 MYR per PCS",
   "stock": "420",
   "description": "Grade 8.8 zinc-plated hexagon head bolt, coarse thread, 50mm shank."
  }
 ]
}
```
</details>

> tool call `add_to_shortlist({"product_id": "P-0001", "quantity": 10})`

<details><summary>tool result `add_to_shortlist`</summary>

```json
{
 "status": "ok",
 "added": {
  "id": "P-0001",
  "name": "Hex Bolt M12 x 50mm",
  "quantity": 10
 },
 "quantity_now_on_shortlist": 10
}
```
</details>

**Agent:** Added 10 × **Hex Bolt M12 x 50mm** (FST-HB-M12X50, P-0001) to your shortlist. Your shortlist now has 10 of this item.

---

**User:** Also add 2 of CBL-PVC-25.

> tool call `search_products({"query": "CBL-PVC-25"})`

<details><summary>tool result `search_products`</summary>

```json
{
 "status": "selected",
 "confidence": 1.79,
 "results": [
  {
   "id": "P-0011",
   "code": "CBL-PVC-25",
   "name": "PVC Cable 2.5mm",
   "category": "Cables & Wiring",
   "price": "1.75 MYR per MTR",
   "stock": "2600",
   "description": "Single core PVC insulated copper cable, 2.5 sq mm, 450/750V."
  }
 ]
}
```
</details>

> tool call `add_to_shortlist({"product_id": "P-0011", "quantity": 2})`

<details><summary>tool result `add_to_shortlist`</summary>

```json
{
 "status": "ok",
 "added": {
  "id": "P-0011",
  "name": "PVC Cable 2.5mm",
  "quantity": 2
 },
 "quantity_now_on_shortlist": 2
}
```
</details>

**Agent:** Added 2 × **PVC Cable 2.5mm** (CBL-PVC-25, P-0011) to your shortlist. Your shortlist now has:
- 10 × Hex Bolt M12 x 50mm (FST-HB-M12X50)
- 2 × PVC Cable 2.5mm (CBL-PVC-25)

---

**User:** Add 5 more of those hex bolts.

> tool call `add_to_shortlist({"product_id": "P-0001", "quantity": 5})`

<details><summary>tool result `add_to_shortlist`</summary>

```json
{
 "status": "ok",
 "added": {
  "id": "P-0001",
  "name": "Hex Bolt M12 x 50mm",
  "quantity": 5
 },
 "quantity_now_on_shortlist": 15
}
```
</details>

**Agent:** Added 5 more × **Hex Bolt M12 x 50mm** (FST-HB-M12X50, P-0001). Your shortlist now has 15 of this item.

---

**User:** What's on my shortlist now?

> tool call `get_shortlist({})`

<details><summary>tool result `get_shortlist`</summary>

```json
{
 "status": "ok",
 "items": [
  {
   "id": "P-0001",
   "name": "Hex Bolt M12 x 50mm",
   "quantity": 15,
   "unit": "PCS",
   "subtotal": "27.75 MYR"
  },
  {
   "id": "P-0011",
   "name": "PVC Cable 2.5mm",
   "quantity": 2,
   "unit": "MTR",
   "subtotal": "3.50 MYR"
  }
 ],
 "total": "31.25 MYR"
}
```
</details>

**Agent:** Your shortlist:

1. **Hex Bolt M12 x 50mm** (FST-HB-M12X50, P-0001) – 15 PCS @ 1.85 MYR = **27.75 MYR**
2. **PVC Cable 2.5mm** (CBL-PVC-25, P-0011) – 2 MTR @ 1.75 MYR = **3.50 MYR**

**Total: 31.25 MYR**

---

**Shortlist in agent state at the end:**

- 15 x Hex Bolt M12 x 50mm (P-0001)
- 2 x PVC Cable 2.5mm (P-0011)
