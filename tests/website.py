"""Isolated smoke tests for both the frozen WASM publish and the SSR publish."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import time
import urllib.request
from contextlib import ExitStack, contextmanager
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait(url, process=None):
    for _ in range(150):
        if process and process.poll() is not None:
            break
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(1)
    raise RuntimeError(f"Startup failed for {url}")


def container(stack, *args):
    cid = sp.check_output(["docker", "run", "--rm", "-d", *args], text=True).strip()
    stack.callback(sp.run, ["docker", "stop", "-t", "1", cid], stdout=sp.DEVNULL)
    return cid


def fixture(stack, publish, preview_port=None, cluster=None):
    temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    password = secrets.token_hex(18)
    account_password = secrets.token_urlsafe(10) if preview_port else password
    web, kc, sql, redis = port(), port(), port(), port()
    web = preview_port or web
    base = f"http://127.0.0.1:{web}"
    auth = f"http://127.0.0.1:{kc}"
    issuer = auth + "/realms/hubtest"
    pg = container(stack, "-p", f"127.0.0.1:{sql}:5432", "-e", "POSTGRES_PASSWORD="+password, "postgres:16-alpine")
    cache=container(stack, "-p", f"127.0.0.1:{redis}:6379", "redis:7.4-alpine3.21")
    client = dict(clientId="hub", publicClient=True, standardFlowEnabled=True, directAccessGrantsEnabled=True,
                  redirectUris=[base, base + "/authentication/*", base+"/signin-oidc",base.replace("http:","https:")+"/signin-oidc", base+"/signout-callback-oidc"],
                  webOrigins=[base], attributes={"post.logout.redirect.uris":"+"},
                  protocolMappers=[dict(name="aud", protocol="openid-connect", protocolMapper="oidc-audience-mapper",
                    config={"included.client.audience":"hub","access.token.claim":"true"})])
    realm = dict(realm="hubtest", enabled=True, sslRequired="none", clients=[client],
                 roles={"realm":[dict(name=r) for r in ("User","Admin")],
                        "client":{"hub":[dict(name=r) for r in ("User","Admin")]}},
                 users=[dict(username=u, enabled=True, emailVerified=True, email=u+"@example.org",
                             firstName=u, lastName="Example", realmRoles=["offline_access"]+(["Admin"] if u=="realmmanager" else []),clientRoles={"hub":roles},
                             credentials=[dict(type="password",value=account_password,temporary=False)])
                        for u,roles in [("alice",["User"]),("bob",["User"]),("manager",["Admin"]),("guest",[]),("realmmanager",["User"])]])
    config = temp/"realm.json"
    config.write_text(json.dumps(realm), encoding="utf8")
    container(stack, "-e","KC_BOOTSTRAP_ADMIN_USERNAME=fixture","-e","KC_BOOTSTRAP_ADMIN_PASSWORD="+password,
              "-p", f"127.0.0.1:{kc}:8080", "-v", f"{config}:/opt/keycloak/data/import/realm.json:ro",
              "quay.io/keycloak/keycloak:26.7.0", "start-dev", "--import-realm")
    wait(issuer+"/.well-known/openid-configuration")
    for db in ["mcpdb","identitydb"]:
        sp.run(["docker","exec",pg,"createdb","-U","postgres",db],check=True)
    print("Isolated identity, PostgreSQL and Redis ready",flush=True)
    path = temp/"publish"
    shutil.copytree(publish, path)
    runtime = dict(Database=dict(Provider="PostgreSQL"),
                   ConnectionStrings={db:f"Host=127.0.0.1;Port={sql};Database={db};Username=postgres;Password={password}"
                                      for db in ("mcpdb","identitydb")},
                   Oidc=dict(Authority=auth,Realm="hubtest",ClientId="hub",Audience="hub",RequireHttpsMetadata=False),
                   Logging=dict(LogLevel=dict(Default="Warning")),KeysDirectory=str(temp/"keys"))
    if os.getenv("HUB_TEST_LEGACY") == "1":
        runtime["Oidc"]["LegacyCallbacks"] = True
    runtime.update(TrustedProxy="127.0.0.1",ConnectionMonitor=dict(CheckIntervalSeconds=3,ReconnectCooldownSeconds=2))
    runtime["ConnectionStrings"]["Redis"]=f"127.0.0.1:{redis}"
    if cluster is not None:
        assert preview_port is None
        if cluster.get("defaults"):
            runtime["ConnectionMonitor"]=dict(CheckIntervalSeconds=30,HeartbeatTimeoutSeconds=90,ReconnectCooldownSeconds=60)
        for key in ("mcpdb","identitydb"):
            runtime["ConnectionStrings"][key]+=f";Maximum Pool Size={cluster['pool']};Application Name=hubload1"
    for p in path.glob("appsettings*.json"):
        p.unlink()
    (path/"appsettings.json").write_text(json.dumps(runtime),encoding="utf8")
    public = path/"wwwroot/appsettings.json"
    if public.exists():
        for suffix in [".br",".gz"]:
            Path(str(public)+suffix).unlink(missing_ok=True)
        public.write_text(json.dumps(dict(ApiBaseAddress=base,Oidc=dict(Authority=issuer,ClientId="hub",
            ResponseType="code",PostLogoutRedirectUri=base+"/"))),encoding="utf8")
    log = stack.enter_context((temp/"log").open("w+",encoding="utf8",errors="replace"))
    env = {k:v for k,v in os.environ.items() if "__" not in k and not k.upper().startswith(("ASPNETCORE_","DOTNET_","OTEL_"))}
    env["NO_PROXY"]="localhost,127.0.0.1"
    proc = sp.Popen(["dotnet","Verdure.McpPlatform.Api.dll","--urls",base],cwd=path,env=env,stdout=log,stderr=sp.STDOUT)

    def stop():
        proc.terminate()
        proc.wait(timeout=15)
        log.seek(0)
        reason=False
        for line in log:
            if reason:
                import re
                print("Category:", " ".join(re.findall(r"\b[A-Za-z]+\b",line)[:17]))
            reason="fail:" in line
            if "Exception:" in line or "fail:" in line:
                print(line.strip()[:100] if "fail:" in line else line.split(":")[0].strip()[:90])
    stack.callback(stop)
    wait(base+"/api/health",proc)
    if cluster is not None:
        other=f"http://127.0.0.1:{port()}"
        second_env=env.copy()
        for key in ("mcpdb","identitydb"):
            second_env["ConnectionStrings__"+key]=runtime["ConnectionStrings"][key].replace("hubload1","hubload2")
        second=sp.Popen(["dotnet","Verdure.McpPlatform.Api.dll","--urls",other],cwd=path,env=second_env,
                        stdout=sp.DEVNULL,stderr=sp.STDOUT)
        stack.callback(second.wait,15)
        stack.callback(second.terminate)
        wait(other+"/api/health",second)
        cluster.update(nodes=[base,other],port=sql,second=second)
    return base,issuer,account_password,cache


def bearer(api, issuer, user, password):
    r=api.post(issuer+"/protocol/openid-connect/token",form=dict(
        client_id="hub",username=user,password=password,grant_type="password"))
    assert r.ok, r.status
    return {"Authorization":"Bearer "+r.json()["access_token"]}


def contracts(api,base,issuer,password):
    assert api.get(base+"/api/version").ok
    for route in ("/users/me","/xiaozhi-mcp-endpoints","/mcp-services","/mcp-bindings/active"):
        r=api.get(base+"/api"+route,max_redirects=0)
        assert r.status == 401,(route,r.status)
    user=bearer(api,issuer,"alice",password)
    assert api.post(base+"/api/users/sync",headers=user).ok
    for route in ("/users/me","/xiaozhi-mcp-endpoints","/mcp-services","/mcp-bindings/active"):
        r=api.get(base+"/api"+route,headers=user)
        assert r.ok,(route,r.status)
    admin=base+"/api/mcp-services/admin/all/paged?Page=1&PageSize=10&SortBy=CreatedAt&SortOrder=desc"
    assert api.get(admin,headers=user).status == 403
    r=api.get(admin,headers=bearer(api,issuer,"manager",password))
    assert r.ok,r.status
    print("API contracts 200/401/403 passed",flush=True)


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",action="store_true")
    parser.add_argument("--preview",action="store_true",help="Serve the isolated site for two hours or until a stop file appears")
    parser.add_argument("--demo",action="store_true",help="Populate an isolated preview with simulated services")
    parser.add_argument("--preview-port",type=int)
    args=parser.parse_args()
    if args.demo and (not args.preview or not args.preview_port or args.baseline):
        parser.error("--demo requires --preview --preview-port and the SSR build")
    mode="baseline" if args.baseline else "ssr"
    out=ROOT/"artifacts"/"checks"/mode
    out.mkdir(parents=True,exist_ok=True)
    with ExitStack() as stack:
        base,issuer,password,cache=fixture(stack,ROOT/"artifacts"/("baseline" if args.baseline else "release"),args.preview_port if args.preview else None)
        if args.preview:
            if args.demo:
                from demo import populate
                populate(stack,base,password,out/"demo")
            stop=out/("stop-"+base.rsplit(":",1)[1])
            stop.unlink(missing_ok=True)
            print("Preview",base,"Stop by creating",stop,flush=True)
            deadline=time.monotonic()+7200
            while not stop.exists() and time.monotonic()<deadline:
                time.sleep(2)
            return
        pw=stack.enter_context(sync_playwright())
        browser=pw.chromium.launch(channel="msedge")
        stack.callback(browser.close)
        page=browser.new_page(locale="zh-CN", timezone_id="Asia/Shanghai",viewport={"width":1440,"height":900})
        page.goto(base)
        page.locator("#features").wait_for(timeout=60000)
        page.screenshot(path=str(out/"home.jpg"),full_page=True)
        print("Home content visible",flush=True)
        contracts(page.request,base,issuer,password)
        for name, flags in [] if os.getenv("HUB_SKIP_BENCH") else [("desktop",[]),("mobile",["--mobile","--slow"])]:
            bench=sp.check_output([sys.executable,"scripts/measure_home.py",base+"/","--runs","5",*flags],text=True)
            (out/(name+".txt")).write_text(bench,encoding="utf8")
            print(name,bench.splitlines()[-1],flush=True)
            if not args.baseline:
                metrics=json.loads(bench.splitlines()[-1][7:])
                assert metrics["framework_requests"]==0 and metrics["transfer_bytes"]<=200000 and metrics["requests"]<=12
                assert metrics["content_ms"]<=(3500 if flags else 2500)
        if args.baseline:
            from urllib.parse import urlsplit,parse_qs
            def trace(resp):
                parts=urlsplit(resp.url)
                error=parse_qs(parts.query).get("error",[""])[0]
                print("Legacy",resp.status,parts.path[:80],error[:30],flush=True)
            page.on("response", lambda r: trace(r) if r.request.resource_type in ("document","fetch","xhr") and "/_framework" not in r.url else None)
            page.goto(base+"/login")
            page.locator("#username").fill("alice",timeout=20000)
            page.locator("#password").fill(password)
            page.locator("#kc-login").click()
            page.wait_for_url(lambda url: urlsplit(url).path in ("/","/dashboard") and url.startswith(base),timeout=35000)
            page.locator('a[href="/dashboard"]:visible').first.wait_for(timeout=20000)
            page.goto(base+"/dashboard")
            page.get_by_text("MCP 平台统计信息和最近活动概览",exact=True).wait_for(timeout=25000)
            page.wait_for_load_state("networkidle")
            assert page.url == base+"/dashboard"
            page.screenshot(path=str(out/"dashboard.jpg"),full_page=True)
            print("Legacy dashboard reached",flush=True)
        else:
            static=browser.new_page(java_script_enabled=False)
            static.goto(base)
            for width in (360,390,768,1024,1440,1920):
                static.set_viewport_size({"width":width,"height":844})
                assert static.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
                assert static.locator("#features").is_visible()
                if width==390:
                    static.screenshot(path=out/"home-mobile.jpg",full_page=True)
                    static.screenshot(path=out/"hero-mobile.png")
            static.close()
            for missing in ("/not-a-route","/appsettings.json","/_framework/blazor.webassembly.js"):
                assert page.request.get(base+missing).status==404,missing
            css=page.locator('link[rel=stylesheet]').first.get_attribute("href")
            assert css!="hub.css" and "hub." in css
            import urllib.parse
            asset=page.request.get(urllib.parse.urljoin(base,css),headers={"Accept-Encoding":"br,gzip"})
            assert asset.headers.get("content-encoding") in ("br","gzip")
            assert "max-age" in asset.headers["cache-control"]
            assert page.locator("#community a[href='https://station.verdure-hiro.cn/']").is_visible()
            assert page.locator(".hub-art").evaluate("i=>i.complete && i.naturalWidth>0")
            page.screenshot(path=out/"hero.png",clip={"x":0,"y":0,"width":1440,"height":710})
            page.locator("#community").screenshot(path=out/"station.png")
            assert page.title().startswith("绿荫枢纽")
            assert page.locator("header .brand").inner_text()=="绿荫枢纽"
            assert b"blazor.webassembly" not in page.request.get(base).body()
            assert page.request.post(base+"/preferences",form={"theme":"dark"}).status==400
            assert page.request.get(base+"/dashboard",max_redirects=0).status==302
            page.locator('button[name=language]').click()
            assert page.locator("html").get_attribute("lang")=="en-US"
            page.locator(".pop summary").click()
            page.locator('button[value=dark]').click()
            assert page.locator("html").get_attribute("data-theme")=="dark"
            page.evaluate("scrollTo(0,0)")
            page.screenshot(path=str(out/"home-en-dark.jpg"),full_page=True)
            page.screenshot(path=out/"hero-dark.png",clip={"x":0,"y":0,"width":1440,"height":710})
            page.locator("button[name=language]").click()
            # Check the trusted proxy scheme independently of the loopback HTTP issuer.
            proxied=browser.new_context(extra_http_headers={"X-Forwarded-Proto":"https"})
            check=proxied.new_page()
            check.goto(base)
            token=check.locator('input[name=__RequestVerificationToken]').first.input_value()
            response=proxied.request.post(base+"/preferences",form={"theme":"light","__RequestVerificationToken":token},max_redirects=0)
            assert "secure" in response.headers.get("set-cookie","").lower(),response.status
            proxied.close()
            page.goto(base+"/login")
            page.locator("#username").fill("alice",timeout=15000)
            page.locator("#password").fill(password)
            page.locator("#kc-login").click()
            print("After login",page.url.split("?")[0],flush=True)
            assert page.url==base+"/dashboard"
            assert page.locator(".metric").count()==4
            assert page.request.get(base+"/api/users/me",max_redirects=0).status==401
            page.screenshot(path=str(out/"dashboard.jpg"),full_page=True)
            print("SSR auth and dashboard verified",flush=True)
            from flow import pages
            pages(stack,browser,page,base,issuer,password,cache,out,bearer)
            from gallery import gallery
            gallery(out)


if __name__=="__main__":
    run()
