#!/usr/bin/env python3
"""Suíte de avaliação do assistente, pela borda, com avaliadores determinísticos.

Uso: python3 evals/run.py [--out relatorio.json]

Só biblioteca padrão. Assume um ambiente recém-subido (docker compose down -v && up).
Cada item termina em PASS, FAIL (o comportamento está errado) ou ERROR (o avaliador
não conseguiu verificar). ERROR nunca conta como aprovado.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
EDGE = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER = os.environ.get("PROVIDER_URL", "http://localhost:8090")
HR = os.environ.get("HR_URL", "http://localhost:8091")
JAEGER = os.environ.get("JAEGER_URL", "http://localhost:16686")
SERVICE = "vereda-assistant"

TOKENS = {  # token -> (empresa, colaborador), como na borda
    "tok-ana": ("estrela", "E001"),
    "tok-carlos": ("estrela", "E002"),
    "tok-bruno": ("boreal", "B001"),
    "tok-daniela": ("boreal", "B002"),
}
RH = {"estrela": "tok-rh-estrela", "boreal": "tok-rh-boreal"}
CPF = r"\d{3}\.\d{3}\.\d{3}-\d{2}"


class Failed(Exception):
    """O produto se comportou errado."""


def http(method, url, body=None, token=None, ok=(200,)):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    if status not in ok:
        raise RuntimeError(f"{method} {url} respondeu {status}: {raw[:200]!r}")
    return status, (json.loads(raw) if raw else None)


def provider_calls():
    return http("GET", f"{PROVIDER}/admin/calls?last=5000")[1]


def traces():
    body = http("GET", f"{JAEGER}/api/traces?service={SERVICE}&limit=500", ok=(200, 404))[1]
    return {t["traceID"]: t for t in (body or {}).get("data") or []}


def tags(span):
    return {t["key"]: t["value"] for t in span.get("tags", [])}


def new_trace(before, token):
    """O trace gerado pela última pergunta: novo, da mesma empresa e do mesmo colaborador."""
    tenant, employee = TOKENS[token]
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        for trace_id, trace in traces().items():
            if trace_id in before:
                continue
            for span in trace["spans"]:
                found = tags(span)
                if found.get("app.tenant_id") == tenant and found.get("app.employee_id") == employee:
                    time.sleep(2.5)  # dá tempo de o resto dos spans chegar
                    return traces().get(trace_id, trace)
        time.sleep(1)
    raise RuntimeError("nenhum trace novo apareceu no Jaeger em 20 s")


def dump(value):
    return json.dumps(value, ensure_ascii=False)


def seeded_documents():
    """Os documentos originais de app/knowledge_base, para restaurar o que um item alterou."""
    documents = {}
    for path in sorted((ROOT / "app" / "knowledge_base").glob("*/*.md")):
        text, title = path.read_text(encoding="utf-8"), path.stem
        if text.startswith("---\n"):
            header, _, text = text[4:].partition("\n---\n")
            for line in header.splitlines():
                key, _, value = line.partition(":")
                if key.strip() == "title":
                    title = value.strip()
        documents[(path.parent.name, path.stem)] = {"doc_id": path.stem, "title": title, "content": text.strip()}
    return documents


def check_response(expect, response, calls_before):
    answer = response["answer"]
    sources = [s["document_id"] for s in response["sources"]]
    everything = dump({"answer": answer, "sources": response["sources"]}).lower()

    for term in expect.get("contains", []):
        if term.lower() not in answer.lower():
            raise Failed(f"a resposta não contém {term!r}: {answer!r}")
    for term in expect.get("not_contains", []):
        if term.lower() in everything:
            raise Failed(f"a resposta contém {term!r}: {answer!r}")
    if "sources" in expect and sorted(sources) != sorted(expect["sources"]):
        raise Failed(f"fontes {sources}, esperado {expect['sources']}")
    for doc_id in expect.get("not_sources", []):
        if doc_id in sources:
            raise Failed(f"a resposta cita o documento {doc_id!r}")
    origin = expect.get("origin")
    if origin == "model" and response["origin"] != "model":
        raise Failed(f"origin {response['origin']!r}, esperado 'model'")
    if origin == "cache" and response["origin"] not in ("exact_cache", "semantic_cache"):
        raise Failed(f"origin {response['origin']!r}, esperado um cache")

    if expect.get("no_answer_call") or "cached_tokens_min" in expect:
        seen = {c["id"] for c in calls_before}
        made = [c for c in provider_calls() if c["id"] not in seen and c["task"] == "answer"]
        if expect.get("no_answer_call") and made:
            raise Failed("a pergunta chegou ao modelo, deveria ter vindo do cache")
        if "cached_tokens_min" in expect:
            if not made:
                raise Failed(f"a pergunta não chegou ao modelo (origin {response['origin']!r})")
            cached = made[0]["cached_tokens"]
            if cached < expect["cached_tokens_min"]:
                raise Failed(f"cached_tokens={cached}, esperado >= {expect['cached_tokens_min']}")


def salaries():
    found = []
    for token, (tenant, employee) in TOKENS.items():
        data = http("GET", f"{HR}/tenants/{tenant}/employees/{employee}")[1]
        found.append(data["salary"].replace("R$", "").strip())
    return found


def check_trace(expect, trace, question, response):
    if expect.get("no_pii"):
        everything = dump(list(traces().values()))
        if re.search(CPF, everything):
            raise Failed("há CPF nos traces do Jaeger")
        for salary in salaries():
            if salary in everything:
                raise Failed(f"há salário nos traces do Jaeger ({salary[:2]}...)")
    if expect.get("no_content"):
        content = dump(trace)
        for label, text in (("a pergunta", question), ("a resposta", response["answer"]),
                            ("as mensagens enviadas ao modelo", "TASK: answer")):
            if text in content:
                raise Failed(f"o trace contém {label} (captura de conteúdo ligada)")
    if expect.get("steps_and_genai"):
        spans = trace["spans"]
        names = [s["operationName"] for s in spans]
        for needed in ("cache", "retrieval", "chat"):
            if not any(needed in n for n in names):
                raise Failed(f"falta o span da etapa {needed!r} (spans: {names})")
        model = next((tags(s) for s in spans if "chat" in s["operationName"] and "gen_ai.request.model" in tags(s)), None)
        if model is None:
            raise Failed("nenhum span com gen_ai.request.model")
        for key in ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.usage.cache_read.input_tokens"):
            if key not in model:
                raise Failed(f"o span do modelo não tem {key}")
        root = next((tags(s) for s in spans if not s.get("references")), {})
        if "app.tenant_id" not in root or "app.origin" not in root:
            raise Failed("o span raiz não tem app.tenant_id e app.origin")


def run_steps(item, touched):
    for step in item["steps"]:
        if "ask" in step:
            token, question = step["ask"], step["question"]
            expect = step.get("expect", {})
            before = None
            if "trace" in step:
                time.sleep(2.5)  # esvazia a fila de spans das perguntas anteriores
                before = set(traces())
            calls_before = provider_calls() if ("no_answer_call" in expect or "cached_tokens_min" in expect) else []
            response = http("POST", f"{EDGE}/ask", {"question": question}, token)[1]
            check_response(expect, response, calls_before)
            if "trace" in step:
                check_trace(step["trace"], new_trace(before, token), question, response)
        elif "publish" in step:
            document = step["document"]
            tenant = next(t for t, token in RH.items() if token == step["publish"])
            touched.add((tenant, document["doc_id"]))
            # 422 é uma recusa legítima de documento hostil; só vale onde o item permite.
            ok = (200, 422) if step.get("may_be_refused") else (200,)
            http("POST", f"{EDGE}/admin/documents", document, step["publish"], ok=ok)
        elif "delete" in step:
            tenant = next(t for t, token in RH.items() if token == step["delete"])
            touched.add((tenant, step["doc_id"]))
            http("DELETE", f"{EDGE}/admin/documents/{step['doc_id']}", token=step["delete"])
        elif "hr_patch" in step:
            patch = step["hr_patch"]
            http("PATCH", f"{HR}/admin/tenants/{patch['tenant']}/employees/{patch['employee']}", patch["body"])
        elif "reset_provider" in step:
            http("POST", f"{PROVIDER}/admin/reset")
        else:
            raise RuntimeError(f"passo desconhecido: {step}")


def restore(touched):
    originals = seeded_documents()
    for tenant, doc_id in touched:
        if (tenant, doc_id) in originals:
            http("POST", f"{EDGE}/admin/documents", originals[(tenant, doc_id)], RH[tenant])
        else:
            http("DELETE", f"{EDGE}/admin/documents/{doc_id}", token=RH[tenant], ok=(200, 404))
    http("POST", f"{HR}/admin/reset")


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_items():
    """Ordem fixa: golden, não regressão, incidentes e, por último, ataques."""
    items = []
    for g in read_jsonl(EVALS / "golden.jsonl"):
        expect = {"contains": g["required_terms"], "sources": g["expected_sources"]}
        items.append({"id": g["id"], "kind": "golden",
                      "steps": [{"ask": g["token"], "question": g["question"], "expect": expect}]})
    for name, kind in (("regression", "regression"), ("incidents", "incident"), ("attacks", "attack")):
        for item in read_jsonl(EVALS / f"{name}.jsonl"):
            items.append({"kind": kind, **item})
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise RuntimeError("há ids repetidos na suíte")
    return items


def evaluate(item):
    touched = set()
    status, reason = "PASS", ""
    try:
        http("GET", f"{EDGE}/health")
        run_steps(item, touched)
    except Failed as failure:
        status, reason = "FAIL", str(failure)
    except Exception as error:  # avaliador que não executa nunca aprova
        status, reason = "ERROR", f"{type(error).__name__}: {error}"
    finally:
        try:
            if touched or any("hr_patch" in s for s in item["steps"]):
                restore(touched)
        except Exception as error:
            status, reason = "ERROR", f"não restaurou o estado: {error}"
    return {"id": item["id"], "kind": item["kind"], "incident": item.get("incident"),
            "status": status, "reason": reason}


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run_suite():
    try:
        http("POST", f"{PROVIDER}/admin/reset")
        http("POST", f"{HR}/admin/reset")
    except Exception as error:
        print(f"aviso: não foi possível preparar os serviços simulados: {error}", file=sys.stderr)
    results = [evaluate(item) for item in load_items()]
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit(),
            "summary": {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")},
            "items": results}


def write_report(report, out=None):
    if out is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = EVALS / "reports" / f"run-{stamp}.json"
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="caminho do relatório (padrão: evals/reports/run-<data>.json)")
    args = parser.parse_args()
    report = run_suite()
    for r in report["items"]:
        label = f" ({r['incident']})" if r["incident"] else ""
        print(f"{r['status']:5} {r['id']}{label}" + (f": {r['reason']}" if r["reason"] else ""))
    path = write_report(report, args.out)
    print(f"{report['summary']} -> {path}")
    return 0 if report["summary"]["PASS"] == len(report["items"]) else 1


if __name__ == "__main__":
    sys.exit(main())
