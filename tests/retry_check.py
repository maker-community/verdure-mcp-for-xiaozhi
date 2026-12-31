"""Exercise handshake failures against an isolated site and local WebSocket server."""
import re
import threading
import time
from collections import Counter
from contextlib import ExitStack
import httpx
from playwright.sync_api import sync_playwright
from websockets.sync.server import serve
from website import ROOT, fixture

with ExitStack() as stack:
    base, _, password, _ = fixture(stack, ROOT/"artifacts/retry-check")
    hits = Counter()
    def reject(conn, request):
        code = int(request.path[1:])
        hits[code] += 1
        return conn.respond(code, "test")
    server = serve(lambda ws: None, "127.0.0.1", 0, process_request=reject)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    pw = stack.enter_context(sync_playwright())
    browser = pw.chromium.launch(channel="msedge")
    stack.callback(browser.close)
    p = browser.new_page()
    p.goto(base+"/login")
    p.locator("#username").fill("alice")
    p.locator("#password").fill(password)
    p.locator("#kc-login").click()
    p.wait_for_url(base+"/dashboard")
    client = stack.enter_context(httpx.Client(trust_env=False, timeout=20,
        cookies={c["name"]:c["value"] for c in p.context.cookies(base) if not c["name"].startswith("KEYCLOAK")}))
    token = p.locator('input[name=__RequestVerificationToken]').first.input_value()
    def post(action, **fields):
        r = client.post(base+"/actions/"+action,data=dict(fields,__RequestVerificationToken=token))
        assert r.status_code==302 and "action-error" not in r.headers["location"], action
        return r.headers["location"]
    from mock_services import Devices
    device = Devices(stack)
    sid = post("service",name="Test",endpoint=device.url+"/mcp",protocol="streamable-http",auth="none").split("/")[-1]
    post("sync",id=sid)
    ids = {}
    for code in (401,403,503):
        name = f"test-{code}"
        post("connection",name=name,type="xiaozhi",address=f"ws://127.0.0.1:{server.socket.getsockname()[1]}/{code}")
        ids[code] = re.search(r'/connections/edit/([^"]+)',client.get(base+"/connections?q="+name).text)[1]
        post("binding",connection=ids[code],service=sid,tools="echo")
        post("enable",id=ids[code])
    time.sleep(16)
    print("automatic",hits,flush=True)
    assert hits[401]==hits[403]==1 and hits[503]>1
    post("disable",id=ids[401])
    post("enable",id=ids[401])
    time.sleep(5)
    print("manual",hits,flush=True)
    assert hits[401]==2 and hits[403]==1
