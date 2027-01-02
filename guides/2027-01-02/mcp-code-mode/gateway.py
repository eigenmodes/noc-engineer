"""MCP server with two tools, search_tools and run_code, in front of existing MCP servers."""
import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import AsyncExitStack

from mcp import Client
from mcp.server.mcpserver import MCPServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("codemode")

with open(os.environ.get("CONFIG", "config.json")) as f:
    SERVERS = json.load(f)  # {"noc": {"url": "...", "tools": ["list_hosts"]}}
RUNNER_HOST, RUNNER_PORT = os.environ.get("RUNNER", "127.0.0.1:9000").split(":")
MAX_CALLS = 50
MAX_RESULT = 20_000           # characters that may reach the model
MAX_LINE = 4 * 1024 * 1024
RUN_DEADLINE = 60             # includes waiting for a free runner
CATALOG_TTL = 300

mcp = MCPServer("code-mode", instructions=(
    "Call search_tools first to get exact names and schemas, then run_code once with a script that "
    "chains the calls, filters the data and returns only what is needed."))
_catalog: dict = {}
_loaded_at = float("-inf")


async def catalog():
    """Allowlisted tools only, refreshed every CATALOG_TTL seconds."""
    global _catalog, _loaded_at
    if time.monotonic() - _loaded_at > CATALOG_TTL:
        fresh, complete = {}, True
        for name, cfg in SERVERS.items():
            try:
                async with Client(cfg["url"], read_timeout_seconds=10) as c:
                    cursor = None
                    while True:
                        page = await c.list_tools(cursor=cursor)
                        fresh.update({f"{name}.{t.name}": t for t in page.tools if t.name in cfg["tools"]})
                        cursor = page.next_cursor
                        if not cursor:
                            break
            except Exception as e:
                complete = False
                log.warning("catalog: %s unavailable: %r", name, e)
        _catalog = fresh
        if complete:
            _loaded_at = time.monotonic()
    return _catalog


def unpack(result, tool):
    text = "\n".join(b.text for b in result.content if b.type == "text")
    if result.is_error:
        raise RuntimeError(text or "tool failed")
    value = result.structured_content
    if value is not None:
        # The Python SDK wraps non-object returns as {"result": ...}
        props = (tool.output_schema or {}).get("properties", {})
        return value["result"] if list(props) == ["result"] else value
    try:
        return json.loads(text)
    except ValueError:
        return text


@mcp.tool()
async def search_tools(query: str) -> str:
    """Find available tools by keywords (English). Returns call names, descriptions and JSON schemas."""
    words = query.lower().split()
    scored = []
    for name, t in (await catalog()).items():
        hay = f"{name} {t.description or ''}".lower()
        if score := sum(w in hay for w in words):
            scored.append((score, name, t))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return json.dumps([{"call": n, "description": t.description, "args": t.input_schema,
                        "returns": t.output_schema} for _, n, t in scored[:8]], ensure_ascii=False)


@mcp.tool()
async def run_code(code: str) -> str:
    """Run a Python script in an isolated sandbox with no network.

    Call tools as server.tool(arg=value), keyword arguments only, synchronously.
    Assign the final JSON-serializable answer to a variable named `result`.
    Filter and aggregate inside the script. Only `result` comes back; print() is discarded.
    """
    run_id = uuid.uuid4().hex[:8]
    log.info("run=%s code=%s", run_id, json.dumps(code))
    try:
        async with asyncio.timeout(RUN_DEADLINE):
            out = await execute(run_id, code)
    except TimeoutError:
        out = {"error": "run deadline exceeded"}
    except OSError as e:
        out = {"error": f"sandbox unavailable: {e}"}
    log.info("run=%s finished ok=%s", run_id, "error" not in out)
    text = json.dumps(out, ensure_ascii=False)
    if len(text) > MAX_RESULT:
        return json.dumps({"error": f"result is {len(text)} chars, limit {MAX_RESULT}. Filter or aggregate more."})
    return text


async def execute(run_id, code):
    tools = await catalog()
    reader, writer = await asyncio.open_connection(RUNNER_HOST, int(RUNNER_PORT), limit=MAX_LINE)
    try:
        async with AsyncExitStack() as stack:
            clients, calls = {}, 0

            async def call(name, args):
                nonlocal calls
                calls += 1
                if calls > MAX_CALLS:
                    raise RuntimeError(f"more than {MAX_CALLS} tool calls")
                if name not in tools:  # the security boundary: never trust the sandbox
                    raise RuntimeError(f"tool not allowed: {name}")
                server, tool = name.split(".", 1)
                if server not in clients:
                    clients[server] = await stack.enter_async_context(
                        Client(SERVERS[server]["url"], read_timeout_seconds=20))
                return unpack(await clients[server].call_tool(tool, args), tools[name])

            async def send(msg):
                writer.write(json.dumps(msg).encode() + b"\n")
                await writer.drain()

            await send({"code": code, "servers": list(SERVERS)})
            while line := await reader.readline():
                msg = json.loads(line)
                if "call" not in msg:
                    return {"result": msg["done"]} if "done" in msg else {"error": str(msg.get("error"))}
                start = time.monotonic()
                try:
                    reply = {"value": await call(msg["call"], msg["args"])}
                except Exception as e:
                    reply = {"error": str(e)}
                log.info("run=%s tool=%s args=%s ok=%s ms=%d", run_id, msg["call"], json.dumps(msg["args"]),
                         "error" not in reply, (time.monotonic() - start) * 1000)
                await send(reply)
            return {"error": "sandbox stopped (CPU or memory limit)"}
    except (ValueError, KeyError, ConnectionError) as e:
        return {"error": f"sandbox protocol error: {type(e).__name__}"}
    finally:
        writer.close()


if __name__ == "__main__":
    mcp.run("streamable-http", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), stateless_http=True)
