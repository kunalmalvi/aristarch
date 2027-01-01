"""Local relay that adds the real API key, so test models never hold it.

The client is pointed at the relay and given a placeholder key. Only the calls a
chat needs are forwarded (InvokeMCP, which serves web tools, is not one). A test model can still spend credits through the relay,
but it cannot read the key.
"""
import base64
import http.client
import http.server
import os
import threading
import urllib.parse

PLACEHOLDER = "relay-placeholder"
MANAGEMENT, RUNTIME = "management.us-east-1.kiro.dev", "runtime.us-east-1.kiro.dev"
ROUTES = {  # operation -> host; anything else is refused
    "ListAvailableModels": MANAGEMENT,
    "GetProfile": MANAGEMENT,
    "GetUsageLimits": MANAGEMENT,
    "GetUserPreference": MANAGEMENT,
    "GetEffectiveEnterpriseManagementResourceWithToken": MANAGEMENT,
    "GetFeatureConfiguration": RUNTIME,
    "GenerateAssistantResponse": RUNTIME,
    "CreateResponse": RUNTIME,
    "responses": RUNTIME,  # POST /v1/responses
}
HOP = {"host", "connection", "content-length", "transfer-encoding", "proxy-connection",
       "proxy-authorization", "authorization", "accept-encoding", "keep-alive"}


def connect(host):
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    if not proxy:
        return http.client.HTTPSConnection(host, timeout=300)
    parts = urllib.parse.urlsplit(proxy)
    connection = http.client.HTTPSConnection(parts.hostname, parts.port, timeout=300)
    auth = {}
    if parts.username:
        token = base64.b64encode(f"{parts.username}:{parts.password or ''}".encode()).decode()
        auth["Proxy-Authorization"] = f"Basic {token}"
    connection.set_tunnel(host, 443, headers=auth)
    return connection


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def refuse(self, status, reason):
        self.server.refused.append(reason)
        self.send_response(status)
        self.send_header("content-length", "0")
        self.send_header("connection", "close")
        self.end_headers()
        self.close_connection = True

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        operation = self.headers.get("x-amz-target", "").rsplit(".", 1)[-1]
        path = urllib.parse.urlsplit(self.path).path
        operation = operation or ("responses" if path == "/v1/responses" else "")
        if operation not in ROUTES:
            return self.refuse(403, f"{self.headers.get('x-amz-target')} {self.path}")
        if self.headers.get("authorization") != f"Bearer {PLACEHOLDER}":
            return self.refuse(401, f"{operation}: not the placeholder key")
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        headers["Authorization"] = f"Bearer {self.server.key}"
        upstream = connect(ROUTES[operation])
        try:
            upstream.request("POST", self.path, body, headers)
            response = upstream.getresponse()
            self.send_response(response.status)
            for name, value in response.getheaders():
                if name.lower() not in HOP:
                    self.send_header(name, value)
            self.send_header("transfer-encoding", "chunked")
            self.end_headers()
            while chunk := response.read1(65536):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (OSError, http.client.HTTPException) as error:
            self.server.refused.append(f"{operation}: {type(error).__name__}")
            self.close_connection = True
        finally:
            upstream.close()


def start(key):
    """Start the relay on a free local port and return the server."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.key, server.refused = key, []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def address(server):
    return f"http://127.0.0.1:{server.server_address[1]}"


def client_settings(server):
    """Settings that send the Kiro client's calls to the relay."""
    target = {"endpoint": address(server), "region": "us-east-1"}
    names = ["codewhisperer", "q", "krs", "cps", "kiroauth"]
    return {f"api.{name}.service": target for name in names}
