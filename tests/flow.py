from pathlib import Path
import json
import time
from urllib.parse import urlsplit
from mock_services import Devices


def pages(stack,browser,page,base,issuer,password,cache,out,bearer):
    mock=Devices(stack)
    api=page.request
    page.set_default_timeout(6000)
    page.set_default_navigation_timeout(15000)
    page.on('pageerror',lambda exc:print('Browser error:',type(exc).__name__))
    visited={}
    def path():
        return urlsplit(page.url).path
    def check(label, expected, selector="main h1", go=True):
        if go:
            response=page.goto(base+expected)
            assert response.status==200,(label,response.status,path())
        assert path()==expected.split("?")[0],(label,path())
        page.locator(selector).first.wait_for()
        for width in (360,390,768,1024,1440,1920):
            page.set_viewport_size({"width":width,"height":900})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(label,width)
            if width==390:
                page.screenshot(path=str(out/(label+"-mobile.jpg")),full_page=True)
        page.set_viewport_size({"width":1440,"height":900})
        page.screenshot(path=str(out/(label+".jpg")),full_page=True)
        visited[label]=expected
        print("PASS",label,path(),flush=True)
    def field(name,value):
        page.locator(f'main [name="{name}"]').fill(value)
    def save(kind):
        page.locator(f'form[action="/actions/{kind}"] button.primary').click()
    def action(kind,confirm=False,scope="main"):
        form=page.locator(scope).locator(f'form[action="/actions/{kind}"]').first
        if confirm:
            form.locator("summary").click()
        form.locator("button").click()
    def user_login(name):
        other=browser.new_page(locale="zh-CN")
        other.goto(base+"/login")
        other.locator("#username").fill(name)
        other.locator("#password").fill(password)
        other.locator("#kc-login").click()
        assert other.url==base+"/dashboard",(name,other.url.split("?")[0])
        return other
    def formdata(who):
        return {"__RequestVerificationToken":who.locator("input[name=__RequestVerificationToken]").first.input_value()}

    def check_menu(who,role,admin=False):
        tab=browser.new_page(storage_state=who.context.storage_state())
        assert tab.goto(base+"/settings").status==200
        expected={"/","/dashboard","/connections","/mcp-services","/service-bindings",
                  "/settings","/support","https://mcp.verdure-hiro.cn/"}
        if admin:
            expected.add("/admin/mcp-services")
        for width,selector in [(1440,".sidebar"),(390,".sidebar")]:
            tab.set_viewport_size({"width":width,"height":900})
            if width==390:
                assert not tab.locator(selector).is_visible()
                tab.locator(".toggle").click()
            else:
                tab.locator(".toggle").click()
                assert not tab.locator(selector).is_visible()
                tab.locator(".toggle").click()
            hrefs=tab.locator(selector+" a:visible").evaluate_all("els=>els.map(e=>e.getAttribute('href'))")
            assert tab.locator(".sidebar small:visible").count()==3+int(admin)
            assert set(hrefs)==expected and len(hrefs)==len(expected),(role,width,hrefs)
            assert tab.locator(selector+' a[aria-current="page"]').get_attribute("href")=="/settings"
            assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if width==390:tab.screenshot(path=out/("menu-"+role+".jpg"),full_page=True)
        assert tab.locator('form[action="/actions/admin-sync-all"]').count()==int(admin)
        assert tab.request.get(base+"/admin/mcp-services",max_redirects=0).status==(200 if admin else 403)
        if not admin:
            for cmd in ("admin-sync","admin-sync-all","admin-private","admin-public"):
                r=tab.request.post(base+"/actions/"+cmd,form={**formdata(tab),"id":"fixture"},max_redirects=0)
                assert r.status==403,(role,cmd,r.status)
        tab.goto(base)
        assert not tab.locator("aside, a[href='/admin/mcp-services']").count()
        for width in (360,1024,1440):
            tab.set_viewport_size({"width":width,"height":900})
            tab.locator("header .account summary").click()
            links=tab.locator(".account nav a:visible").evaluate_all("els=>els.map(e=>e.getAttribute('href'))")
            assert links==["/dashboard"],(role,width,links)
            assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth")
            tab.keyboard.press("Escape")
            assert not tab.locator(".account nav").is_visible()
            assert tab.locator("main .hero a[href='/dashboard']").is_visible()
            tab.locator("header .account summary").click()
            tab.locator(".account nav a[href='/dashboard']").click()
            tab.wait_for_url(base+"/dashboard")
            assert tab.locator(".metric").count()==4
            if width!=1440:
                tab.goto(base)
        tab.locator("header .account summary").click()
        assert tab.locator(".account nav a,.account nav button").all_inner_texts()==["控制台","退出登录"]
        tab.keyboard.press("Escape")
        assert tab.locator(".sidebar a[href='/support']").is_visible()
        tab.locator(".sidebar a[href='/settings']").click()
        assert tab.locator("main h1").inner_text()=="个人中心"
        tab.locator("main a[href='/support']").click()
        assert tab.locator("main h1").inner_text()=="支持我的创作"
        assert tab.locator(".support-options article").count()==2
        assert tab.locator(".other-actions > :is(a,button)").count()==4
        tab.close()
        print("PASS desktop/mobile menu",role,flush=True)

    anonymous=browser.new_page()
    anonymous.goto(base)
    assert not anonymous.locator("aside, a[href='/admin/mcp-services']").count()
    assert anonymous.locator('header a[href="/login"]').count()==1
    assert anonymous.request.post(base+"/actions/admin-sync-all",max_redirects=0).status==401
    assert anonymous.locator(".account").count()==0
    assert anonymous.locator("footer a[href='/support']").count()==1
    def colors(button):
        return button.evaluate("e=>{const s=getComputedStyle(e);return [s.backgroundColor,s.color,s.borderRadius]}")
    login_button=anonymous.locator("header a[href='/login']")
    for scheme in ("light","dark"):
        anonymous.emulate_media(color_scheme=scheme)
        for width in (360,1440):
            anonymous.set_viewport_size({"width":width,"height":840})
            anonymous.mouse.move(1,1)
            assert colors(login_button)==["rgb(216, 71, 9)","rgb(255, 255, 255)","24px"]
            assert colors(anonymous.locator(".hero .primary"))==colors(login_button)
            login_button.hover()
            assert colors(login_button)[0]=="rgb(186, 56, 0)"
    print("PASS bridge login and hero button colors",flush=True)
    check_menu(page,"user")
    check("dashboard","/dashboard")
    page.set_viewport_size({"width":360,"height":844})
    drawer=page.locator("#drawer")
    drawer.focus()
    page.keyboard.press("Enter")
    assert page.locator(".sidebar").is_visible()
    page.keyboard.press("Escape")
    assert drawer.evaluate("e=>e===document.activeElement&&!e.checked")
    page.locator(".pop summary").click()
    page.locator('button[value=light]').click()
    assert page.locator("html").get_attribute("data-theme")=="light"
    check("settings","/settings")
    check("support","/support")
    assert not page.evaluate("performance.getEntriesByType('resource').some(x=>x.name.endsWith('.JPG'))")
    page.locator("#show-qr").first.click()
    for value in ("wechat.JPG","alipay.JPG"):
        page.locator(f'dialog button[data-src="{value}"]').click()
        page.wait_for_function("src => {const i=document.querySelector('dialog img');return i.src.endsWith(src)&&i.complete&&i.naturalWidth>0}",arg=value)
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.id==='show-qr'")
    check("connections","/connections")
    assert api.get(base+"/connection-status").json()=={}
    check("connection-create","/connections/create")
    field("name","Demo device")
    field("address",mock.address+"/device?token=local-test-only")
    save("connection")
    assert path()=="/connections",path()
    assert "local-test-only" not in page.content()
    edit=page.locator('a[href^="/connections/edit/"]').get_attribute("href")
    cid=edit.split("/")[-1]
    check("connections", "/connections")
    check("connection-edit",edit)
    assert "local-test-only" not in page.content()
    field("name","Demo A")
    save("connection")
    assert "Demo A" in page.locator("main").inner_text()
    page.goto(base+"/connections/create")
    page.select_option("select[name=type]","tuya")
    field("name","Tuya demo")
    field("address","https://127.0.0.1:9443")
    field("access","fixture-id")
    field("secret","tuya-fixture-only")
    save("connection")
    assert path()=="/connections"
    assert "tuya-fixture-only" not in page.content()
    page.select_option(".search select[name=sort]","name")
    page.select_option(".search select[name=order]","asc")
    page.locator(".search button").click()
    assert page.locator("main article h2").all_inner_texts()==["Demo A","Tuya demo"]
    page.locator(".search input[type=search]").fill("Tuya")
    page.locator(".search button").click()
    assert page.locator("main article h2").all_inner_texts()==["Tuya demo"]
    page.locator(".search a").click()
    assert page.locator("main article").count()==2
    action("remove-connection",True,'article:has-text("Tuya demo")')
    assert "Tuya demo" not in page.locator("main").inner_text()
    check("services","/mcp-services")
    check("service-create","/mcp-services/create")
    field("name","bad scheme")
    field("endpoint","file:///invalid")
    invalid=api.post(base+"/actions/service",form={**formdata(page),"name":"bad scheme","endpoint":"file:///invalid","auth":"none","protocol":"sse"},max_redirects=0)
    assert "action-error" in invalid.headers.get("location","")
    page.goto(base+invalid.headers["location"])
    assert page.locator('[role=alert]').is_visible()
    page.goto(base+"/mcp-services/create")
    field("name","Fixture MCP")
    field("endpoint",mock.url+"/mcp")
    page.select_option("select[name=protocol]","streamable-http")
    page.select_option("select[name=auth]","bearer")
    field("token","test-credential-not-for-display")
    save("service")
    assert path().startswith("/mcp-services/"),path()
    detail=path()
    sid=detail.split("/")[-1]
    assert "test-credential-not-for-display" not in page.content()
    action("sync")
    assert page.locator("time").first.evaluate("""t=>t.dateTime.endsWith('Z') && t.innerText===new Intl.DateTimeFormat(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'}).format(new Date(t.dateTime))""")
    check("service-detail",detail)
    page.locator("[data-tool-filter] input").fill("ECHO")
    assert page.locator("[data-tool]:visible").count()==1
    assert "echo" in page.locator("main").inner_text(),mock.http.calls
    check("services","/mcp-services")
    check("service-edit","/mcp-services/edit/"+sid)
    assert "test-credential-not-for-display" not in page.content()
    field("description","Updated")
    save("service")
    assert "Updated" in page.locator("main").inner_text()
    check("binding-create","/service-bindings/create")
    page.locator("main a.line").first.click()
    page.locator("main a.line").first.click()
    page.locator("main a.link").filter(has_text="上一步").click()
    page.locator("main a.line").first.click()
    page.reload()
    page.locator('input[value=echo]').check()
    page.locator("[data-tool-filter] input").fill("other")
    assert page.locator("[data-selected]").inner_text()=="1"
    assert not page.locator("input[value=echo]").is_visible()
    field("description","Binding A")
    save("binding")
    group="/connections/"+cid+"/service-bindings"
    assert path()==group,path()
    replay=api.post(base+"/actions/binding",form={**formdata(page),"connection":cid,"service":sid,"description":"Binding A","tools":"echo"},max_redirects=0)
    assert "action-error" in replay.headers.get("location","")
    check("connection-bindings",group)
    check("bindings","/service-bindings")
    bedit=page.locator('a[href^="/service-bindings/edit/"]').get_attribute("href")
    bid=bedit.split("/")[-1]
    check("binding-edit",bedit)
    assert page.locator('input[value=echo]').is_checked()
    tamper=api.post(base+"/actions/binding",form={**formdata(page),"id":bid,"connection":cid,"service":"wrong","tools":"echo"},max_redirects=0)
    assert tamper.status==404
    field("description","Changed A")
    save("binding")
    assert "Changed A" in page.locator("main").inner_text()
    action("deactivate")
    assert page.locator('form[action="/actions/activate"]').count()==1
    paused_url=page.url
    page.goto(base+"/dashboard")
    assert page.locator(".metric").all_inner_texts()==["1","1","0","1"]
    page.goto(paused_url)
    action("activate")
    assert page.locator('form[action="/actions/deactivate"]').count()==1
    check("dashboard","/dashboard")
    assert page.locator(".metric").all_inner_texts()==["1","1","1","0"]
    for route in ["/connections?sort=address","/connections?sort=status","/mcp-services?sort=updated",
                  "/mcp-services?tab=public&sort=name","/service-bindings?sort=name",group+"?sort=status"]:
        assert api.get(base+route).status==200,route
    for route in set(visited.values())|{"/admin/mcp-services","/connection-status","/action-error"}:
        r=anonymous.request.get(base+route,max_redirects=0)
        assert r.status==302 and r.headers["location"].startswith("/login?"),(route,r.status)
    anonymous.close()
    print("PASS anonymous routes, search, sort, reset and binding lifecycle",flush=True)
    assert api.get(base+"/admin/mcp-services").status==403
    assert api.post(base+"/actions/admin-public",form={**formdata(page),"id":sid}).status==403
    assert api.post(base+"/actions/remove-connection",form={"id":cid}).status==400
    guest=user_login("guest")
    check_menu(guest,"guest")
    assert guest.request.get(base+"/admin/mcp-services").status==403
    realm=user_login("realmmanager")
    check_menu(realm,"realm",True)
    assert realm.request.get(base+"/admin/mcp-services").ok
    repeat=user_login("alice")
    assert repeat.request.get(base+group).ok
    repeat.context.clear_cookies(name="Verdure.Hub.Session")
    repeat.goto(base+group)
    assert urlsplit(repeat.url).path==group
    print("Role checks, SSO and protected deep link passed",flush=True)
    bob=user_login("bob")
    for route in (edit,detail,bedit,group,"/mcp-services/edit/"+sid):
        assert bob.request.get(base+route).status==404,route
    assert bob.request.post(base+"/actions/remove-connection",form={**formdata(bob),"id":cid}).status==404
    assert bob.request.get(base+"/api/mcp-bindings/active",headers=bearer(bob.request,issuer,"bob",password)).json()==[]
    admin=user_login("manager")
    check_menu(admin,"admin",True)
    original=page
    page=admin
    check("admin","/admin/mcp-services")
    for cmd in ("admin-sync","admin-sync-all"):
        before=len(mock.http.calls)
        action(cmd,cmd.endswith("-all"))
        assert len(mock.http.calls)>before,cmd
    assert page.locator("[data-sync-report]").count()==1
    assert not api.get(base+"/settings?sync=latest").body().count(b"data-sync-report")
    mock.http.fail_sync=True
    try:
        action("admin-sync-all",True)
        assert page.locator("[data-sync-report] li").inner_text()=="Fixture MCP"
        assert mock.url not in page.content()
    finally:
        mock.http.fail_sync=False
    print("Expected simulated 503: failed service name and admin-only report passed", flush=True)
    page.goto(base+"/admin/mcp-services")
    action("admin-public",True)
    assert page.locator('form[action="/actions/admin-private"]').count()==1
    bob.goto(base+"/mcp-services?tab=public")
    assert "Fixture MCP" in bob.locator("main").inner_text()
    bob.goto(base+detail)
    assert "test-credential-not-for-display" not in bob.content()
    assert mock.url not in bob.content()
    assert bob.request.get(base+"/mcp-services/edit/"+sid).status==404
    page=bob
    page.goto(base+"/connections/create")
    field("name","Public test")
    field("address",mock.address+"/public")
    save("connection")
    page.goto(base+detail)
    page.locator('a[href*="publicServiceId"]').first.click()
    page.locator("main a.line").first.click()
    page.reload()
    foreign=page.locator('input[name=connection]').input_value()
    data={**formdata(page),"connection":foreign,"service":sid,"tools":"echo"}
    def submit(**updates):
        return bob.request.post(base+"/actions/binding",form={**data,**updates},max_redirects=0)
    assert submit(connection=cid).status==404
    stale=submit(tools="removed")
    assert stale.status==404 or "action-error" in stale.headers.get("location","")
    assert submit().status==302
    bob.goto(base+"/connections")
    action("enable")
    live=mock.verify()
    def live_request(i,method,params):
        live.send(json.dumps(dict(jsonrpc="2.0",id=i,method=method,params=params)))
        reply=json.loads(live.recv(timeout=15))
        assert reply.get("id")==i
        return reply
    bob_auth=bearer(bob.request,issuer,"bob",password)
    def active_bob():
        r=bob.request.get(base+"/api/mcp-bindings/active",headers=bob_auth)
        assert r.status==200
        return r.json()
    assert len(active_bob())==1
    foreign_binding=active_bob()[0]["id"]
    page=admin
    action("admin-private",True)
    before=len(mock.http.calls)
    assert live_request(5,"tools/list",{})["result"]["tools"]==[]
    assert "error" in live_request(6,"tools/call",dict(name="echo",arguments={}))
    assert len(mock.http.calls)==before
    assert active_bob()==[]
    for route in ["/api/mcp-bindings/"+foreign_binding, "/api/mcp-bindings/server/"+foreign, "/api/xiaozhi-mcp-endpoints/"+foreign]:
        response=bob.request.get(base+route,headers=bob_auth)
        assert response.status==200 and "Fixture MCP" not in response.text()
    bob.goto(base+"/service-bindings")
    assert "Fixture MCP" not in bob.locator("main").inner_text()
    print("PASS withdrawn service blocked on live socket, API and SSR",flush=True)
    assert submit().status==404
    print("Revocation and stale selections passed",flush=True)
    assert bob.request.get(base+detail).status==404
    page=bob
    page.goto(base+"/connections")
    action("disable")
    live.close()
    page.goto(base+"/service-bindings")
    action("remove-binding",True)
    page=admin
    # Revoke the synthetic manager role in this disposable local realm only.
    origin=issuer.split("/realms/")[0]
    assert origin.startswith("http://127.0.0.1:")
    token=api.post(origin+"/realms/master/protocol/openid-connect/token",form={
        "client_id":"admin-cli","grant_type":"password","username":"fixture","password":password})
    assert token.ok
    auth={"Authorization":"Bearer "+token.json()["access_token"]}
    root=origin+"/admin/realms/hubtest"
    person=api.get(root+"/users?username=manager&exact=true",headers=auth).json()[0]["id"]
    client=api.get(root+"/clients?clientId=hub",headers=auth).json()[0]["id"]
    roles=root+"/users/"+person+"/role-mappings/clients/"+client
    role=api.get(roles,headers=auth).json()
    assert [r["name"] for r in role]==["Admin"]
    assert api.delete(roles,headers=auth,data=role).ok
    check_menu(user_login("manager"),"revoked")
    print("Client role revocation on new login passed",flush=True)
    page=original
    print("Admin and tenant isolation verified",flush=True)
    page.goto(base+"/connections")
    duplicate=browser.new_page(storage_state=page.context.storage_state())
    duplicate.goto(base+"/connections")
    assert not mock.clients.qsize()
    action("enable")
    duplicate.locator('form[action="/actions/enable"] button').first.click()
    duplicate.close()
    ws=mock.verify()
    print("WebSocket ping, selected tools and HTTP call passed",flush=True)
    import subprocess as sp
    time.sleep(1)
    assert mock.clients.empty()
    for _ in range(10):
        ws.close()
        ws=mock.verify(timeout=45)
    print("Reconnect passed",flush=True)
    live=ws
    page.goto(base+"/mcp-services/edit/"+sid)
    page.select_option("select[name=auth]","bearer")
    field("token","fixture-rotated")
    save("service")
    assert "result" in live_request(7,"tools/call",dict(name="echo",arguments={}))
    assert mock.http.rotated
    print("PASS live credential rotation",flush=True)
    page.goto(base+"/connections")
    action("disable")
    time.sleep(2)
    assert not sp.check_output(["docker","exec",cache,"redis-cli","--scan","--pattern","*lock*"+cid+"*"]).strip()
    assert mock.clients.empty()
    ws.close()
    page.goto(base+"/service-bindings")
    action("remove-binding",True)
    page.goto(base+"/mcp-services")
    action("remove-service",True)
    page.goto(base+"/mcp-services/create")
    field("name","SSE fixture")
    field("endpoint",mock.url+"/sse")
    page.select_option("select[name=protocol]","sse")
    save("service")
    action("sync")
    assert "echo" in page.locator("main").inner_text(),mock.http.calls
    assert ("/messages","tools/list") in mock.http.calls
    page.locator('a[href*="serviceId="]').first.click()
    page.locator("main a.line").first.click()
    page.locator('input[value=echo]').check()
    save("binding")
    page.goto(base+"/connections")
    action("enable")
    ws=mock.verify()
    assert ("/messages","tools/call") in mock.http.calls
    print("SSE discovery and tool call passed",flush=True)
    live=ws
    page.goto(base+"/mcp-services")
    action("remove-service",True)
    assert not page.locator("main article").count()
    assert live_request(8,"tools/list",{})["result"]["tools"]==[]
    assert "error" in live_request(9,"tools/call",dict(name="echo",arguments={}))
    print("PASS live service deletion",flush=True)
    page.goto(base+"/connections")
    action("disable")
    ws.close()
    page.goto(base+"/service-bindings")
    if page.locator('form[action="/actions/remove-binding"]').count():
        action("remove-binding",True)
    page.goto(base+"/connections")
    action("remove-connection",True)
    assert not page.locator("main article").count()
    for mode, fields in [("basic",{"username":"fixture","password":"fixture-password"}),
                         ("apikey",{"key":"fixture-api-key"}),
                         ("oauth2",{"clientId":"fixture","clientSecret":"fixture-secret","tokenEndpoint":mock.url+"/token"})]:
        page.goto(base+"/mcp-services/create")
        field("name",mode)
        field("endpoint",mock.url+"/mcp")
        page.select_option("select[name=auth]",mode)
        for name,value in fields.items():field(name,value)
        save("service")
        assert path().startswith("/mcp-services/"),(mode,path())
        page.goto(base+"/mcp-services/edit/"+path().split("/")[-1])
        assert "fixture-" not in page.content()
        page.select_option("select[name=auth]","none")
        save("service")
        page.goto(base+"/mcp-services")
        action("remove-service",True)
        print("Credential forms passed",mode,flush=True)
    check("logout","/logout")
    page.locator('main form[action="/account/logout"] button').click()
    page.locator("header a[href='/login']").wait_for(timeout=15000)
    assert page.url==base+"/", "Keycloak did not return to the homepage"
    assert page.locator("header a[href='/login']").is_visible()
    assert not page.locator("header .account").count()
    page.goto(base+"/login")
    page.locator("#username").wait_for(timeout=10000)
    print("PASS Keycloak logout, anonymous homepage and fresh login prompt",flush=True)
    assert api.get(base+"/dashboard",max_redirects=0).status==302
    assert api.get(base+"/authentication/login",max_redirects=0).status==302
    assert api.get(base+"/authentication/login-failed").ok
    (out/"verified.json").write_text(json.dumps(visited,indent=2),encoding="utf8")
    print("Logout and legacy authentication routes verified",flush=True)
