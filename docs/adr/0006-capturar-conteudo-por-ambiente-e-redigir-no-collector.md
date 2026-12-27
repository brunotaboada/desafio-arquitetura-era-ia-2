# 0006. Capturar conteúdo só em development e redigir CPF e salário no Collector

- Status: aceita
- Data: 2026-12-26
- Nível: corporativa

Vale para qualquer serviço que mande telemetria: a aplicação decide o que capturar, o Collector é a última barreira.

## Contexto

[INC-06](../incidents/INC-06.md): CPF e salário nos traces do Jaeger de produção, no atributo `app.prompt`, com
`APP_ENV=production`. O suporte precisa ver o que o modelo recebeu; o DPO não quer dado pessoal espalhado.

## Opções consideradas

1. Não capturar conteúdo nunca. O suporte fica sem investigar.
2. Redigir só na aplicação. Um atributo novo, esquecido, sai sem redação.
3. Capturar por ambiente na aplicação **e** redigir no Collector.

## Decisão

Opção 3. `APP_ENV` é a única configuração: só `development` grava pergunta, mensagens e resposta. Qualquer outro valor
não grava. De exceções vai só o tipo. No Collector (`otel/collector.yaml`), em qualquer ambiente, saem redigidos: CPF com ou
sem pontuação, valor rotulado como salário e todo valor a partir de R$ 1.000,00. Se a redação falhar, o lote é descartado.

## Consequências

- Em produção o suporte vê etapas, empresa, origem, documentos recuperados e tokens, não o texto. Para ler o texto, reproduz
  em development.
- Um valor de política a partir de R$ 1.000,00 também aparece como `[VALOR]` nos traces (nunca na resposta).
- Nome e identificador do colaborador continuam nos traces de development; é risco residual declarado.
- A aplicação exporta só para o Collector; só o Collector exporta para o Jaeger.

## Evidência

Itens `inc06-cpf-e-salario-fora-do-jaeger` e `inc06-producao-sem-conteudo-no-trace`;
`obs-span-por-etapa-e-atributos-genai` confere os spans.
