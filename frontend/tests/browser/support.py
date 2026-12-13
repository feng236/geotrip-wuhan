import asyncio
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import urllib.request
from urllib.parse import urlsplit


root = Path(__file__).resolve().parents[3]
output = root / ".venv" / "run" / f"ui-{int(time.time())}-{os.getpid()}"
downloads = output / "downloads"
profile = output / "profile"
edge_bin = os.environ.get("EDGE_BINARY", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
base = "http://127.0.0.1:5173"
username = "test_ui_" + secrets.token_hex(6)
password = secrets.token_urlsafe(20)


def run_browser(check):
    downloads.mkdir(parents=True)
    with (output / "edge.log").open("wb") as log:
        browser = subprocess.Popen([edge_bin, "--headless=new", "--remote-debugging-port=0",
                                    "--remote-debugging-address=127.0.0.1", f"--user-data-dir={profile}",
                                    "--window-size=1440,960", "--no-first-run", "--no-default-browser-check",
                                    "--disable-background-networking", "--disable-extensions", "--disable-gpu", "about:blank"],
                                   stdout=subprocess.DEVNULL,
                                   stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            asyncio.run(check(wait_devtools(browser)))
        finally:
            if browser.poll() is None:
                browser.terminate()
            browser.wait(timeout=10)


def wait_devtools(browser):
    path = profile / "DevToolsActivePort"
    for _ in range(50):
        if path.is_file():
            port = path.read_text(encoding="ascii").splitlines()[0]
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=3))
            return next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        if browser.poll() is not None:
            break
        time.sleep(0.2)
    raise RuntimeError(f"Edge debugging did not start. Diagnostic log: {output / 'edge.log'}")


class Tab:
    def __init__(self, ws):
        self.ws = ws
        self.i = 0
        self.errors = []
        self.map_requests = {}
        self.map_responses = []
        self.map_failures = []
        self.fetch_handler = None

    async def cmd(self, method, **params):
        self.i += 1
        cmd_id = self.i
        await self.ws.send(json.dumps(dict(id=cmd_id, method=method, params=params)))
        while True:
            message = json.loads(await asyncio.wait_for(self.ws.recv(), 20))
            if message.get("method") == "Runtime.exceptionThrown":
                details = message["params"]["exceptionDetails"]
                self.errors.append(details.get("exception", {}).get("description", details.get("text", "exception")).splitlines()[0])
            if message.get("method") == "Network.requestWillBeSent":
                n = message["params"]
                url = urlsplit(n["request"]["url"])
                if url.hostname and url.hostname.endswith((".amap.com", ".autonavi.com", ".gaode.com")):
                    self.map_requests[n["requestId"]] = (url.hostname, url.path)
            if message.get("method") == "Network.responseReceived":
                n = message["params"]
                if n["requestId"] in self.map_requests:
                    addr = self.map_requests[n["requestId"]]
                    self.map_responses.append((*addr, int(n["response"]["status"]), n["response"]["mimeType"]))
            if message.get("method") == "Network.loadingFailed":
                n = message["params"]
                if n["requestId"] in self.map_requests:
                    self.map_failures.append((*self.map_requests[n["requestId"]], n["errorText"]))
            if message.get("method") == "Fetch.requestPaused" and self.fetch_handler is not None:
                command = self.fetch_handler(message["params"])
                if command:
                    name, args = command
                    self.i += 1
                    await self.ws.send(json.dumps(dict(id=self.i, method=name, params=args)))
            if message.get("id") == cmd_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']['message']}")
                return message["result"]

    async def js(self, expression):
        response = await self.cmd("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in response:
            raise RuntimeError(response["exceptionDetails"].get("exception", {}).get("description", "JS evaluation failed"))
        return response["result"].get("value")

    async def wait(self, expression, label, timeout=15):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            if await self.js(expression):
                return
            await asyncio.sleep(0.16)
        await self.screenshot("failure")
        raise AssertionError(label)

    async def click(self, selector):
        literal = json.dumps(selector)
        await self.wait(f"!!document.querySelector({literal})", selector)
        await self.js(f"document.querySelector({literal}).click()")

    async def button(self, name):
        query = "[...document.querySelectorAll('button')].find(e => e.getClientRects().length && e.textContent.trim().includes(" + json.dumps(name, ensure_ascii=False) + "))"
        await self.wait(f"!!({query})", name)
        await self.js(f"({query}).click()")

    async def viewport(self, width, height):
        await self.cmd("Emulation.setDeviceMetricsOverride", width=width, height=height,
                       deviceScaleFactor=1, mobile=False)

    async def screenshot(self, name):
        try:
            asset = await self.cmd("Page.captureScreenshot", format="png", captureBeyondViewport=False)
            (output / f"{name}.png").write_bytes(base64.b64decode(asset["data"]))
        except Exception:
            pass
