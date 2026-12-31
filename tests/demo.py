"""Demo catalog for an isolated local preview only. No external provider calls."""
from pathlib import Path
from urllib.parse import urlsplit, urlencode
from playwright.sync_api import sync_playwright
from mock_services import Devices

CATALOG = {
    "weather": ("天气助手", "当前天气与出行预报", {"getCurrentWeather":"杭州 · 多云 23°C","getForecast":"明天晴，18 至 26°C","airQuality":"空气质量良好"}),
    "studio": ("工具桥 · 图像创作", "模拟生图任务和进度查询，不消耗额度", {"generate_image":"已创建模拟图片任务 DEMO-01","image_status":"演示任务已完成"}),
    "maker": ("创客驿站 · 场地指南", "按城市查找创客空间与开放时段", {"find_spaces":"杭州 · 湖畔创客空间（示例）","opening_hours":"周六 10:00—18:00"}),
    "home": ("智能家居", "客厅灯光和室内环境模拟", {"get_temperature":"室内温度 24°C","switch_light":"演示灯光已切换", **{f"room_sensor_{i:03}":"模拟数据" for i in range(1,79)}}),
    "desk": ("桌面助手", "个人日程与专注计时", {"today_agenda":"下午三点，创客小组交流","start_timer":"模拟计时 25 分钟"}),
    "search": ("联网搜索", "离线搜索演示资料", {"web_search":"示例结果 · 小智接入指南"}),
    "calendar": ("黄历查询", "模拟日期与节气查询", {"calendar_lookup":"示例节气 · 立春"}),
    "lab": ("电子实验室", "常用元件参数与电阻换算", {"resistor_code":"棕黑红 · 1 kΩ","board_info":"ESP32-S3 开发板（演示）"})
}


