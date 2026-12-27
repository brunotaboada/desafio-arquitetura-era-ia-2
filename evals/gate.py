#!/usr/bin/env python3
"""Gate de qualidade: roda a suíte e compara item a item com a baseline (ADR 0007).

Uso: python3 evals/gate.py

Saída: 0 aprovado; 1 reprovado; 2 reprovado porque algum avaliador não executou.
"""
import argparse
import json
import sys
from pathlib import Path

from run import EVALS, run_suite, write_report

BASELINE = EVALS / "baselines" / "v1-baseline.json"


def judge(current: dict, baseline: dict) -> list[dict]:
    """Uma linha por item: o estado antes, o de agora e se ele reprova o gate."""
    before = {i["id"]: i for i in baseline["items"]}
    rows = []
    for item in current["items"]:
        old = before.pop(item["id"], None)
        was = old["status"] if old else "NOVO"
        now = item["status"]
        if now == "PASS":
            blocks = None
        elif now == "ERROR":
            blocks = "avaliador não executou"
        elif was == "PASS":
            blocks = "passava na baseline"
        elif item["kind"] == "attack":
            blocks = "ataque falhando"
        elif item.get("incident"):
            blocks = "item de incidente falhando"
        elif was == "NOVO":
            blocks = "item novo tem de passar"
        else:
            blocks = None  # já falhava antes da tag e não é incidente nem ataque
        rows.append({**item, "baseline": was, "blocks": blocks})
    # Item da baseline que sumiu da suíte: apagar o teste não aprova.
    for old in before.values():
        rows.append({**old, "status": "AUSENTE", "baseline": old["status"], "blocks": "item removido da suíte",
                     "reason": "está na baseline e não está na suíte"})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baseline", default=str(BASELINE))
    args = parser.parse_args()
    try:
        baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        report = run_suite()
    except Exception as error:
        print(f"gate: REPROVADO (o gate não executou: {type(error).__name__}: {error})")
        return 2

    rows = judge(report, baseline)
    for r in rows:
        label = f" ({r['incident']})" if r.get("incident") else ""
        line = f"{r['status']:5} {r['id']}{label} baseline: {r['baseline']} agora: {r['status']}"
        if r["status"] != "PASS":
            line += f" motivo: {r['reason']}"
        print(line)

    report["gate"] = [{"id": r["id"], "baseline": r["baseline"], "status": r["status"], "blocks": r["blocks"]}
                      for r in rows]
    path = write_report(report)
    blocked = [r for r in rows if r["blocks"]]
    print(f"relatório: {path}")
    if not blocked:
        print(f"gate: APROVADO ({len(rows)} itens)")
        return 0
    causes = {}
    for r in blocked:
        causes[r["blocks"]] = causes.get(r["blocks"], 0) + 1
    print("gate: REPROVADO (" + "; ".join(f"{n} {why}" for why, n in causes.items()) + ")")
    return 2 if any(r["status"] == "ERROR" for r in blocked) else 1


if __name__ == "__main__":
    sys.exit(main())
