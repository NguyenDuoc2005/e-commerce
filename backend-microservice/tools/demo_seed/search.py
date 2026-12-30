"""One-time local demo read-model sync from canonical catalog-generated snapshots."""

import json
import time
import urllib.error
import urllib.request

from core import BACKEND
from sql import SeedError


def request(path, *, payload=None, token=None, method=None, base="http://127.0.0.1:8080"):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload).encode() if payload is not None else None
    query = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    # Eureka registration and health UP can precede the gateway's load-balancer
    # cache refresh. Retry reads only; never replay reindex or other writes here.
    retry_read = query.get_method() == "GET"
    deadline = time.monotonic() + 90
    while True:
        try:
            with urllib.request.urlopen(query, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if not retry_read or error.code not in (502, 503, 504):
                raise
            failure = "HTTP " + str(error.code)
            error.close()
        except (urllib.error.URLError, TimeoutError):
            if not retry_read:
                raise
            failure = "connection unavailable"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SeedError("Readiness timed out: GET " + path.split("?", 1)[0]
                            + " (" + failure + "). Backend health can be UP before gateway routes are ready.") from None
        time.sleep(min(2, remaining))


def sync_search(database):
    # This is the existing public demo account, not a production credential.
    deadline, token, ready = time.monotonic() + 90, None, False
    while time.monotonic() < deadline:
        try:
            token = request("/api/v1/auth/login-admin", payload={"email":"admin@ecommerce.local", "password":"Admin@123"})["data"]["accessToken"]
            request("/api/v1/admin/product-attributes/reindex", payload={}, token=token)
            ready = True
            break
        except (urllib.error.URLError, KeyError, TypeError):
            time.sleep(2)
    if not ready:
        raise SeedError("Demo admin login failed. Existing accounts are preserved; verify its password or restore only the demo account explicitly")
    expected = database.query("SELECT JSON_QUOTE(id) FROM ecommerce_catalog.product WHERE status=0;")
    if not expected:
        raise SeedError("No active products available for demo search")
    try:
        request("/products/_mapping", base="http://127.0.0.1:9200")
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise SeedError("Cannot read search mapping") from None
        mapping = json.loads((BACKEND / "search-pipeline/elasticsearch/products-v3-index-mapping.json").read_text(encoding="utf-8"))
        request("/products_v3", payload=mapping, method="PUT", base="http://127.0.0.1:9200")
        request("/_aliases", payload={"actions":[{"add":{"index":"products_v3","alias":"products","is_write_index":True}}]},
                base="http://127.0.0.1:9200")
    rows = database.query("SELECT JSON_OBJECT('id',aggregate_id,'payload',payload) FROM ecommerce_catalog.outbox "
                          "WHERE event_type='ProductUpdated' ORDER BY created_at,id;")
    latest = {row["id"]: row["payload"] for row in rows if row["id"] in expected}
    if set(latest) != set(expected):
        raise SeedError("Catalog snapshots are incomplete; refusing a partial search sync")
    # Refresh only active product IDs from the actual catalog, never from legacy
    # seed literals. Continuous CDC remains an explicit separate setup.
    body = []
    for identifier, payload in latest.items():
        if not isinstance(payload, dict) or payload.get("id") != identifier:
            raise SeedError("Invalid canonical catalog snapshot")
        body.extend((json.dumps({"index":{"_index":"products","_id":identifier}}), json.dumps(payload,ensure_ascii=False)))
    bulk = urllib.request.Request("http://127.0.0.1:9200/_bulk?refresh=wait_for",
        data=("\n".join(body)+"\n").encode(), headers={"Content-Type":"application/x-ndjson"}, method="POST")
    with urllib.request.urlopen(bulk, timeout=20) as response:
        result = json.load(response)
    if len(result.get("items",[])) != len(latest) or any(item["index"]["status"] not in (200,201) for item in result.get("items",[])):
        raise SeedError("Demo search sync failed")
    value = request("/api/v1/permitall/products/search?page=0&size=20")
    if value.get("totalElements",0) < len(expected):
        raise SeedError("Search response is missing seeded products")
    print("Verifying buyer chatbot history through gateway...")
    verify_history()
    print("Gateway verified: demo login, product search and buyer chatbot history")
    print("Search synchronized once. No CDC/global MySQL privileges were changed.")


def verify_history():
    owners = []
    for number in (1,2):
        buyer = request("/api/v1/auth/login", payload={"email":f"customer{number}@ecommerce.local","password":"Admin@123"})["data"]["accessToken"]
        history = request("/api/v1/buyer/chatbot/conversations", token=buyer)
        items = history.get("data",{}).get("items",[])
        if len(items) < 2:
            raise SeedError("Seeded chatbot history is not reachable through gateway")
        seeded = [item['id'] for item in items if item['id'].startswith('cb000000-')]
        if len(seeded) < 2:
            raise SeedError("Demo histories are expired or not visible; existing rows were preserved")
        messages = request("/api/v1/buyer/chatbot/conversations/" + seeded[0] + "/messages",token=buyer)
        if not any(item.get('text','').startswith('[Dữ liệu mẫu]') for item in messages.get('data',{}).get('items',[])):
            raise SeedError("Demo messages are not readable through gateway")
        owners.append((buyer,{item['id'] for item in items}))
    if owners[0][1] & owners[1][1]:
        raise SeedError("Chatbot history owner isolation failed")
    path = "/api/v1/buyer/chatbot/conversations/" + sorted(owners[1][1])[0] + "/messages"
    try:
        request(path,token=owners[0][0])
    except urllib.error.HTTPError as error:
        if error.code == 404:
            print("Gateway verified: two demo buyers see separate histories; cross-owner access returns 404")
            return
    raise SeedError("Chatbot cross-owner access was not rejected with 404")
