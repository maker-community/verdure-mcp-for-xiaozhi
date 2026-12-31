"""Build an offline contact sheet using only the current synthetic test run."""
from pathlib import Path

def gallery(out):
    pages={"home":"首页","dashboard":"概览","connections":"连接列表","connection-create":"添加连接",
           "connection-edit":"编辑连接","services":"服务列表","service-create":"添加服务",
           "service-detail":"服务详情","service-edit":"编辑服务","bindings":"所有绑定",
           "connection-bindings":"设备绑定","binding-create":"创建绑定","binding-edit":"编辑绑定",
           "admin":"服务管理","settings":"个人中心","support":"支持我","logout":"退出确认"}
    links=[]
    sections=[]
    for name, title in pages.items():
        links.append(f'<a href="#{name}">{title}</a>')
        photos=[]
        for suffix in ("","-mobile"):
            image=out/(name+suffix+".jpg")
            assert image.is_file()
            photos.append(f'<a href="{image.name}"><img loading="lazy" alt="{title}" src="{image.name}"></a>')
        sections.append(f'<section id="{name}"><h2>{title}</h2><div>{"".join(photos)}</div></section>')
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>绿荫枢纽 · 逐页验收</title>
    <style>body{background:#f7f6f2;color:#17211f;font:16px/1.65 system-ui;margin:4% auto;width:92%;max-width:1320px}
    nav{display:flex;flex-wrap:wrap;gap:8px}nav a{background:white;border-radius:20px;padding:4px 14px;color:#8a340e}
    section{margin:40px auto}div{display:grid;grid-template-columns:3.7fr 1fr;gap:16px}img{width:100%;box-shadow:0 4px 20px #1122;border-radius:10px}
    @media(max-width:640px){div{grid-template-columns:1fr}img{max-width:100%}}</style>
    <h1>绿荫枢纽 · 逐页验收</h1><p>隔离环境实拍 · 桌面与手机 · 点击查看原图。登录和旧认证入口为跳转，另由自动化断言验证。</p>"""
    (out/"index.html").write_text(html+"<nav>"+"".join(links)+"</nav>"+"".join(sections)+"</html>",encoding="utf8")

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    out=root/"artifacts/checks/ssr"
    gallery(out)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge")
        page=browser.new_page(viewport={"width":960,"height":720})
        page.goto((out/"index.html").as_uri())
        assert page.locator("section").count()==17
        page.evaluate("async()=>Promise.all(Array.from(document.images,i=>{i.loading='eager';return i.decode()}))")
        marks=root/"src/Verdure.McpPlatform.Api/wwwroot/brand"
        rows=[]
        for icon,bg in [("mark","#fff"),("mark-dark","#fff"),("mark-light","#15191f")]:
            src=(marks/(icon+".svg")).as_uri()
            icons="".join(f'<img width="{n}" height="{n}" src="{src}">' for n in (16,24,40,96))
            rows.append(f'<div style="display:flex;align-items:center;justify-content:space-evenly;background:{bg}">{icons}</div>')
        page.set_viewport_size({"width":420,"height":290})
        page.set_content('<body style="margin:0">'+"".join(rows))
        assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
        page.screenshot(path=out/"marks.png")
        browser.close()
