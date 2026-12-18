"""QTO-AI cloud function (Vercel Python): drawing in -> ledger + overlay + Excel report out.

Nothing is stored: the drawing is written to this invocation's /tmp, processed, and deleted before the response.
Large files arrive through a temporary Vercel Blob upload (the browser deletes it right after).
Optional access key: set QTOAI_ACCESS_KEY in the Vercel project; the browser then sends it as x-qtoai-key.
"""
import base64, hmac, os, re, shutil, sys, tempfile, urllib.request
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "_engine"))
from fastapi import FastAPI, Request, UploadFile, File, HTTPException          # noqa: E402
from fastapi.responses import JSONResponse                                    # noqa: E402

app = FastAPI()
MAX = 200 * 1024 * 1024
DPI = 110


def _key_ok(req: Request) -> bool:
    want = os.environ.get("QTOAI_ACCESS_KEY", "")
    return not want or hmac.compare_digest(req.headers.get("x-qtoai-key", ""), want)


def _safe_name(n: str) -> str:
    n = os.path.basename(n or "drawing.pdf")
    n = re.sub(r"[^\w.\- ]+", "_", n)[:120]
    return n if n.lower().endswith((".pdf", ".dxf", ".dwg")) else n + ".pdf"


def _run(path: str) -> dict:
    from qtoai.pipeline import process
    from qtoai.excel import export
    led = process(path)
    xlsx = path + ".QTO_report.xlsx"
    export(led, xlsx)
    ov = None
    if path.lower().endswith(".pdf"):
        import pymupdf
        from qtoai.markup import overlay_for, plan_page
        doc = pymupdf.open(path)
        pg = min(plan_page(led), len(doc) - 1)
        r = doc[pg].rect
        ov = overlay_for(led, round(r.width * DPI / 72), round(r.height * DPI / 72), DPI, pg)
    with open(xlsx, "rb") as f:
        x = base64.b64encode(f.read()).decode()
    return {"ledger": led, "overlay": ov, "xlsx_b64": x}


@app.get("/api/qto")
def health():
    from qtoai.pipeline import ENGINE_VERSION
    return {"ok": True, "engine": ENGINE_VERSION, "key_required": bool(os.environ.get("QTOAI_ACCESS_KEY")), "stores_files": False}


@app.post("/api/qto")
async def run(req: Request, file: UploadFile | None = File(None)):
    if not _key_ok(req):
        raise HTTPException(401, "access key required")
    d = tempfile.mkdtemp(prefix="qto_")
    try:
        if file is not None:
            name = _safe_name(file.filename)
            data = await file.read()
        else:
            body = await req.json()
            url = str(body.get("url", ""))
            host = urlparse(url).hostname or ""
            if urlparse(url).scheme != "https" or not host.endswith(".blob.vercel-storage.com"):
                raise HTTPException(400, "only a Vercel Blob upload URL is accepted")
            name = _safe_name(body.get("name"))
            tok = os.environ.get("BLOB_READ_WRITE_TOKEN", "")      # private Blob store: read with the project token
            rq = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"} if tok else {})
            with urllib.request.urlopen(rq, timeout=60) as r:
                data = r.read(MAX + 1)
        if len(data) > MAX:
            raise HTTPException(413, "file larger than 200 MB")
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(data)
        return JSONResponse(_run(path))
    finally:
        shutil.rmtree(d, ignore_errors=True)
