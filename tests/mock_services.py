"""Local-only MCP service and Xiaozhi device for browser regressions."""
import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from websockets.sync.server import serve


class McpMock(BaseHTTPRequestHandler):
    # Streamable HTTP uses chunked request bodies and persistent connections.
    protocol_version = "HTTP/1.1"

    def handle_one_request(self):
        # The SDK disposes its transient HTTP client after each tool call.
        # Only tolerate a reset while awaiting the next request line.
        self.raw_requestline = None
        try:
            super().handle_one_request()
        except ConnectionResetError:
            if self.raw_requestline is not None:
                raise
            self.close_connection = True

    def log_message(self, *args):
        pass

    def respond(self, status, body=b"", content="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/sse":
            return self.respond(405)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.close_connection=True
        self.end_headers()
        messages = self.server.messages = queue.Queue()
        self.wfile.write(b"event: endpoint\ndata: /messages\n\n")
        self.wfile.flush()
        while True:
            try:
                body = messages.get(timeout=20)
                self.wfile.write(b"event: message\ndata: " + body + b"\n\n")
                self.wfile.flush()
            except (queue.Empty, OSError):
                break

    def do_POST(self):
        if "chunked" in self.headers.get("Transfer-Encoding","").lower():
            data = bytearray()
            while size := int(self.rfile.readline().split(b";")[0],16):
                data.extend(self.rfile.read(size))
                self.rfile.read(2)
            self.rfile.readline()
        else:
            data = self.rfile.read(int(self.headers.get("Content-Length","0")))
        if not data:
            return self.respond(400)
        req = json.loads(data)
        method = req["method"]
        if method=="tools/call":
            if getattr(self.server,"delay",0):
                import time
                time.sleep(self.server.delay)
            self.server.rotated=self.headers.get("Authorization")=="Bearer fixture-rotated"
        self.server.calls.append((self.path, method))
        if getattr(self.server,"fail_sync",False) and method=="tools/list":
            return self.respond(503,b'{"error":"fixture unavailable"}')
        if "id" not in req:
            return self.respond(202)
        if method == "initialize":
            result = dict(protocolVersion=req["params"]["protocolVersion"], capabilities={"tools":{}},
                          serverInfo={"name":"fixture","version":"1"})
        elif method == "tools/list":
            result = {"tools":[dict(name=name,description="Test tool "+name,inputSchema={
                "type":"object","properties":{}}) for name in ("echo","other")]}
        elif method == "tools/call":
            result = {"content":[{"type":"text","text":"local-response"}],"isError":False}
        else:
            result = {}
        demo = getattr(self.server,"catalog",{}).get(self.path.strip("/"))
        if demo and method=="tools/list":
            result={"tools":[dict(name=k,description=v,inputSchema={"type":"object","properties":{}}) for k,v in demo[2].items()]}
        if demo and method=="tools/call":
            result={"content":[{"type":"text","text":demo[2][req["params"]["name"]]}],"isError":False}
        body = json.dumps({"jsonrpc":"2.0","id":req["id"],"result":result}).encode()
        if self.path == "/messages":
            self.server.messages.put(body)
            return self.respond(202)
        return self.respond(200,body)


class Devices:
    def __init__(self, stack):
        self.http = ThreadingHTTPServer(("127.0.0.1",0), McpMock)
        self.http.calls = []
        self.url = "http://127.0.0.1:" + str(self.http.server_port)
        self.clients = queue.Queue()
        self.ws = serve(self.connect,"127.0.0.1",0)
        self.address = "ws://127.0.0.1:" + str(self.ws.socket.getsockname()[1])
        stack.callback(self.http.server_close)
        for server in (self.http,self.ws):
            threading.Thread(target=server.serve_forever,daemon=True).start()
            stack.callback(server.shutdown)

    def connect(self, ws):
        self.clients.put(ws)
        ws.recv_events_thread.join()

    def verify(self, timeout=25):
        ws = self.clients.get(timeout=timeout)
        def rpc(i, method, params):
            ws.send(json.dumps(dict(jsonrpc="2.0",id=i,method=method,params=params)))
            data=json.loads(ws.recv(timeout=20))
            assert data.get("id")==i and "result" in data,(method,list(data.keys()),data.get("error",{}).get("code"),self.http.calls[-6:])
            return data["result"]
        rpc(1,"initialize",dict(protocolVersion="2025-03-26",capabilities={},clientInfo={"name":"fixture","version":"1"}))
        ws.send(json.dumps(dict(jsonrpc="2.0",method="notifications/initialized")))
        rpc(2,"ping",{})
        listing=rpc(3,"tools/list",{})
        assert [t["name"] for t in listing["tools"]]==["echo"]
        result=rpc(4,"tools/call",dict(name="echo",arguments={}))
        assert "local-response" in str(result)
        return ws
