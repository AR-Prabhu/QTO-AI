"""web/_engine/qtoai (shipped to the Vercel function) must be identical to engine/qtoai. Fix: bash scripts/sync_engine.sh"""
import filecmp, os
HERE = os.path.dirname(__file__)


def test_vercel_copy_matches_engine():
    a, b = os.path.join(HERE, "..", "qtoai"), os.path.join(HERE, "..", "..", "web", "_engine", "qtoai")
    names = sorted(f for f in os.listdir(a) if f.endswith(".py"))
    assert names == sorted(f for f in os.listdir(b) if f.endswith(".py"))
    _, mismatch, errors = filecmp.cmpfiles(a, b, names, shallow=False)
    assert not mismatch and not errors, mismatch
