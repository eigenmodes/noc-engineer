"""End-to-end checks. Run as a NON-root user: python tests/e2e_check.py"""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from mcp import Client

ROOT = Path(__file__).resolve().parent.parent
assert os.getuid() != 0, "run as non-root: RLIMIT_NPROC is not enforced for root"


def start(script, port, **env):
    p = subprocess.Popen([sys.executable, script], cwd=ROOT, env={**os.environ, **env})
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return p
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"{script} did not start")


GOOD = """
bad = []
for h in noc.list_hosts(site="tlv"):
    if h["role"] != "edge":
        continue
    s = [x["loss"] for x in noc.get_packet_loss(host=h["host"])["samples"]]
    avg = sum(s) / len(s)
    if avg > 1:
        bad.append({"host": h["host"], "avg_loss": avg})
result = bad
"""


async def main():
    async with Client("http://127.0.0.1:8000/mcp") as c:
        async def tool(name, **args):
            r = await c.call_tool(name, args)
            assert not r.is_error, r
            return json.loads(r.content[0].text)

        async def run(code):
            return await tool("run_code", code=code)

        def check(label, ok, got):
            print("PASS" if ok else "FAIL", label, "->", str(got)[:110])
            assert ok

        names = sorted(t.name for t in (await c.list_tools()).tools)
        check("only two tools exposed", names == ["run_code", "search_tools"], names)
        found = [t["call"] for t in await tool("search_tools", query="packet loss")]
        check("search", found == ["noc.get_packet_loss"], found)
        found = await tool("search_tools", query="restart")
        check("blocked tool is not listed", found == [], found)
        r = await run(GOOD)
        check("chained calls", r == {"result": [{"host": "tlv-srv07", "avg_loss": 4.0}]}, r)
        r = await run('noc.restart_host(host="x")')
        check("blocked tool is refused", "not allowed" in r.get("error", ""), r)
        r = await run("result = 1/0")
        check("script error is reported", "ZeroDivisionError" in r["error"], r)
        r = await run("import os\nos.fork()")
        check("fork denied", "error" in r and "BlockingIOError" in r["error"], r)
        r = await run("import os\nresult = dict(os.environ)")
        check("no secrets in env", set(r["result"]) <= {"LC_CTYPE"}, r)
        r = await run("open('/dev/shm/leak', 'w', buffering=1).write('x\\n')")
        check("no file writes", "OSError" in r.get("error", ""), r)
        r = await run("x = 'a' * (10**9)")
        check("memory limit", "error" in r, r)
        r = await run("import time\ntime.sleep(60)")
        check("wall timeout", "timeout" in r["error"], r)
        r = await run("for i in range(60): noc.list_hosts(site='a')")
        check("call limit", "more than 50" in r["error"], r)
        r = await run("result = 'x' * 50000")
        check("result limit", "limit 20000" in r["error"], r)
        r = await run("import os\nos.write(1, b'garbage\\n')\nresult = 1")
        check("broken protocol is contained", "error" in r, r)
        rs = await asyncio.gather(*(run(f"result = {i}") for i in range(5)))
        check("parallel runs queue up", [x["result"] for x in rs] == list(range(5)), rs)
        r = await run("result = 'still alive'")
        check("runner survives all of it", r["result"] == "still alive", r)

    async with Client("http://127.0.0.1:8101/mcp") as c:  # what direct calling would put in context
        size = 0
        hosts = await c.call_tool("list_hosts", {"site": "tlv"})
        size += sum(len(b.text) for b in hosts.content)
        for i in range(1, 40, 2):
            r = await c.call_tool("get_packet_loss", {"host": f"tlv-srv{i:02}"})
            size += sum(len(b.text) for b in r.content)
    print(f"tool output reaching the model: direct={size} chars, code mode={len(json.dumps({'result': [{'host': 'tlv-srv07', 'avg_loss': 4.0}]}))} chars")


procs = []
try:
    procs.append(start("tests/demo_server.py", 8101))
    procs.append(start("runner.py", 9000, RUN_TIMEOUT="5"))
    procs.append(start("gateway.py", 8000))
    asyncio.run(main())
finally:
    for p in procs:
        p.terminate()
