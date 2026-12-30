"""Generate a private offline owner worksheet. Public source has no operating data."""
import argparse
import json
import os
from pathlib import Path

from pilot_payments import CATALOG, from_env

ROOT=Path(__file__).resolve().parent
STATES=("creating","open","paid_review","hold","expired")


def render(counts=None, mode="scenario"):
    if mode not in ("scenario","test","live"):
        raise ValueError("unknown report mode")
    snapshot={} if counts is None else counts
    if not all(k in STATES and type(v) is int and 0<=v<=10**9 for k,v in snapshot.items()):
        raise ValueError("only aggregate status counts allowed")
    data={"mode":mode,"counts":snapshot,"plans":CATALOG["plans"]}
    src=(ROOT/"docs"/"operator.template.html").read_text(encoding="utf-8")
    return src.replace("/*SNAPSHOT*/null",json.dumps(data).replace("<","\\u003c"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot",action="store_true",help="Include current aggregate payment counts")
    parser.add_argument("--output",default="private/Lux_Pilot_Console.html")
    args=parser.parse_args()
    out=Path(args.output).resolve()
    if out.is_relative_to(ROOT/"web"):
        parser.error("choose a location outside web/")
    if args.snapshot:
        book,_=from_env()
        page=render(book.summary(),os.environ["LUX_MODE"])
    else:
        page=render()
    out.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with os.fdopen(os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",encoding="utf-8") as f:
        f.write(page)
    print("Saved private worksheet",out.name)
