"""Stand-in for the op-node RPC, for a dry run without an L2. Output roots are keccak("output" ‖ block).
Usage: python3 -m kit.mock_opnode 9545     (the safe head advances by one block every 2 seconds)"""
import json, sys, time, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from web3 import Web3

class State: start = time.time(); manual = None
def safe(): return State.manual if State.manual is not None else 1000 + int((time.time() - State.start) / 2)
def root(n): return Web3.keccak(b"output" + n.to_bytes(8, "big"))

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if q["method"] == "optimism_outputAtBlock": res = {"version": "0x" + "00" * 32, "outputRoot": "0x" + root(int(q["params"][0], 16)).hex().replace("0x", "")}
        elif q["method"] == "optimism_syncStatus": res = {"safe_l2": {"number": safe()}, "finalized_l2": {"number": safe()}}
        else: res = None
        body = json.dumps({"jsonrpc": "2.0", "id": q.get("id"), "result": res}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

class Node:
    """One stand-in node on its own port. `override` maps a block to the root that this node serves for it, and
    `head` freezes the node at a block: a frozen node answers a later block with the root of its head."""
    def __init__(self, port, head=None):
        self.override = {}; self.head = head; node = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if q["method"] == "optimism_outputAtBlock":
                    n = int(q["params"][0], 16)
                    if node.head is not None and n > node.head: n = node.head
                    r = node.override.get(n, root(n))
                    res = {"version": "0x" + "00" * 32, "outputRoot": "0x" + bytes(r).hex()}
                else: res = None
                body = json.dumps({"jsonrpc": "2.0", "id": q.get("id"), "result": res}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        self.srv = HTTPServer(("127.0.0.1", port), Handler); self.url = f"http://127.0.0.1:{port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def stop(self): self.srv.shutdown(); self.srv.server_close()


def serve(port, background=False):
    srv = HTTPServer(("127.0.0.1", port), H)
    if background: threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
    srv.serve_forever()

if __name__ == "__main__": serve(int(sys.argv[1]) if len(sys.argv) > 1 else 9545)
