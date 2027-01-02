"""Runs ONE model-written script. Talks JSON lines over stdin/stdout."""
import json
import sys

rpc_in, rpc_out = sys.stdin, sys.stdout
sys.stdin, sys.stdout = None, sys.stderr  # print() must not corrupt the protocol


def send(msg):
    rpc_out.write(json.dumps(msg, default=str) + "\n")
    rpc_out.flush()


class Server:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, tool):
        def call(**args):
            send({"call": f"{self._name}.{tool}", "args": args})
            reply = json.loads(rpc_in.readline())
            if "error" in reply:
                raise RuntimeError(reply["error"])
            return reply["value"]
        return call


job = json.loads(rpc_in.readline())
scope = {name: Server(name) for name in job["servers"]}
try:
    exec(compile(job["code"], "<model>", "exec"), scope)
    send({"done": scope.get("result")})
except BaseException as e:
    send({"error": f"{type(e).__name__}: {e}"})
