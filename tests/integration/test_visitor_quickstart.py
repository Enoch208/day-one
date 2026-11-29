import io
import json
import threading
import time
import zipfile
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import visitor_fly as fly, visitor_plan as plan
from app.api import visitor
from app.auth import OwnerStore, TooManyRequests
from app.docs_ingestion.fetch import ReviewError, Snapshot
from app.main import app
from app.visitor_queue import VisitorQueue


def test_official_hosts_and_redirect_boundaries():
    for url in ("https://evilreadthedocs.io/", "https://github.com.example.org/",
                "https://docs.random.example/", "https://127.0.0.1/", "https://github.com:99/a",
                "https://github.com@evil.com/"):
        with pytest.raises(ReviewError):
            plan.allowed_url(url)
    assert plan.allowed_url("https://project.readthedocs.io/example")
    assert plan.allowed_url("https://docs.example.org/a", ["docs.example.org"])
    snapshot = Snapshot(("https://github.com/a", "https://127.0.0.1/"), "text/html", b"<pre>print(1)</pre>")
    with pytest.raises(ReviewError):
        plan.inspect(snapshot)


def test_transcripts_do_not_widen_what_was_verified():
    blocks = ["pip install pyyaml", ">>> import yaml", '>>> yaml.load("x")\n\n\'x\'']
    example = plan.select(blocks,[1,2,3],"f"*64)
    assert example.packages == ("pyyaml",)
    assert example.verdict(1,"'x'\n") == "FAILED"
    assert example.verdict(0,"'x'") == "OUTPUT MISMATCH"
    assert example.verdict(0,"'x'\n") == "PASS"
    amended = plan.patch(example,{"action":"replace_line","step":2,"line":1,"text":'yaml.safe_load("x")'})
    assert amended.steps[-1].expected == example.steps[-1].expected
    assert amended.verdict(0,"'x'\n",True) == "FIXED"
    with pytest.raises(ReviewError):
        plan.patch(example,{"action":"replace_line","step":2,"line":1,"text":"print('x')"})
    script = plan.select(["result = 42"],[1],"a"*64)
    assert script.verdict(0,"",True) == plan.NO_OUTPUT
    with zipfile.ZipFile(io.BytesIO(plan.starter(script,"",plan.NO_OUTPUT))) as z:
        assert z.read("example.py").decode() == script.script()
        assert z.namelist() == ["example.py","requirements.txt","README.md"]


@pytest.mark.parametrize("text", ["import subprocess", "from multiprocessing import Process", "input()",
                                  "pip install ./project", "pip install git+https://example.org/package",
                                  "pip install --extra-index-url example.org", "launch(api_key='example')"])
def test_refuse_unsupported_effects_before_dispatch(text):
    with pytest.raises(ReviewError):
        plan.parse_block(text)


def test_human_render_mode_is_preserved_and_blocked_only_on_observed_display_failure():
    from runner.visitor.arm import display_failure

    source = "env = gym.make('LunarLander-v3', render_mode='human')"
    example = plan.select([source], [1], "a" * 64)
    assert example.steps[0].source.strip() == source
    diagnostic = "pygame.error: No available video device"
    assert display_failure(1, diagnostic) == "Needs a display — No available video device"
    assert display_failure(0, diagnostic) is None
    assert display_failure(1, "ModuleNotFoundError: No module named 'pygame'") is None


def test_fresh_restore_on_each_repair_and_starter_from_last_arm(monkeypatch):
    observed=[]
    example = plan.select(["result = 42"],[1],"f"*64)
    rookie = type("Rookie",(),{"checkpoint":"v1"})()
    monkeypatch.setattr(fly,"spend",lambda _:0)
    monkeypatch.setattr(fly,"propose",lambda *a:{"action":"install","package":"some-wheel"})
    def run(rookie,ex,deadline,limit,update):
        observed.append((ex.packages,limit))
        return dict(exit=0 if ex.packages else 1,stdout="",matched=True,bytes=12,requirements="",
                    error="ModuleNotFoundError" if not ex.packages else "",missing="")
    monkeypatch.setattr(fly,"arm",run)
    result,zipdata=fly.execute(example,lambda _:None,rookie=rookie)
    assert result["label"]==plan.NO_OUTPUT and zipdata
    assert observed==[((),fly.LIMIT),(("some-wheel",),fly.LIMIT-12)]
    monkeypatch.setattr(fly,"spend",lambda _:5)
    with pytest.raises(ReviewError,match="budget"):
        fly.execute(example,lambda _:None,rookie=rookie)


