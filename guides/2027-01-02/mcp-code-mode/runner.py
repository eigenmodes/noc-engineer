"""Sandbox pod. Accepts a script from the gateway and runs it in a fresh, limited process."""
import asyncio
import json
import os
import resource
import signal
import sys
from pathlib import Path

GUEST = str(Path(__file__).with_name("guest.py"))
TIMEOUT = float(os.environ.get("RUN_TIMEOUT", "30"))
MAX_LINE = 4 * 1024 * 1024
MB = 1024 * 1024
one_at_a_time = asyncio.Semaphore(1)  # scale with replicas, not with concurrency


def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    resource.setrlimit(resource.RLIMIT_AS, (256 * MB, 256 * MB))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))  # no file writes: nothing leaks to the next run
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))  # no fork; not enforced for root


async def pump(reader, writer):
    while line := await reader.readline():
        writer.write(line)
        await writer.drain()


async def handle(reader, writer):
    try:
        job = await reader.readline()
        if not job:  # TCP health probe
            return
        async with one_at_a_time:
            await run(job, reader, writer)
    except (ConnectionError, ValueError):  # peer left, or a line over MAX_LINE
        pass
    finally:
        writer.close()


async def run(job, reader, writer):
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-I", GUEST,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, env={}, cwd="/",
        start_new_session=True, preexec_fn=limits, limit=MAX_LINE,
    )
    proc.stdin.write(job)
    pumps = [asyncio.create_task(pump(reader, proc.stdin)),
             asyncio.create_task(pump(proc.stdout, writer))]
    try:
        done, _ = await asyncio.wait(pumps, timeout=TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            writer.write(json.dumps({"error": f"timeout after {TIMEOUT:g}s"}).encode() + b"\n")
            await writer.drain()
    finally:
        for p in pumps:
            p.cancel()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()
        await asyncio.gather(*pumps, return_exceptions=True)


async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", int(os.environ.get("PORT", "9000")), limit=MAX_LINE)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
