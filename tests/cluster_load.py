"""Isolated two-process release check. Run after publishing to artifacts/release."""
import argparse
import json, time, threading, statistics, math, re
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
import psycopg, httpx
from playwright.sync_api import sync_playwright
from website import fixture, ROOT
from mock_services import Devices

def report(label, samples):
    ordered=sorted(samples)
    print(label, len(samples), "ms p50/p95/max",*[round(x,1) for x in (
        statistics.median(ordered),ordered[math.ceil(len(ordered)*.95)-1],ordered[-1])],flush=True)

def rpc(ws,method,params=None):
    ws.send(json.dumps(dict(jsonrpc="2.0",id=10,method=method,params=params or {})))
    result=json.loads(ws.recv(timeout=15))
    assert result.get("id")==10
    return result

def main(stack,args):
    cluster=dict(pool=args.pool,defaults=args.defaults)
    print("profile",vars(args),flush=True)
    base,_,password,_=fixture(stack,ROOT/"artifacts/release",cluster=cluster)
    nodes=cluster["nodes"]
    device=Devices(stack)
    device.http.delay=args.delay_ms/1000
    pw=stack.enter_context(sync_playwright())
    browser=pw.chromium.launch(channel="msedge")
    stack.callback(browser.close)
    def login(name):
        p=browser.new_page()
        p.goto(base+"/login")
        p.locator("#username").fill(name)
        p.locator("#password").fill(password)
        p.locator("#kc-login").click()
        p.wait_for_url(base+"/dashboard")
        client=stack.enter_context(httpx.Client(trust_env=False,timeout=20,
            cookies={c["name"]:c["value"] for c in p.context.cookies(base) if not c["name"].startswith("KEYCLOAK")}))
        token=p.locator('input[name=__RequestVerificationToken]').first.input_value()
        p.close()
        def post(node,action,**fields):
            r=client.post(nodes[node]+"/actions/"+action,data=dict(fields,__RequestVerificationToken=token))
            dest=r.headers.get("location","")
            assert r.status_code==302 and dest.startswith("/") and "action-error" not in dest,(action,r.status_code)
            return dest
        return client,post
    _,admin=login("manager")
    clients=[login(n) for n in ("alice","bob")]
    first=clients[0][1]
    sid=first(0,"service",name="Shared",endpoint=device.url+"/mcp",protocol="streamable-http",auth="none").split("/")[-1]
    first(0,"sync",id=sid)
    admin(1,"admin-public",id=sid)
    sockets={}
    owners={}
    for i in range(16):
        user=i%2
        node=(i//2)%2
        client,post=clients[user]
        name=f"unit-{user}-{i:02}"
        post(node,"connection",name=name,type="xiaozhi",address=device.address+"/"+name)
        html=client.get(nodes[1-node]+"/connections?q="+name)
        assert html.status_code==200
        cid=re.search(r'/connections/edit/([^"]+)',html.text)[1]
        post(1-node,"binding",connection=cid,service=sid,tools="echo")
        post(node,"enable",id=cid)
        print("waiting for device",name,flush=True)
        ws=device.verify()
        assert ws.request.path=="/"+name
        sockets[name]=ws
        owners[name]=user
        if i%4==3:
            for connected in sockets.values(): assert "result" in rpc(connected,"ping")
    print("16 unique devices, both accounts and both instances initialized",flush=True)
    db=stack.enter_context(psycopg.connect(host="127.0.0.1",port=cluster["port"],user="postgres",
        password=password,dbname="postgres",autocommit=True))
    counts=[]
    done=threading.Event()
    def monitor():
        while not done.is_set():
            counts.append(db.execute("""select application_name,datname,count(*),
                count(*) filter(where state='active'),count(*) filter(where state='idle in transaction')
                from pg_stat_activity where application_name like 'hubload%' group by 1,2""").fetchall())
            done.wait(.1)
    thread=threading.Thread(target=monitor,daemon=True)
    thread.start()
    stack.callback(thread.join,3)
    stack.callback(done.set)
    pool=stack.enter_context(ThreadPoolExecutor(max_workers=40))
    def phase(size,rounds):
        records={"call":[],"list":[],"page":[]}
        start=time.perf_counter()
        def run(i):
            for n in range(rounds):
                t=time.perf_counter()
                if i<size:
                    ws=list(sockets.values())[i]
                    if n%32==0:
                        assert "result" in rpc(ws,"ping")
                        t=time.perf_counter()
                    if n%4==0:
                        kind="list"
                        assert [x["name"] for x in rpc(ws,"tools/list")["result"]["tools"]]==["echo"]
                    else:
                        kind="call"
                        assert "local-response" in str(rpc(ws,"tools/call",{"name":"echo","arguments":{}})["result"])
                else:
                    kind="page"
                    user=i%2
                    route=["/dashboard","/connections","/service-bindings","/mcp-services?tab=public"][n%4]
                    r=clients[user][0].get(nodes[(i+n)%2]+route)
                    assert r.status_code==200 and f"unit-{1-user}-" not in r.text
                records[kind].append((time.perf_counter()-t)*1000)
                time.sleep(.05 if i<size else .12)
        list(pool.map(run,range(size*2)))
        elapsed=time.perf_counter()-start
        print("workers",size*2,"seconds",round(elapsed,2),flush=True)
        for kind,values in records.items():report(kind,values)
    phase(2,12)
    phase(16,args.rounds)
    assert device.clients.empty(),"unexpected duplicate socket"
    done.set()
    thread.join()
    assert counts and counts[-1]
    for key in sorted(set(tuple(row[:2]) for sample in counts for row in sample)):
        print("pool",*key,"peak total/active/idleTx",*[max(row[k] for sample in counts for row in sample if tuple(row[:2])==key) for k in (2,3,4)],flush=True)
    print("samples",len(counts),"peak total",max(sum(row[2] for row in sample) for sample in counts),flush=True)
    admin(1,"admin-private",id=sid)
    shared=False
    def check(name):
        ws=sockets[name]
        allowed=shared or owners[name]==0
        assert bool(rpc(ws,"tools/list")["result"]["tools"])==allowed
        assert ("result" in rpc(ws,"tools/call",{"name":"echo","arguments":{}}))==allowed
    list(pool.map(check,sockets))
    print("PASS cross-instance withdrawal: 8 owners retained, 8 consumers denied",flush=True)
    admin(0,"admin-public",id=sid)
    shared=True
    list(pool.map(check,sockets))
    print("PASS re-publication",flush=True)
    start=time.monotonic()
    cluster["second"].kill()
    cluster["second"].wait(timeout=10)
    time.sleep(1)
    lost={name for name,ws in sockets.items() if not ws.recv_events_thread.is_alive()}
    print("disconnected after instance loss",len(lost),flush=True)
    assert len(lost)==8
    for name in sockets.keys()-lost:check(name)
    print("PASS surviving devices",flush=True)
    recovered=[]
    ping_at=0
    while lost and time.monotonic()-start<200:
        if time.monotonic()>=ping_at:
            for name in sockets.keys()-lost: assert "result" in rpc(sockets[name],"ping")
            ping_at=time.monotonic()+30
        if device.clients.empty():
            time.sleep(.2)
            continue
        ws=device.verify(timeout=5)
        name=ws.request.path[1:]
        assert name in lost,"duplicate connection"
        lost.remove(name)
        sockets[name]=ws
        recovered.append(time.monotonic()-start)
        print("recovered device",len(recovered),"elapsed",round(recovered[-1],1),flush=True)
    print("recovered",len(recovered),"after seconds",[round(v,1) for v in recovered],"missing",len(lost),flush=True)
    time.sleep(5)
    assert not lost and device.clients.empty()
    list(pool.map(check,sockets))
    print("PASS failover without duplicate connections and all 16 tools usable",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--pool",type=int,choices=range(2,17),default=6)
    parser.add_argument("--defaults",action="store_true",help="Use appsettings monitor intervals 30/90/60")
    parser.add_argument("--rounds",type=int,default=400)
    parser.add_argument("--delay-ms",type=int,default=80)
    args=parser.parse_args()
    if not 4<=args.rounds<=2000 or not 0<=args.delay_ms<=3000:
        parser.error("rounds 4..2000, delay 0..3000 ms")
    with ExitStack() as stack:
        main(stack,args)
