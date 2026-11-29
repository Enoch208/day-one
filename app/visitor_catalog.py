"""Nightly source checks and optional Jev attribution for explicitly published examples."""
import hmac
import json
import os
import re
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app import visitor_fly, watch
from app.docs_ingestion import fetch
from app.verifier import judgment_jev as jev
from app.visitor_plan import allowed_url, inspect

CATALOG = Path(__file__).resolve().parents[1]/"targets"/"visitor_examples.json"


def receipt_guide(entries, receipt):
    return next((entry for entry in entries if entry["key"] == receipt.get("guide_key")
                 and entry["snapshot"] == receipt.get("snapshot")
                 and entry["blocks"] == receipt.get("blocks")), None)

SCHEMA = """
CREATE TABLE IF NOT EXISTS visitor_source_checks(
 day INTEGER NOT NULL, key TEXT NOT NULL, stamp INTEGER NOT NULL, state TEXT NOT NULL,
 PRIMARY KEY(day,key)
);
"""


def entries(store):
    curated=json.loads(CATALOG.read_text())
    with closing(store.connect()) as db:
        db.executescript(SCHEMA)
        for entry in curated:
            row=db.execute("SELECT stamp,state FROM visitor_source_checks WHERE key=? AND state!='CHECKING' ORDER BY day DESC LIMIT 1",
                           (entry["key"],)).fetchone()
            if row:
                entry["watch"]={"at":datetime.fromtimestamp(row[0],UTC).isoformat(),"state":row[1]}
    return curated


async def nightly(store,body,signature):
    if body.kind!="nightly" or abs(time.time()-body.timestamp)>300 or not hmac.compare_digest(
            watch.signature_for("catalog",body,"visitor-watch"),signature):
        raise watch.InvalidSignature()
    day=(int(time.time())+3600)//86400
    results=[]
    for entry in entries(store):
        started = int(time.time())
        with closing(store.connect()) as db,db:
            inserted = db.execute(
                """INSERT INTO visitor_source_checks VALUES(?,?,?,'CHECKING')
                   ON CONFLICT(day,key) DO UPDATE SET stamp=excluded.stamp
                   WHERE state='CHECKING' AND stamp < excluded.stamp - 60""",
                (day, entry["key"], started),
            )
        if not inserted.rowcount:
            continue
        try:
            snap=await fetch.fetch(allowed_url(entry["source"]),[])
            _,digest=inspect(snap)
            state="Source unchanged" if digest==entry["snapshot"] else "Source changed · needs review"
        except (ValueError,OSError,TimeoutError):
            state="Could not check source"
        with closing(store.connect()) as db,db:
            db.execute("UPDATE visitor_source_checks SET stamp=?,state=? WHERE day=? AND key=? AND stamp=? AND state='CHECKING'",
                       (int(time.time()),state,day,entry["key"],started))
        results.append({"key":entry["key"],"state":state})
    return {"watch_id":"catalog","kind":body.kind,"event_id":body.event_id,"checks":results}


def classify(receipt,rookie,connection,mentor, *, deadline=None):
    """Send an operator-approved public rehearsal's failure metadata to the typed classifier."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",connection):
        raise ValueError("Invalid Jev connection")
    failures=[{key:arm.get(key) for key in ("label","exit","error","missing_import")}
              for arm in receipt.get("attempts",[]) if arm.get("label") in {"FAILED","OUTPUT MISMATCH","BLOCKED"}]
    if not failures:
        return None
    question={"fault":jev.QUESTIONS["fault"]}
    body={"state":{"attempts":failures,"final_label":receipt["label"],"system":"Linux","network":"PyPI wheels only"},
          "questions":question,"model":jev.MODEL}
    until=min(time.time()+25,deadline if deadline is not None else float("inf"))
    with visitor_fly.grant(rookie,connection,mentor,until,endpoint="/v1/systemone"):
        raw=visitor_fly.call(rookie,["exec","-o",rookie.org,"-s",mentor,"--stdin","--no-port-forward","--",
                 "curl","--silent","--fail","--noproxy","*","--max-time","15","--max-filesize","32768",
                 "-H","Content-Type: application/json","--data-binary","@-",
                 jev.GATEWAY+"/"+connection+"/v1/systemone"],until,json.dumps(body))
    model,answers,_=jev.parse_reply(raw.encode(),question)
    answer=answers["fault"]
    choice=answer["choice"]
    if answer["confidence"]<.7:
        category="Uncertain"
    elif choice.startswith("DOCS_"):
        category="Documentation"
    else:
        category={"ENVIRONMENT_MISMATCH":"Environment","UPSTREAM_OR_NETWORK":"Upstream or network",
                  "MISSING_AUTH":"Credentials","POLICY_BLOCK":"Execution policy"}.get(choice,"Uncertain")
    return {"model":model,"category":category,"confidence":answer["confidence"]}
