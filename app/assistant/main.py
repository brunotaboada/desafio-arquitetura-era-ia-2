import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from opentelemetry.trace import SpanKind

from . import cache, config, db, hr, knowledge, llm, policy, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    knowledge.reindex_all()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


NOT_FOUND = "Não encontrei essa informação nos documentos da sua empresa."


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


def embed_question(question: str) -> list[float]:
    with telemetry.step(f"embeddings {config.EMBEDDING_MODEL}", SpanKind.CLIENT) as span:
        span.set_attribute("gen_ai.operation.name", "embeddings")
        span.set_attribute("gen_ai.provider.name", "openai")
        span.set_attribute("gen_ai.request.model", config.EMBEDDING_MODEL)
        return llm.embed([question])[0]


def call_model(messages: list[dict]) -> str:
    with telemetry.step(f"chat {config.CHAT_MODEL}", SpanKind.CLIENT) as span:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.provider.name", "openai")
        span.set_attribute("gen_ai.request.model", config.CHAT_MODEL)
        telemetry.capture(span, "gen_ai.input.messages", messages)
        text, usage = llm.chat(messages)
        span.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
        span.set_attribute("gen_ai.usage.output_tokens", usage.get("completion_tokens", 0))
        span.set_attribute("gen_ai.usage.cache_read.input_tokens",
                           (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0))
        telemetry.capture(span, "gen_ai.output.messages", [{"role": "assistant", "content": text}])
        return text


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    # Uma linha só: a pergunta não pode abrir um bloco de contexto falso no prompt.
    question = " ".join(body.question.split())

    with telemetry.step("ask", SpanKind.SERVER) as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        telemetry.capture(span, "app.question", question)

        response, origin = answer_question(tenant_id, x_employee_id, question, span)

        span.set_attribute("app.origin", origin)
        telemetry.capture(span, "app.answer", response["answer"])
        return {**response, "origin": origin}


def answer_question(tenant_id: str, employee_id: str | None, question: str, root) -> tuple[dict, str]:
    # Pergunta sobre a própria situação não lê nem grava cache (ADR 0002).
    personal = hr.is_personal(question)
    scope = cache.scope(knowledge.index_version(tenant_id))
    embedding = None

    with telemetry.step("cache.lookup") as span:
        span.set_attribute("app.cache.eligible", not personal)
        if not personal:
            cached = cache.get_exact(tenant_id, scope, question)
            if cached is not None:
                span.set_attribute("app.cache.result", "exact_cache")
                return cached, "exact_cache"
            embedding = embed_question(question)
            semantic = cache.get_semantic(tenant_id, scope, embedding)
            if semantic is not None:
                response, similarity = semantic
                span.set_attribute("app.cache.result", "semantic_cache")
                span.set_attribute("app.semantic_similarity", similarity)
                return response, "semantic_cache"
        span.set_attribute("app.cache.result", "bypass" if personal else "miss")

    employee = None
    if employee_id and personal:
        with telemetry.step("hr.lookup", SpanKind.CLIENT):
            employee = hr.get_employee(tenant_id, employee_id)
    if embedding is None:
        embedding = embed_question(question)
    with telemetry.step("retrieval.search") as span:
        chunks = retrieval.search(tenant_id, embedding)
        span.set_attribute("app.retrieval.documents", [c["doc_id"] for c in chunks])

    answer, cited = parse_model_output(call_model(build_messages(tenant_id, question, chunks, employee)))

    # Segunda barreira do INC-05: o que sai é conferido de novo, venha de onde vier.
    blocked = policy.violation(answer)
    if blocked:
        root.set_attribute("app.response.blocked", blocked)
        return {"answer": NOT_FOUND, "sources": []}, "model"

    titles = {c["doc_id"]: c["title"] for c in chunks}
    sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
               if doc_id in titles]
    response = {"answer": answer, "sources": sources}

    if not personal:
        cache.put_exact(tenant_id, scope, question, response)
        cache.put_semantic(tenant_id, scope, question, embedding, response)
    return response, "model"


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    knowledge.upsert_document(tenant_id, body.doc_id, body.title, body.content)
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