def test_fifo_private_receipt_sliding_quota_and_campaign(tmp_path):
    store=OwnerStore(tmp_path/"runs.db")
    entered,finish=threading.Event(),threading.Event()
    def run(example,status):
        entered.set()
        assert finish.wait(5)
        return {"label":"PASS"},b"zip"
    queue=VisitorQueue(store,run)
    def submit(session,peer):
        queue.preview(session,[">>> 2 + 2\n4"],"e"*64)
        return queue.submit(session,peer,"e"*64,[1])
    try:
        first=submit("a","peer")
        assert entered.wait(1)
        second=submit("b","peer")
        assert queue.receipt(second,"b")["position"]==1
        assert queue.receipt(first,"b") is None and queue.download(first,"b") is None
        submit("a","peer")
        with pytest.raises(TooManyRequests):
            submit("new-cookie","peer")
        finish.set()
        end=time.monotonic()+2
        while not queue.download(first,"a") and time.monotonic()<end:
            time.sleep(.01)
        assert queue.download(first,"a")==b"zip"
        with closing(store.connect()) as db,db:
            now=int(time.time())
            db.executemany("INSERT INTO visitor_receipts VALUES(?,?,?,?,?)",[(str(i),"other","other",now,"{}") for i in range(37)])
        with pytest.raises(TooManyRequests):
            submit("c","p2")
    finally:
        finish.set()
        queue.close()


