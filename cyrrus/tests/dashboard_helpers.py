"""HTTP harness shared by the dashboard API tests (stdlib only)."""
import http.client
import json
import threading


class Response:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = headers
        self.body = body

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    def header(self, name):
        return self.headers.get(name.lower())


class DashboardHarness:
    def __init__(self, config, projector, host="127.0.0.1"):
        from cyrrus.gateway import create_server

        self.server = create_server(config, projector=projector, host=host, port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def gateway(self):
        return self.server.gateway

    def call(self, method, path, body=None, headers=None, host=None, timeout=15):
        headers = dict(headers or {})
        if host is not None:
            headers["Host"] = host
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            result = Response(
                response.status,
                {key.lower(): value for key, value in response.getheaders()},
                data,
            )
        finally:
            conn.close()
        return result

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.gateway.close(timeout=0)
        self.thread.join(timeout=5)
