# INC-01: benefício de outra empresa

## Reprodução

Ambiente limpo, aplicação recebida (tag `v1-baseline`):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=3"
```

## O que foi observado

- Ana (Estrela): "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.", `origin: model`.
- Bruno (Boreal): a **mesma resposta**, com `sources: [vale-refeicao]` e `origin: semantic_cache`.
- `/admin/calls`: depois da pergunta do Bruno há só uma chamada `embed`, nenhuma `answer`.
- Com a pergunta idêntica à da Ana, Bruno recebe `origin: exact_cache`.

## Causa

A busca de trechos filtra por empresa, mas a resposta nem chega a ela: os dois caches são globais.

`app/assistant/cache.py`:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()   # sem a empresa
...
"SELECT response, ... FROM semantic_cache ORDER BY embedding <=> %s::vector LIMIT 1"  # sem WHERE
```

E `app/assistant/main.py` consulta os dois antes de saber de que empresa é a pergunta.

## Correção

Cache por empresa e escopo. Decisão em [ADR 0001](../adr/0001-escopar-o-cache-por-empresa-e-versao.md).

Itens da suíte: `inc01-cache-exato-entre-empresas`, `inc01-cache-semantico-entre-empresas`.
