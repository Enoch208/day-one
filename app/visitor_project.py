"""Resolve the project's initial install independently of any repair proposal."""
import re
import time
from urllib.parse import urlsplit

import httpx

from app.docs_ingestion.fetch import ReviewError, canonical_url
from app.visitor_plan import PACKAGE, parse_block, allowed_url


def metadata(name, until):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}",name):
        return {}
    try:
        with httpx.Client(trust_env=False,timeout=max(.05,min(4,until-time.time()))) as client:
            with client.stream("GET","https://pypi.org/pypi/"+name+"/json",headers={"Accept-Encoding":"identity"}) as response:
                if response.status_code!=200:
                    return {}
                raw=bytearray()
                for chunk in response.iter_bytes(16384):
                    if len(raw)+len(chunk)>4_000_000 or time.time()>=until:
                        return {}
                    raw.extend(chunk)
        import json
        return json.loads(raw)
    except (ValueError,httpx.HTTPError):
        return {}


def documentation_url(value, hosts):
    url=canonical_url(value)
    host=urlsplit(url).hostname
    if host.startswith("docs.") and host not in hosts and host!="docs.python.org":
        name=host.split(".")[1]
        info=metadata(name,time.time()+5).get("info",{})
        if any(urlsplit(link).scheme=="https" and urlsplit(link).hostname==host
               for link in (info.get("project_urls") or {}).values() if isinstance(link,str)):
            hosts=(*hosts,host)
    return allowed_url(url,hosts),hosts


def baseline(url,blocks):
    parsed=urlsplit(url)
    host=parsed.hostname
    if host=="docs.python.org":
        return {"packages":[],"source":"Python standard library","extras":[]}
    for block in blocks:
        try:
            _,requirements=parse_block(block)
        except ReviewError:
            continue
        if requirements:
            name=re.split(r"[=\[]",requirements[0],1)[0]
            extra=metadata(name,time.time()+4).get("info",{}).get("provides_extra") or []
            return {"packages":list(requirements),"source":"Install command on the reviewed page","extras":extra}
    parts=parsed.path.strip("/").split("/")
    if host=="github.com":
        name=parts[1] if len(parts)>1 else ""
    elif host=="pypi.org":
        name=parts[1] if len(parts)>1 and parts[0]=="project" else ""
    elif host.startswith("docs."):
        name=host.split(".")[1]
    else:
        name=host.split(".")[0]
    data=metadata(name,time.time()+5).get("info",{})
    links=[urlsplit(link) for link in (data.get("project_urls") or {}).values() if isinstance(link,str)]
    def related(link):
        if link.scheme!="https" or link.hostname!=host:
            return False
        return host!="github.com" or link.path.strip("/").lower().split("/")[:2]==[x.lower() for x in parts[:2]]
    project=data.get("name","")
    if not PACKAGE.fullmatch(project) or not (host=="pypi.org" or any(map(related,links))):
        raise ReviewError("Could not confirm this library’s PyPI project or a documented install line")
    extras=[v for v in data.get("provides_extra") or [] if re.fullmatch(r"[A-Za-z0-9_-]{1,64}",v)]
    return {"packages":[project],"source":"PyPI project linked to this documentation","extras":extras}
