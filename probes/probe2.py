from catalog import CatalogService

svc = CatalogService()

# A. Why does nonsense match?
print("--- A. nonsense matching ---")
for q in ["zzzz", "no", "match", "zzzz-no", "xqzv"]:
    print(q, [p["id"] for p in svc.search(q)])

# B. Case sensitivity on a real word, and product-code search
print("--- B. case and product code ---")
print([p["id"] for p in svc.search("bolt")], [p["id"] for p in svc.search("BOLT")])
print([p["id"] for p in svc.search("FST-HB-M12X50")], [p["id"] for p in svc.search("fst-hb-m12x50")])

# C. Substring or whole-word matching?
print("--- C. substring vs whole-word ---")
print("bol  ->", [p["id"] for p in svc.search("bol")])    # part of "bolt"
print("bolt ->", [p["id"] for p in svc.search("bolt")])   # the full word
print("olt  ->", [p["id"] for p in svc.search("olt")])    # middle of "bolt"
print("bolts ->", [p["id"] for p in svc.search("bolts")]) # plural
print("blot ->", [p["id"] for p in svc.search("blot")])   # typo
print("hex, bolt ->", [p["id"] for p in svc.search("hex, bolt")])  # comma
print("hex/bolt  ->", [p["id"] for p in svc.search("hex/bolt")])   # slash

# C2. What does the product-code query actually return?
print("--- C2. product-code results ---")
for p in svc.search("FST-HB-M12X50"):
    print(p["id"], p["code"], p["name"])

# D. The two Electrical categories
print("--- D. Electrical vs Electricals ---")
for c in ["Electrical", "Electricals"]:
    print(c, [x["name"] for x in svc.all_products() if x["category"] == c])

# E. Does the category argument actually filter?
print("--- E. category filter ---")
for q, cat in [("cable", "Fasteners"), ("bolt", "Plumbing"), ("cable", "No Such Category")]:
    print(q, "in", cat, "->", [(p["id"], p["category"]) for p in svc.search(q, category=cat)][:5])

# F. Product-code hygiene
print("--- F. product codes ---")
import collections
P = svc.all_products()
print("codes with spaces or non-ASCII:", [(p["id"], repr(p["code"])) for p in P
      if p["code"] != p["code"].strip() or not p["code"].isascii() or " " in p["code"]])
print("codes equal ignoring case:", [c for c, n in collections.Counter(p["code"].strip().lower() for p in P).items() if n > 1])
print("duplicate names:", [n for n, k in collections.Counter(p["name"] for p in P).items() if k > 1])
print("P-0055 code/name:", repr(svc.get_product("P-0055")["code"]), "/", repr(svc.get_product("P-0055")["name"]))
print("search exact code CBL-PVC-25 ->", [p["id"] for p in svc.search("CBL-PVC-25")][:3])