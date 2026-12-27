# INC-04: custo mais que triplicou, sem nenhum erro

## Reprodução

Ambiente limpo, aplicação recebida (tag `v1-baseline`):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

As duas chamadas `answer`, feitas em sequência, têm `cached_tokens: 0`:

| Chamada | input_tokens | cached_tokens | cost_usd |
|---|---|---|---|
| 1ª | 1657 | 0 | 0.0044925 |
| 2ª | 1643 | 0 | 0.0045175 |

Com o prefixo reaproveitado, cerca de 1.400 desses tokens custariam 10% do preço. A conta bate com o salto de
US$ 1,59 para US$ 5,43 por dia do relato, que começa em 12/08.

## Causa

A feature de 12/08 (`app/CHANGELOG.md`) pôs a data e a hora, com microssegundos, na **primeira linha** do system prompt.
O cache do provider é por prefixo, e o prefixo muda em toda chamada.

`app/assistant/prompt.py`:

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

## Correção

System prompt constante; a data e a hora vão na mensagem do usuário. Decisão em [ADR 0004](../adr/0004-manter-o-inicio-do-prompt-estavel.md).

Itens da suíte: `inc04-prefixo-reaproveitado-no-provider`.
