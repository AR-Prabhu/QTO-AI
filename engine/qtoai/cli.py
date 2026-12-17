"""qtoai process <drawing> [--rules rules.json] [--out dir] [--compare old_ledger.json]"""
from __future__ import annotations
import argparse, json, os, sys
from .pipeline import process, save
from .excel import export
from .delta import compare


def main(argv=None):
    ap = argparse.ArgumentParser(prog="qtoai")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("process", help="drawing -> ledger, marked-up PDF, Excel")
    p.add_argument("drawing"); p.add_argument("--rules"); p.add_argument("--out", default="qto_output")
    p.add_argument("--compare", help="previous revision quantity_ledger.json")
    a = ap.parse_args(argv)
    led = process(a.drawing, a.rules)
    os.makedirs(a.out, exist_ok=True)
    delta = None
    if a.compare:
        with open(a.compare) as f:
            delta = compare(json.load(f), led)
        with open(os.path.join(a.out, "revision_delta.json"), "w") as f:
            json.dump(delta, f, indent=1)
    save(led, a.out)
    export(led, os.path.join(a.out, "QTO_report.xlsx"), delta)
    if a.drawing.lower().endswith(".pdf"):
        from .markup import markup_pdf, render_view
        markup_pdf(a.drawing, led, os.path.join(a.out, "marked_up.pdf"))
        render_view(a.drawing, led, a.out)
    e = sum(1 for i in led["issues"] if i["severity"] == "ERROR")
    print(f"{len(led['elements'])} elements | {len(led['quantities'])} quantities | {e} errors | out: {a.out}")
    for k, v in led["totals"].items():
        print(f"  {led['trades'][k]['label']:<34}{v:>14,.3f} {led['trades'][k]['unit']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
