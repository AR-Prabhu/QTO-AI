import os, sys, time, tempfile
os.environ["QTOAI_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient
from api.main import app

c = TestClient(app)
S = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")


def wait(job):
    for _ in range(100):
        s = c.get(f"/api/jobs/{job}").json()
        if s["state"] in ("DONE", "FAILED"): return s
        time.sleep(0.1)


def test_upload_review_flow():
    with open(os.path.join(S, "TEST_QA_faulty_sheet.pdf"), "rb") as f:
        job = c.post("/api/drawings", files={"file": ("qa.pdf", f, "application/pdf")}).json()["job"]
    assert wait(job)["state"] == "DONE"
    led = c.get(f"/api/jobs/{job}/ledger").json()
    f2 = next(e for e in led["elements"] if e["mark"] == "F2")
    f1 = next(e for e in led["elements"] if e["mark"] == "F1")
    # cannot approve before verify
    assert c.post(f"/api/jobs/{job}/review", json={"target": f1["uid"], "kind": "element", "action": "approve", "by": "PAR"}).status_code == 409
    # blocked needs a comment
    assert c.post(f"/api/jobs/{job}/review", json={"target": f2["uid"], "kind": "element", "action": "verify", "by": "PAR"}).status_code == 422
    r = c.post(f"/api/jobs/{job}/review", json={"target": f2["uid"], "kind": "element", "action": "verify", "by": "PAR", "comment": "Schedule 3.0x2.0 confirmed by RFI-123"})
    assert r.status_code == 200 and r.json()["status"] == "QS_VERIFIED"
    assert c.post(f"/api/jobs/{job}/review", json={"target": f2["uid"], "kind": "element", "action": "approve", "by": "PAR"}).json()["status"] == "APPROVED"
    led = c.get(f"/api/jobs/{job}/ledger").json()
    assert all(q["status"] == "APPROVED" for q in led["quantities"] if q["element_uid"] == f2["uid"])
    assert len(led["audit"]) == 3
    assert c.get(f"/api/jobs/{job}/files/QTO_report.xlsx").status_code == 200
    assert c.get(f"/api/jobs/{job}/files/marked_up.pdf").status_code == 200


def test_reject_bad_type():
    r = c.post("/api/drawings", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_revision_register_and_stages():
    def up(name, project="p1"):
        with open(os.path.join(S, name), "rb") as f:
            j = c.post(f"/api/drawings?project={project}", files={"file": (name, f, "application/pdf")}).json()["job"]
        return j, wait(j)
    j0, s0 = up("TEST_866-PR-009C_foundation.pdf")
    j1, s1 = up("TEST_866-PR-009C_foundation_REV01.pdf")
    assert [x["stage"] for x in s1["stages"]] == ["READING", "INTERPRETING", "CALCULATING", "EXPORTING"]
    assert s1["revision_status"] == "CURRENT" and s1["delta_from"] == j0
    assert c.get(f"/api/jobs/{j0}").json()["revision_status"] == "SUPERSEDED"
    d = c.get(f"/api/jobs/{j1}/files/revision_delta.json").json()
    assert abs(d["trade_changes"]["CONC_F"]["delta"] - 16.335) < 1e-6
    reg = c.get("/api/projects/p1/register").json()
    assert abs(reg["totals"]["CONC_F"] - 52.335) < 1e-6      # only CURRENT revision counted
    assert c.post("/api/drawings?project=../x", files={"file": ("a.pdf", b"x", "application/pdf")}).status_code == 400
