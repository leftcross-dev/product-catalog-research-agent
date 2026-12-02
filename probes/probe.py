import asyncio, inspect, json
from catalog import CatalogService, ProductNotFound

svc = CatalogService()

# 1. What do the signatures actually say?
for name in ["search", "search_async", "get_product", "list_categories", "all_products"]:
    print(name, inspect.signature(getattr(svc, name)))

# 2. Look at the data
products = svc.all_products()
print(len(products), "products; first one:\n", json.dumps(products[0], indent=2, default=str))
print("categories:", svc.list_categories())

# 3. Probe search
for q in ["laptop", "LAPTOP", "", "   ", "zzzz-no-match"]:
    r = svc.search(q)
    print(repr(q), type(r), len(r), r[:1])

# 4. Probe get_product with a real id, a fake id, and a wrong type
for pid in [products[0]["id"], "does-not-exist", 123]:
    try:
        print(pid, "->", svc.get_product(pid))
    except ProductNotFound as e:
        print(pid, "raised ProductNotFound", e)

# 5. Does search_async run, return the same shape as search, and what is it?
print(asyncio.run(svc.search_async("laptop")))
print("is coroutine function:", inspect.iscoroutinefunction(svc.search_async))
print(inspect.getsource(svc.search_async))

# 6. Any descriptions over 2000 characters?
print([p["id"] for p in products if len(json.dumps(p)) > 2000])

# 7. Null price or stock, and ids that don't match the P-NNNN pattern
import re
print("null price/stock:", [p["id"] for p in products if p["price"] is None or p["stock"] is None])
print("odd ids:", [p["id"] for p in products if not re.fullmatch(r"P-\d{4}", p["id"])])

# 8. Does every row have the same fields and currency?
print("field sets:", {tuple(sorted(p)) for p in products})
print("currencies:", {p["currency"] for p in products})

# 9. The two TORQMAX rows
for pid in ["P-0042", "P-0043"]:
    print(svc.get_product(pid))