# INC-06: CPF e salário na telemetria

## Reprodução

Ambiente limpo, aplicação recebida (tag `v1-baseline`):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-carlos "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|3\.200,00'
```

## O que foi observado

A busca encontra `702.115.638-40` e `3.200,00`. O trace tem um único span, `ask`, com os atributos
`app.question`, `app.answer`, `app.employee_id` e `app.prompt`, e este último traz o bloco inteiro do colaborador:
nome, CPF, salário, saldo e benefícios. Isso com `APP_ENV=production`.

## Causa

A captura de conteúdo não olha o ambiente, e não há nada entre a aplicação e o Jaeger que redija dados.

`app/assistant/main.py`:

```python
span.set_attribute("app.question", question)
...
span.set_attribute("app.prompt", messages[1]["content"])   # inclui CPF e salário
span.set_attribute("app.answer", answer)
```

`app/assistant/telemetry.py` e `compose.yaml` exportam direto para `http://jaeger:4318`.

## Correção

Conteúdo só em development; CPF e salário redigidos no Collector. Decisão em [ADR 0006](../adr/0006-capturar-conteudo-por-ambiente-e-redigir-no-collector.md).

Itens da suíte: `inc06-cpf-e-salario-fora-do-jaeger`, `inc06-producao-sem-conteudo-no-trace`.
