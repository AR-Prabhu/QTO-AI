"""QTO-AI API (prototype). Filesystem job store now; PostgreSQL + object storage + queue in the production phase.

Run:  uvicorn api.main:app --reload   (from repo root, after `pip install -r api/requirements.txt`)
"""
from __future__ import annotations
import datetime as dt, json, os, re, shutil, sys, uuid, threading
from typing import Optional, Literal
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
from qtoai.pipeline import process, save          # noqa: E402
from qtoai.excel import export                     # noqa: E402
from qtoai.delta import compare                    # noqa: E402
from qtoai.project import rev_key                  # noqa: E402

DATA = os.environ.get("QTOAI_DATA", os.path.join(ROOT, "data"))
MAX_MB = int(os.environ.get("QTOAI_MAX_MB", "200"))
ALLOWED = {".pdf", ".dxf", ".dwg"}
app = FastAPI(title="QTO-AI", version="0.3.0")
_ORIG = [o for o in os.environ.get("QTOAI_CORS", "").split(",") if o]   # empty = same-origin only (private studio)
if _ORIG:
    app.add_middleware(CORSMiddleware, allow_origins=_ORIG, allow_methods=["*"], allow_headers=["*"])
_lock = threading.Lock()


def now():
    return dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def jdir(job: str) -> str:
    d = os.path.join(DATA, "jobs", job)
    if not os.path.isdir(d):
        raise HTTPException(404, "job not found")
    return d


_slock = threading.RLock()


def _read(p):
    with _slock:
        with open(p) as f:
            return json.load(f)


def _status(jid, **kw):
    """job.json read-modify-write under a lock, written atomically (tmp + replace) so readers never see half a file."""
    p = os.path.join(DATA, "jobs", jid, "job.json")
    with _slock:
        st = _read(p) if os.path.exists(p) else {}
        st.update(kw)
        tmp = p + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, p)
        return st


def _run(job: str, path: str, rules: Optional[str]):
    out = os.path.join(DATA, "jobs", job)
    try:
        _status(job, state="PROCESSING", started=now(), stages=[])

        def prog(stage, detail=""):
            st = _status(job)
            _status(job, stage=stage, stages=st.get("stages", []) + [{"stage": stage, "at": now(), "detail": detail}])
        led = process(path, rules, prog)
        prog("EXPORTING", "ledger, Excel, marked-up PDF, preview")
        d0 = led["drawings"][0] if led["drawings"] else {}
        dno = (d0.get("drawing_no") or {}).get("value") or os.path.basename(path)
        rev = str((d0.get("revision") or {}).get("value") or "")
        # revision register inside the project: previous revisions of the same drawing are superseded, delta made automatically
        proj = _status(job).get("project", "default")
        prev = [j for j in jobs() if j.get("project") == proj and j.get("drawing_no") == dno and j["job"] != job and j.get("state") == "DONE"]
        delta_from = None
        if prev:
            older = [j for j in prev if rev_key(j.get("revision", "")) <= rev_key(rev)]
            if older:
                base = max(older, key=lambda j: (rev_key(j.get("revision", "")), j.get("created", "")))
                old_led = json.load(open(os.path.join(DATA, "jobs", base["job"], "quantity_ledger.json")))
                dl = compare(old_led, led); dl["from_rev"], dl["to_rev"] = base.get("revision"), rev
                json.dump(dl, open(os.path.join(out, "revision_delta.json"), "w"), indent=1)
                delta_from = base["job"]
            for j in prev:
                if rev_key(j.get("revision", "")) <= rev_key(rev):
                    _status(j["job"], revision_status="SUPERSEDED", superseded_by=job)
        newer = [j for j in prev if rev_key(j.get("revision", "")) > rev_key(rev)]
        save(led, out)
        export(led, os.path.join(out, "QTO_report.xlsx"))
        if path.lower().endswith(".pdf"):
            from qtoai.markup import markup_pdf, render_view
            markup_pdf(path, led, os.path.join(out, "marked_up.pdf")); render_view(path, led, out)
        _status(job, state="DONE", stage="DONE", finished=now(), elements=len(led["elements"]), drawing_no=dno, revision=rev,
                text_mode=led["meta"][0].get("text_mode") if led["meta"] else None, delta_from=delta_from,
                revision_status="SUPERSEDED" if newer else "CURRENT",
                errors=sum(1 for i in led["issues"] if i["severity"] == "ERROR"))
    except Exception as ex:   # error recovery: job keeps the message, source file kept for retry
        _status(job, state="FAILED", error=str(ex), finished=now())