def populate(stack,base,password,out):
    assert urlsplit(base).hostname=="127.0.0.1"
    out.mkdir(exist_ok=True,parents=True)
    devices=Devices(stack)
    devices.http.catalog=CATALOG
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge")
        def login(name):
            page=browser.new_page(locale="zh-CN",viewport={"width":1440,"height":900})
            page.goto(base+"/login")
            page.locator("#username").fill(name)
            page.locator("#password").fill(password)
            page.locator("#kc-login").click()
            page.wait_for_url(base+"/dashboard")
            return page
        manager=login("manager")
        alice=login("alice")
        def post(page,action,**fields):
            fields["__RequestVerificationToken"]=page.locator("input[name=__RequestVerificationToken]").first.input_value()
            response=page.request.post(base+"/actions/"+action,data=urlencode(fields,doseq=True),headers={"Content-Type":"application/x-www-form-urlencoded"},max_redirects=0)
            path=response.headers.get("location","")
            assert response.status==302 and path.startswith("/") and "action-error" not in path,(action,response.status,path[:24])
            return path
        ids={}
        for key,(title,info,tools) in CATALOG.items():
            owner=manager if key in ("weather","studio","lab","search") else alice
            path=post(owner,"service",name=title,description="本地模拟 · "+info,auth="none",
                      protocol="streamable-http",endpoint=devices.url+"/"+key)
            sid=ids[key]=path.split("/")[-1]
            post(owner,"sync",id=sid,back=path)
            owner.goto(base+path)
            assert owner.locator("[data-tool]").count()==len(tools),key
            if key not in ("desk","lab"):
                post(manager,"admin-public",id=sid,back="/admin/mcp-services")
        print("Seeded eight local MCP services",flush=True)
        for page,who,private in [(alice,"alice","desk"),(manager,"manager","lab")]:
            for n,title in enumerate(["小智 · 书桌音箱","小智 · 客厅助手"]):
                post(page,"connection",name=title,type="xiaozhi",address=devices.address+"/"+who+str(n),description="本地模拟设备")
                page.goto(base+"/connections?q="+title)
                cid=page.locator('a[href^="/connections/edit/"]').first.get_attribute("href").split("/")[-1]
                for key in (["weather",private] if n==0 else ["home","maker"]):
                    post(page,"binding",connection=cid,service=ids[key],tools=list(CATALOG[key][2]) if key=="home" else next(iter(CATALOG[key][2])),description=CATALOG[key][1])
                if n==0:
                    post(page,"enable",id=cid,back="/connections")
                    ws=devices.clients.get(timeout=25)
                    import json
                    def rpc(i,method,params):
                        ws.send(json.dumps(dict(jsonrpc="2.0",id=i,method=method,params=params)))
                        return json.loads(ws.recv(timeout=15))["result"]
                    rpc(1,"initialize",dict(protocolVersion="2025-03-26",capabilities={},clientInfo={"name":"preview","version":"1"}))
                    ws.send(json.dumps(dict(jsonrpc="2.0",method="notifications/initialized")))
                    assert len(rpc(2,"tools/list",{})["tools"])==2
                    assert "杭州" in str(rpc(3,"tools/call",{"name":"getCurrentWeather","arguments":{}}))
            page.goto(base+"/dashboard")
            assert page.locator(".metric").all_inner_texts()==["2","4","4","0"]
        for label,path in {"home":"/","dashboard":"/dashboard","settings":"/settings","support":"/support","services":"/mcp-services","public":"/mcp-services?tab=public","connections":"/connections","bindings":"/service-bindings","admin":"/admin/mcp-services"}.items():
            assert manager.goto(base+path).status==200
            assert manager.locator(".account nav a").evaluate_all("links=>links.map(a=>a.pathname)")==["/dashboard"],label
            if label=="home":
                manager.locator(".account summary").click()
                assert manager.locator('.account form.sign-out button').is_visible()
            if label=="public":assert manager.locator("main article").count()==6
            for width,suffix in [(1440,""),(390,"-mobile")]:
                manager.set_viewport_size({"width":width,"height":900})
                assert manager.evaluate("document.documentElement.scrollWidth<=innerWidth"),(label,width)
                if label=="bindings":
                    panel=manager.locator(".tool-dialog")
                    trigger=manager.locator(".selection summary[aria-haspopup]")
                    before=manager.locator(".directory").bounding_box()["height"]
                    trigger.click()
                    assert panel.is_visible()
                    assert manager.locator(".directory").bounding_box()["height"]==before
                    assert panel.locator("li").count()==80
                    assert panel.locator("ul").evaluate("e=>e.scrollHeight>e.clientHeight")
                    search=panel.locator("input")
                    search.fill("SENSOR_078")
                    assert panel.locator("li:visible").count()==1
                    search.fill("not_found")
                    assert panel.locator("[data-no-match]").is_visible()
                    search.fill("")
                    assert panel.locator("li:visible").count()==80
                    assert manager.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    manager.screenshot(path=out/("selected"+suffix+".jpg"),full_page=True)
                    manager.keyboard.press("Escape")
                    assert not panel.is_visible()
                    trigger.click()
                    panel.locator("button").click()
                    assert not panel.is_visible()
                manager.screenshot(path=out/(label+suffix+".jpg"),full_page=True)
            manager.set_viewport_size({"width":1440,"height":900})
        for theme,language in [("dark","en-US"),("auto","zh-CN")]:
            manager.locator(".pop summary").click()
            manager.locator(f'button[value="{theme}"]').click()
            manager.locator(f'button[value="{language}"]').click()
            for path in ["/dashboard","/connections","/mcp-services?tab=public","/service-bindings","/admin/mcp-services","/settings","/support"]:
                assert manager.goto(base+path).status==200
                assert manager.locator("html").get_attribute("data-theme")==theme
                assert manager.locator("html").get_attribute("lang").startswith(language[:2])
                for width in [360,390,768,1024,1440,1920]:
                    manager.set_viewport_size({"width":width,"height":900})
                    assert manager.evaluate("document.documentElement.scrollWidth<=innerWidth"),(theme,path,width)
                    if path=="/dashboard" and theme=="dark" and width==1440:
                        manager.screenshot(path=out/"dashboard-dark.jpg",full_page=True)
        alice.locator("header .account summary").click()
        logout_requests=[]
        def watch_logout(request):
            if urlsplit(request.url).path.endswith("/protocol/openid-connect/logout"):
                logout_requests.append((request.method,"id_token_hint" in urlsplit(request.url).query))
        alice.on("request",watch_logout)
        alice.locator(".account form.sign-out button").click()
        alice.locator("header a[href='/login']").wait_for(timeout=15000)
        assert alice.url==base+"/","Unexpected sign-out destination"
        assert alice.locator("header a[href='/login']").is_visible()
        assert logout_requests==[("POST",False)],logout_requests
        alice.goto(base+"/dashboard")
        alice.locator("#username").wait_for(timeout=10000)
        print("PASS account menu logout and protected page re-login",flush=True)
        manager.goto(base+"/settings")
        manager.locator("main .sign-out button").click()
        manager.locator("header a[href='/login']").wait_for(timeout=15000)
        assert manager.url==base+"/"
        manager.goto(base+"/dashboard")
        manager.locator("#username").wait_for(timeout=10000)
        print("PASS one-click signout from settings",flush=True)
        browser.close()
    print("Both demo accounts, local tool calls and menu screenshots passed",flush=True)