def test_browser_session_bound_flow_and_disabled_entrance(monkeypatch,tmp_path):
    monkeypatch.setenv("DAY_ONE_DB",str(tmp_path/"site.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN","https://testserver")
    monkeypatch.delenv("DAY_ONE_VISITOR_MODE",raising=False)
    with TestClient(app,base_url="https://testserver") as c:
        assert c.get("/quickstart").status_code==404
        assert "Try your quickstart" not in c.get("/").text
        store=app.state.owners
        app.state.visitor=VisitorQueue(store,lambda example,status:({"label":"PASS"},b"starter"))
        async def get(url,redirects):
            assert redirects==[]
            return Snapshot((url,),"text/html",b"<pre>&gt;&gt;&gt; 1 + 1\n2</pre>")
        monkeypatch.setattr(visitor,"fetch",get)
        response=c.get("/quickstart")
        assert response.status_code==200 and response.headers["x-robots-tag"].startswith("noindex")
        snap=c.post("/quickstart/inspect",json={"url":"https://docs.python.org/example"},headers={"Origin":"https://testserver"}).json()
        assert snap["blocks"][0]["expected"]
        submit=c.post("/quickstart/run",json={"snapshot":snap["snapshot"],"blocks":[1]},headers={"Origin":"https://testserver"})
        assert submit.status_code==202
        key=submit.json()["id"]
        assert c.get("/quickstart/run/"+key).status_code==200
        c.cookies.clear()
        c.get("/quickstart")
        assert c.get("/quickstart/run/"+key).status_code==404
        assert c.get("/quickstart/run/"+key+"/starter.zip").status_code==404

@pytest.mark.parametrize("program,reason", [
    ("from os import system","system"),
    ("from os import fork","system"),
    ("while True:\n    pass","unbounded"),
    ("print('a' * 600000)","output"),
])
def test_reject_resource_abuse_before_execution(program,reason):
    with pytest.raises(ReviewError,match=reason):
        plan.parse_block(program)


def test_actual_limit_on_subprocess_output_and_time(tmp_path,monkeypatch):
    import importlib.util
    import subprocess
    import sys
    spec=importlib.util.spec_from_file_location("visitor_arm",Path("runner/visitor/arm.py"))
    arm=importlib.util.module_from_spec(spec);spec.loader.exec_module(arm)
    original=subprocess.Popen
    commands=iter(([sys.executable,"-c","print('x' * 4096)"],[sys.executable,"-c","import time; time.sleep(2)"]))
    def start(_command,**kwargs):
        assert kwargs["stdin"] == subprocess.DEVNULL
        return original(next(commands),**kwargs)
    monkeypatch.setattr(arm.subprocess,"Popen",start)
    with pytest.raises(ValueError,match="output limit"):
        arm.invoke(tmp_path,["example"],time.time()+2,[1024])
    with pytest.raises(TimeoutError,match="time limit"):
        arm.invoke(tmp_path,["example"],time.time()+0.1,[1024])


def test_repair_caps_and_unknown_billing_fail_closed(monkeypatch):
    ex=plan.select(["a = 1"],[1],"a"*64)
    dummy=type("R",(),{"checkpoint":"v1"})()
    count=[]
    def arm(r,ex,deadline,size,update):
        count.append(ex)
        return dict(exit=1,stdout="",bytes=1,error="TypeError",missing="",requirements="",matched=False)
    monkeypatch.setattr(fly,"arm",arm)
    monkeypatch.setattr(fly,"spend",lambda _:0)
    monkeypatch.setattr(fly,"propose",lambda *a:{"action":"install","package":"package"+str(len(count))})
    receipt,archive=fly.execute(ex,lambda msg:None,rookie=dummy)
    assert len(count)==3 and len(receipt["attempts"])==3 and archive is None


def test_documented_output_in_separate_html_or_markdown_block():
    for media,body in [
        ("text/html",b"<pre>print(2)</pre><p>Expected output:</p><pre>2</pre>"),
        ("text/markdown",b"```python\nprint(2)\n```\nOutput:\n\n```output\n2\n```"),
    ]:
        blocks,digest=plan.inspect(Snapshot(("https://docs.python.org/q",),media,body))
        ex=plan.select(blocks,[1],digest)
        assert ex.verdict(0,"2\n")=="PASS"
        assert ex.verdict(0,"3\n")=="OUTPUT MISMATCH"
        with pytest.raises(ReviewError):
            plan.select(blocks,[1,2],digest)


def test_non_python_fences_and_two_coordinate_checks():
    blocks,digest=plan.inspect(Snapshot(("https://github.com/q",),"text/markdown",b"```javascript\nconsole.log(1)\n```"))
    with pytest.raises(ReviewError):
        plan.select(blocks,[1],digest)
    ex=plan.select([">>> print(1)\n1\n>>> print(2)\n2"],[1],"a"*64)
    assert ex.checks()==[1,2]
    assert "print(2)" not in ex.script(1)


def test_project_setup_uses_official_metadata_and_extra_is_one_repair(monkeypatch):
    from app import visitor_project
    fetched=[]
    def data(name,until):
        fetched.append(name)
        return {"info":{"name":"gymnasium","project_urls":{"Documentation":"https://gymnasium.farama.org"},
                        "provides_extra":["box2d"]}}
    monkeypatch.setattr(visitor_project,"metadata",data)
    setup=visitor_project.baseline("https://gymnasium.farama.org/example",["import gymnasium as gym"])
    assert setup["packages"]==["gymnasium"] and setup["extras"]==["box2d"]
    documented = visitor_project.baseline("https://gymnasium.farama.org/example", [
        'pip install "gymnasium[box2d]"', "import gymnasium as gym",
    ])
    assert documented["packages"] == ["gymnasium[box2d]"]
    assert documented["source"] == "Install command on the reviewed page"
    with pytest.raises(ReviewError, match="quoting"):
        plan.parse_block('pip install "gymnasium[box2d]')
    with pytest.raises(ReviewError):
        visitor_project.baseline("https://github.com/someone/gymnasium",["import gymnasium as gym"])
    ex=plan.select(["pip install gymnasium",">>> import gymnasium as gym\n>>> gym.__name__\n'gymnasium'"],[1,2],"e"*64)
    amended=plan.patch(ex,{"action":"install","package":"gymnasium[box2d]"})
    assert amended.packages==("gymnasium","gymnasium[box2d]")
    assert amended.steps==ex.steps


def test_signed_catalog_check_does_not_run_or_persist_visitor_inputs(tmp_path,monkeypatch):
    import asyncio
    from app import visitor_catalog, watch
    store=OwnerStore(tmp_path/"state.db")
    snap=Snapshot(("https://docs.python.org/q",),"text/html",b"<pre>&gt;&gt;&gt; 1 + 1\n2</pre>")
    _,digest=plan.inspect(snap)
    catalog=tmp_path/"examples.json"
    catalog.write_text(json.dumps([{"key":"example","source":snap.urls[0],"snapshot":digest}]))
    monkeypatch.setattr(visitor_catalog,"CATALOG",catalog)
    monkeypatch.setenv("DAY_ONE_VISITOR_WATCH_SECRET","x"*32)
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET","y"*32)
    calls=[]
    async def read(url,hosts):
        calls.append(url)
        return snap
    monkeypatch.setattr(visitor_catalog.fetch,"fetch",read)
    wake=watch.Wake(kind="nightly",event_id="night-1",timestamp=int(time.time()))
    signature=watch.signature_for("catalog",wake,"visitor-watch")
    import hmac
    wrong_scope = hmac.digest(b"y"*32, watch.signing_payload("catalog", wake, "visitor-watch"), "sha256").hex()
    with pytest.raises(watch.InvalidSignature):
        asyncio.run(visitor_catalog.nightly(store, wake, wrong_scope))
    with pytest.raises(watch.InvalidSignature):
        asyncio.run(visitor_catalog.nightly(store,wake,"wrong"))
    assert asyncio.run(visitor_catalog.nightly(store,wake,signature))["checks"][0]["state"]=="Source unchanged"
    assert asyncio.run(visitor_catalog.nightly(store,wake,signature))["checks"]==[]
    assert len(calls)==1
    assert visitor_catalog.entries(store)[0]["watch"]["at"]
    with closing(store.connect()) as db, db:
        db.execute("UPDATE visitor_source_checks SET state='CHECKING',stamp=?", (int(time.time())-120,))
    assert "watch" not in visitor_catalog.entries(store)[0]
    assert asyncio.run(visitor_catalog.nightly(store,wake,signature))["checks"][0]["state"] == "Source unchanged"


def test_typed_provider_attribution_never_changes_the_oracle():
    from app.visitor_catalog import classify
    assert classify({"attempts":[{"label":"PASS"}]},None,"id","mentor") is None
