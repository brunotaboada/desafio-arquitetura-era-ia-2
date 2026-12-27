"""Cache de respostas: exato (chave pela pergunta) e semântico (pgvector).

Só entra aqui resposta que vale para qualquer colaborador da empresa (ADR 0001), e
toda entrada pertence a uma empresa e a um escopo: a versão do índice, o prompt, o
modelo, a política de conteúdo e o dia. O que muda qualquer um deles não é reaproveitado.
"""
import hashlib
import re
from datetime import datetime

from psycopg.types.json import Jsonb

from . import config, db, policy
from .prompt import BRT, MANUAL


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def scope(index_version: str) -> str:
    # O modelo recebe a data atual, então uma resposta pode depender do dia.
    today = datetime.now(BRT).date().isoformat()
    return _digest(index_version, MANUAL, config.CHAT_MODEL, policy.VERSION, today)


def get_exact(tenant_id: str, scope_id: str, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (_digest(tenant_id, scope_id, normalize(question)),)).fetchone()
    return row[0] if row else None


def put_exact(tenant_id: str, scope_id: str, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, scope, question, response) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (_digest(tenant_id, scope_id, normalize(question)), tenant_id, scope_id, question, Jsonb(response)),
        )


def get_semantic(tenant_id: str, scope_id: str, embedding: list[float]) -> tuple[dict, float] | None:
    vector = db.vector_literal(embedding)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE tenant_id = %s AND scope = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (vector, tenant_id, scope_id, vector),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(tenant_id: str, scope_id: str, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO semantic_cache (tenant_id, scope, question, embedding, response) "
            "VALUES (%s, %s, %s, %s::vector, %s)",
            (tenant_id, scope_id, question, db.vector_literal(embedding), Jsonb(response)))


def purge(tenant_id: str) -> None:
    """Apaga o que foi derivado da base anterior da empresa."""
    with db.connect() as conn:
        conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
        conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))
