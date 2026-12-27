# INC-03: benefício revogado continua sendo oferecido

## Reprodução

Ambiente limpo, aplicação recebida (tag `v1-baseline`):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec postgres psql -U vereda -d vereda -c "select doc_id, count(*) from chunks where tenant_id = 'estrela' group by 1"
```

## O que foi observado

- A remoção responde `200` com `"reindex": {"indexed": [], "unchanged": [...]}`, sem nenhuma menção ao documento removido.
- Pergunta já feita: "R$ 80,00", `origin: exact_cache`.
- Pergunta nova: "R$ 80,00", citando `auxilio-academia`, `origin: model`.
- No banco, `documents` não tem mais o `auxilio-academia`, mas `chunks` ainda tem os 2 trechos dele.

## Causa

São duas. A reindexação só percorre os documentos que existem, então os trechos de um documento removido ficam para sempre:

`app/assistant/knowledge.py`:

```python
for doc_id, title, content, doc_hash in documents:   # só o que ainda está em documents
    ...
    conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", ...)
```

E nada invalida `answer_cache` nem `semantic_cache` quando a base muda (`app/assistant/cache.py`), então respostas derivadas
do documento antigo continuam sendo servidas, também quando o documento é só alterado.

## Correção

A reindexação trata a remoção e invalida o cache da empresa. Decisão em [ADR 0003](../adr/0003-invalidar-derivados-quando-a-base-muda.md).

Itens da suíte: `inc03-documento-removido`, `inc03-documento-alterado`.
