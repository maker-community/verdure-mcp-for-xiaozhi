"""Read-only, anonymous homepage benchmark. Requires Playwright and Edge."""
import argparse
import json
from statistics import median
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("url", nargs="?", default="http://localhost:5241/")
parser.add_argument("--runs", type=int, default=3, choices=range(1, 11))
parser.add_argument("--mobile", action="store_true")
parser.add_argument("--slow", action="store_true", help="150 ms RTT, 128 KB/s down, 64 KB/s up")
args = parser.parse_args()
url = urlsplit(args.url)
if (url.hostname not in {"localhost", "127.0.0.1", "hub.verdure-hiro.cn"}
        or url.scheme not in {"http", "https"} or url.username or url.password
        or url.query or url.fragment or url.path not in {"", "/"}
        or (url.hostname == "hub.verdure-hiro.cn" and url.scheme != "https")):
    parser.error("Use a local homepage or the public HTTPS hub homepage")

# The legacy loader also renders the product name. Only the real page has #features.
MARK = """
window.vitals={lcp_ms:0,cls:0,long_tasks:0};
for(const type of ['largest-contentful-paint','layout-shift','longtask']){
  new PerformanceObserver(list=>{
    for(const e of list.getEntries()){
      if(type==='largest-contentful-paint') vitals.lcp_ms=Math.round(e.startTime);
      if(type==='layout-shift'&&!e.hadRecentInput) vitals.cls+=e.value;
      if(type==='longtask') vitals.long_tasks++;
    }
  }).observe({type,buffered:true});
}
const observer = new MutationObserver(() => {
  if (document.querySelector('#features') && document.body &&
      document.body.innerText.includes('Verdure MCP Platform')) {
    performance.mark('hub-content');
    observer.disconnect();
  }
});
observer.observe(document, {childList:true, subtree:true});
"""
METRICS = """
() => {
  const nav = performance.getEntriesByType('navigation')[0];
  const resources = performance.getEntriesByType('resource');
  const framework = resources.filter(r => new URL(r.name).pathname.includes('/_framework/'));
  const bytes = entries => entries.reduce((sum, r) => sum + r.transferSize, 0);
  const mark = name => Math.round(performance.getEntriesByName(name)[0]?.startTime ?? -1);
  return {...window.vitals,ttfb_ms: Math.round(nav.responseStart), fcp_ms: mark('first-contentful-paint'),
          content_ms: mark('hub-content'), requests: resources.length + 1,
          transfer_bytes: nav.transferSize + bytes(resources),
          framework_requests: framework.length, framework_bytes: bytes(framework)};
}
"""
results = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    for _ in range(args.runs):
        context = browser.new_context(locale="zh-CN", service_workers="block",
                                      viewport={"width": 390, "height": 844} if args.mobile
                                      else {"width": 1440, "height": 900})
        try:
            page = context.new_page()
            page.add_init_script(MARK)
            if args.slow:
                session = context.new_cdp_session(page)
                session.send("Network.enable")
                session.send("Network.emulateNetworkConditions", {
                    "offline": False, "latency": 150,
                    "downloadThroughput": 128000, "uploadThroughput": 64000})
            response = page.goto(args.url, wait_until="commit", timeout=30000)
            if not response or not response.ok:
                raise RuntimeError(f"Homepage failed: {response.status if response else 'no response'}")
            page.locator("#features").wait_for(state="visible", timeout=90000)
            page.wait_for_load_state("networkidle", timeout=15000)
            row = page.evaluate(METRICS)
            if row["content_ms"] < 0:
                raise RuntimeError("Missing homepage marker. Check the title and #features.")
            results.append(row)
            print(json.dumps(row), flush=True)
        finally:
            context.close()
    browser.close()
print("median", json.dumps({k: median(r[k] for r in results) for k in results[0]}))
