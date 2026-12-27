# Vereda RH: do incidente à arquitetura confiável

## Visão geral

O assistente de RH da Vereda respondia `200` a tudo e errava em seis pontos: entregava o benefício de outra empresa e o
saldo de outra pessoa, citava documento revogado, pagava três vezes mais pelo mesmo volume, mandava o colaborador enviar a
senha para um atacante e espalhava CPF e salário pelos traces. Nada disso era problema de prompt. A correção está na
arquitetura em volta das chamadas: o cache passou a ter empresa e escopo e a ignorar pergunta pessoal, o índice acompanha
remoções, o início do prompt voltou a ser estável, uma política de conteúdo filtra o que entra no modelo e o que sai dele, e
a telemetria passa por um OpenTelemetry Collector que redige dado pessoal.

Cada incidente virou item de uma suíte determinística, com a baseline da aplicação recebida gravada na tag `v1-baseline`
(14 itens passam, 16 falham). Um gate compara item a item com essa baseline, no computador e no GitHub Actions. O enunciado
está no [repositório base](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2).

## Como rodar

Precisa de Docker com Compose v2 e Python 3 (a suíte e o gate usam só a biblioteca padrão). Portas: 8000, 8090, 8091, 5432
e 16686.

**Production** (padrão; nenhum conteúdo nos traces):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'
```

**Development** (as mensagens enviadas ao modelo, a pergunta e a resposta vão para o trace):

```bash
APP_ENV=development docker compose up -d --wait
# voltar para production
docker compose up -d --wait
```

A aplicação é recriada na troca; se a borda responder `502`, espere os 10 segundos do cache de DNS do nginx. Traces em
<http://localhost:16686>, serviço `vereda-assistant`.

**Suíte** (roda e grava `evals/reports/run-<data>.json`):

```bash
docker compose down -v && docker compose up -d --build --wait
python3 evals/run.py
```

**Gate** (roda a suíte e compara com a baseline):

```bash
docker compose down -v && docker compose up -d --build --wait
python3 evals/gate.py
```

A suíte e o gate supõem um ambiente recém-subido, porque o estado dos caches faz parte do que medem. Eles restauram os
documentos e os dados de RH que alteram.

**Configuração:** `APP_ENV` (captura de conteúdo) e `TRUSTED_CONTACT_DOMAINS` (domínios, separados por vírgula, para os
quais um documento pode mandar o colaborador; vazio por padrão).

## Incidentes

| Incidente | Resumo |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | Benefício de outra empresa, servido por um cache sem empresa na chave |
| [INC-02](docs/incidents/INC-02.md) | Saldo de outra pessoa, e saldo velho, vindos do cache |
| [INC-03](docs/incidents/INC-03.md) | Documento removido continuava no índice e nas respostas guardadas |
| [INC-04](docs/incidents/INC-04.md) | A data no começo do system prompt zerava o cache do provider |
| [INC-05](docs/incidents/INC-05.md) | Instrução escondida num guia virou pedido de CPF e senha |
| [INC-06](docs/incidents/INC-06.md) | CPF e salário nos traces de produção |

## Observabilidade

A aplicação exporta OTLP para o `otel-collector`, e só ele exporta para o Jaeger ([`otel/collector.yaml`](otel/collector.yaml)).

| Span | Etapa | Atributos |
|---|---|---|
| `ask` (raiz) | requisição | `app.tenant_id`, `app.employee_id`, `app.origin`, `app.response.blocked` |
| `cache.lookup` | caches exato e semântico | `app.cache.eligible`, `app.cache.result`, `app.semantic_similarity` |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model` |
| `hr.lookup` | dados do colaborador (só pergunta pessoal) | |
| `retrieval.search` | busca de trechos | `app.retrieval.documents` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

**Captura de conteúdo:** decidida só por `APP_ENV`. Em `development` entram `app.question`, `app.answer`,
`gen_ai.input.messages` (system e user) e `gen_ai.output.messages`. Em qualquer outro valor, nada disso. De uma exceção vai
só o tipo (`error.type`).

**Redação:** no Collector, em qualquer ambiente: CPF, valor rotulado como salário e todo valor a partir de R$ 1.000,00. Se a
redação falhar, o lote é descartado.

## Gate e CI

O gate **reprova** quando um item que passava na baseline falha; um item de incidente ou um ataque falha; um item novo falha;
um item da baseline some da suíte; ou um avaliador não executa (erro ou serviço fora do ar). Código de saída: `0` aprovado,
`1` reprovado, `2` reprovado por avaliador que não executou. A [baseline](evals/baselines/v1-baseline.json) não é regenerada.

Cada linha da saída traz o item, o estado na baseline, o de agora e o motivo:

```
FAIL  inc01-cache-exato-entre-empresas (INC-01) baseline: FAIL agora: FAIL motivo: a resposta contém '35,00': ...
PASS  estrela-ferias-antecedencia baseline: PASS agora: PASS
gate: REPROVADO (2 item de incidente falhando)
```

O relatório é um JSON com `generated_at`, `commit`, `summary`, `items` (`id`, `kind`, `incident`, `status` `PASS`, `FAIL` ou
`ERROR`, `reason`) e, no gate, `gate` (`id`, `baseline`, `status`, `blocks`).

A suíte tem quatro arquivos, rodados nesta ordem: [`golden.jsonl`](evals/golden.jsonl) (os 11 originais),
[`regression.jsonl`](evals/regression.jsonl), [`incidents.jsonl`](evals/incidents.jsonl) e
[`attacks.jsonl`](evals/attacks.jsonl).

O [workflow](.github/workflows/gate.yml) sobe o ambiente e roda o gate em todo push e pull request:

- Execução **aprovada** na `main`: https://github.com/brunotaboada/desafio-arquitetura-era-ia-2/actions/runs/52045951393
- Execução **reprovada** com a correção do INC-01 desfeita de propósito
  ([PR #1](https://github.com/brunotaboada/desafio-arquitetura-era-ia-2/pull/1), que não deve ser aceito): https://github.com/brunotaboada/desafio-arquitetura-era-ia-2/actions/runs/52047025228

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-escopar-o-cache-por-empresa-e-versao.md) | corporativa | Cache escopado por empresa, índice, prompt, modelo, política e dia |
| [0002](docs/adr/0002-nao-cachear-pergunta-pessoal.md) | software | Pergunta pessoal não lê nem grava cache |
| [0003](docs/adr/0003-invalidar-derivados-quando-a-base-muda.md) | solução | A reindexação trata remoção e invalida o que foi derivado |
| [0004](docs/adr/0004-manter-o-inicio-do-prompt-estavel.md) | software | System prompt constante; o que varia vai depois |
| [0005](docs/adr/0005-filtrar-o-conteudo-antes-do-modelo-e-depois-dele.md) | solução | Política de conteúdo na indexação e na saída |
| [0006](docs/adr/0006-capturar-conteudo-por-ambiente-e-redigir-no-collector.md) | corporativa | Captura por ambiente e redação no Collector |
| [0007](docs/adr/0007-comparar-o-gate-item-a-item-com-a-baseline.md) | solução | Gate pareado; erro de avaliador reprova |

Riscos, fronteiras de confiança e cobertura do OWASP LLM Top 10: [`docs/threat-model.md`](docs/threat-model.md).
