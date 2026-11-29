"""Check the deployed visitor sandbox on an exclusively assigned staging Rookie."""
import json
import time

from app import visitor_fly as fly
from app.docs_ingestion.fetch import ReviewError, Snapshot
from app.visitor_plan import Example, Step, inspect, select

# Harmless capability checks in exactly the namespace that runs a visitor's program.
PROBE = """
import os, socket, sys, resource
assert os.getuid() == os.getgid() == 65534
assert not any(os.path.exists(p) for p in ('/.sprite/api.sock', '/proc', '/home/sprite', '/var/lib/dayone-visitor'))
assert not any('TOKEN' in k or 'KEY' in k or 'SECRET' in k for k in os.environ)
assert not sys.stdin.read(1)
assert resource.getrlimit(resource.RLIMIT_NPROC) == (1, 1)
try:
    socket.socket()
except PermissionError:
    pass
else:
    raise RuntimeError('Network capability available')
print('isolated')
"""


def qualify(rookie):
    receipt={}
    for title, source in (("system commands","import os"),("process creation","from os import fork"),
                          ("unbounded loop","while True:\n    pass"),("excessive output","print('x' * 600000)")):
        snap=Snapshot(("https://github.com/example/qualification",),"text/markdown",("```python\n"+source+"\n```").encode())
        blocks,digest=inspect(snap)
        try:
            select(blocks,[1],digest)
        except ReviewError as error:
            receipt[title]=str(error)
        else:
            raise RuntimeError("Expected preflight refusal")
    for key, chain in (("unlisted source",("https://example.org/",)),
                       ("private redirect",("https://github.com/example","https://127.0.0.1/"))):
        try:
            inspect(Snapshot(chain,"text/html",b"<pre>print(1)</pre>"))
        except ReviewError as error:
            receipt[key]=str(error)
        else:
            raise RuntimeError("Expected URL refusal")
    probe=Example((Step(PROBE,False,"isolated\n"),),(),(1,),"0"*64)
    reply=fly.arm(rookie,probe,time.time()+90,fly.LIMIT,lambda _:None)
    if reply["exit"]!=0 or reply["stdout"]!="isolated\n":
        raise RuntimeError("Sandbox probe incomplete")
    receipt["private worker"]="UID, stdin, process limit, network, environment and control path checked"
    for name, ex in (("wheel-only install",Example(probe.steps,("pygraphviz==1.11",),probe.anchors,probe.snapshot)),
                     ("bounded output",Example((Step("print('x' * 4096)",False,None),),(),(1,),"0"*64))):
        result=fly.arm(rookie,ex,time.time()+90,1024 if name=="bounded output" else fly.LIMIT,lambda _:None)
        if "blocked" not in result:
            raise RuntimeError(f"Expected refusal of {name}")
        receipt[name]=result["blocked"]
    rookie.check(network=fly.NETWORK)
    return receipt


if __name__=="__main__":
    print(json.dumps(qualify(fly.configured()),indent=2))