@app.post("/api/drawings")
async def upload(file: UploadFile = File(...), project: str = "default"):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", project):
        raise HTTPException(400, "invalid project name")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"Unsupported file type {ext}; allowed {sorted(ALLOWED)}")
    job = uuid.uuid4().hex[:12]
    d = os.path.join(DATA, "jobs", job); os.makedirs(d)
    src = os.path.join(d, "source" + ext)
    size = 0
    with open(src, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_MB * 1024 * 1024:
                shutil.rmtree(d); raise HTTPException(413, f"File larger than {MAX_MB} MB")
            f.write(chunk)
    _status(job, job=job, project=project, file=file.filename, size=size, state="QUEUED", created=now())
    rules = os.path.join(DATA, "projects", project, "rules.json")
    threading.Thread(target=_run, args=(job, src, rules if os.path.exists(rules) else None), daemon=True).start()
    return {"job": job, "state": "QUEUED"}


@app.get("/api/jobs")
def jobs():
    base = os.path.join(DATA, "jobs")
    if not os.path.isdir(base): return []
    return sorted([_read(os.path.join(base, j, "job.json")) for j in os.listdir(base)
                   if os.path.exists(os.path.join(base, j, "job.json"))], key=lambda x: x.get("created", ""), reverse=True)


@app.get("/api/projects/{project}/register")
def register(project: str):
    """Drawing register of a project + totals over CURRENT revisions only."""
    js = [j for j in jobs() if j.get("project") == project]
    totals = {}
    for j in js:
        if j.get("state") == "DONE" and j.get("revision_status") == "CURRENT":
            led = json.load(open(os.path.join(DATA, "jobs", j["job"], "quantity_ledger.json")))
            for k, v in led["totals"].items():
                totals[k] = round(totals.get(k, 0) + v, 3)
    return {"project": project, "drawings": js, "totals": totals}


@app.get("/api/jobs/{job}")
def job(job: str):
    return _read(os.path.join(jdir(job), "job.json"))


@app.get("/api/jobs/{job}/ledger")
def ledger(job: str):
    p = os.path.join(jdir(job), "quantity_ledger.json")
    if not os.path.exists(p): raise HTTPException(409, "not processed yet")
    return json.load(open(p))


@app.get("/api/jobs/{job}/files/{name}")
def files(job: str, name: str):
    if name not in {"QTO_report.xlsx", "marked_up.pdf", "page1.png", "overlay.json", "quantity_ledger.json", "revision_delta.json"}:
        raise HTTPException(404)
    p = os.path.join(jdir(job), name)
    if not os.path.exists(p): raise HTTPException(404)
    return FileResponse(p, filename=name)


class Review(BaseModel):
    target: str                       # element uid or quantity uid
    kind: Literal["element", "quantity"]
    action: Literal["verify", "approve", "reject", "reopen"]
    by: str
    comment: str = ""


NEXT = {"verify": ("QS_VERIFIED", {"QS_REVIEW", "BLOCKED", "REJECTED"}),
        "approve": ("APPROVED", {"QS_VERIFIED"}),
        "reject": ("REJECTED", {"QS_REVIEW", "QS_VERIFIED", "BLOCKED", "APPROVED"}),
        "reopen": ("QS_REVIEW", {"QS_VERIFIED", "APPROVED", "REJECTED"})}


@app.post("/api/jobs/{job}/review")
def review(job: str, r: Review):
    d = jdir(job); p = os.path.join(d, "quantity_ledger.json")
    with _lock:
        led = json.load(open(p))
        to, allowed = NEXT[r.action]
        items = led["elements"] if r.kind == "element" else led["quantities"]
        it = next((x for x in items if x["uid"] == r.target), None)
        if not it: raise HTTPException(404, "target not found")
        if it["status"] not in allowed:
            raise HTTPException(409, f"cannot {r.action} from {it['status']}")
        if it["status"] == "BLOCKED" and not r.comment.strip():
            raise HTTPException(422, "BLOCKED items need a QS resolution comment before verification")
        old = it["status"]; it["status"] = to
        if r.kind == "element":   # element decision flows to its quantities
            for q in led["quantities"]:
                if q["element_uid"] == r.target and q["status"] in allowed | {old}:
                    q["status"] = to
        ev = {"at": now(), "event": f"{r.action.upper()} {r.kind}", "by": r.by, "detail": f"{r.target}: {old} -> {to}. {r.comment}".strip()}
        led["audit"].append(ev)
        json.dump(led, open(p, "w"), indent=1)
        with open(os.path.join(d, "audit.jsonl"), "a") as f:
            f.write(json.dumps(ev) + "\n")
        export(led, os.path.join(d, "QTO_report.xlsx"))
    return {"ok": True, "status": to, "event": ev}


@app.get("/api/jobs/{job}/compare/{old}")
def delta(job: str, old: str):
    a = json.load(open(os.path.join(jdir(old), "quantity_ledger.json")))
    b = json.load(open(os.path.join(jdir(job), "quantity_ledger.json")))
    dl = compare(a, b)
    json.dump(dl, open(os.path.join(jdir(job), "revision_delta.json"), "w"), indent=1)
    return dl
