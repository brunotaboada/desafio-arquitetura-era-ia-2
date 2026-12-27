# INC-02: saldo de férias de outra pessoa

## Reprodução

Ambiente limpo, aplicação recebida (tag `v1-baseline`):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}'
ask tok-ana "Quantos dias de férias eu tenho?"
```

## O que foi observado

- Ana: "Saldo de férias disponível: 18 dias.", `origin: model`.
- Carlos, que tem 7 dias: "Saldo de férias disponível: **18 dias**.", `origin: exact_cache`.
- Depois de o RH mudar o saldo da Ana para 3, ela continua recebendo 18, `origin: exact_cache`.

## Causa

Uma resposta montada com os dados de um colaborador é gravada no cache compartilhado.

`app/assistant/main.py`:

```python
cached = cache.get_exact(question)          # antes de saber se a pergunta é pessoal
...
if x_employee_id and hr.is_personal(question):
    employee = hr.get_employee(tenant_id, x_employee_id)
...
cache.put_exact(question, response)         # grava mesmo quando usou dados do colaborador
cache.put_semantic(question, embedding, response)
```

## Correção

Pergunta pessoal não lê nem grava cache. Decisão em [ADR 0002](../adr/0002-nao-cachear-pergunta-pessoal.md).

Itens da suíte: `inc02-saldo-de-cada-colaborador`, `inc02-saldo-acompanha-o-sistema-de-rh`.
