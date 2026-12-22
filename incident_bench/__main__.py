"""python -m incident_bench {bench,inject,revert,report,list}"""

import argparse

from . import runner, score
from .agent import ChatClient
from .faults import CATALOGUE
from .kube import ROOT, Kube


def main():
    p = argparse.ArgumentParser(prog="incident_bench")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("bench", help="run incidents and append raw results to a JSONL file")
    b.add_argument("--out", required=True)
    b.add_argument("--diagnosers", nargs="+", choices=["rules", "llm"], default=["rules"])
    b.add_argument("--trials", type=int, default=3)
    b.add_argument("--faults", nargs="+", choices=CATALOGUE, default=list(CATALOGUE))
    b.add_argument("--budget-minutes", type=float, default=120)
    b.add_argument("--skip-revert-check", action="store_true")

    for name, text in [("inject", "break a fresh shop yourself and practise (docs/LEARN.md)"),
                       ("revert", "undo an injected fault")]:
        s = sub.add_parser(name, help=text)
        s.add_argument("fault", choices=CATALOGUE)
        s.add_argument("--variant", type=int, default=0)

    r = sub.add_parser("report", help="print the results tables")
    r.add_argument("files", nargs="+")
    r.add_argument("--readme", action="store_true", help="also write them into README.md")
    sub.add_parser("list", help="list every fault variant with its ground truth")

    a = p.parse_args()
    if a.cmd == "bench":
        runner.bench(a.out, a.diagnosers, ChatClient(), a.trials, a.faults, a.budget_minutes,
                     not a.skip_revert_check)
    elif a.cmd == "inject":
        runner.fresh_shop(Kube())
        runner.inject(Kube(), CATALOGUE[a.fault][a.variant])
        print("The shop is broken. Good luck: kubectl -n shop get pods")
    elif a.cmd == "revert":
        runner.revert(Kube(), CATALOGUE[a.fault][a.variant])
        print("Healthy again.")
    elif a.cmd == "report":
        text = score.report(a.files)
        print(text)
        if a.readme:
            score.update_readme(ROOT / "README.md", text)
    else:
        for name, variants in CATALOGUE.items():
            for i, f in enumerate(variants):
                print(f"{name:18}{i}  {f.resource}")


if __name__ == "__main__":
    main()
