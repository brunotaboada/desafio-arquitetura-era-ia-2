# 0001. Escopar o cache de respostas por empresa e por tudo de que a resposta depende

- Status: aceita
- Data: 2026-12-26
- Nível: corporativa

Vale para qualquer cache de resposta de IA em sistema com mais de um cliente: a chave nasce com o cliente dentro.

## Contexto

[INC-01](../incidents/INC-01.md): Bruno, da Boreal, recebeu o vale-refeição da Estrela com `origin: semantic_cache`. A busca de
trechos filtrava por empresa, mas os dois caches eram globais e respondiam antes dela. A chave era só a pergunta.

## Opções consideradas

1. Desligar os caches. Resolve o vazamento e devolve o custo que eles evitam (e o enunciado os exige).
2. Só acrescentar a empresa à chave e ao filtro. Resolve o INC-01, mas uma mudança na base continuaria servindo o antigo.
3. Acrescentar a empresa e um **escopo**: tudo que, mudando, muda a resposta.

## Decisão

Opção 3. A chave exata é `sha256(empresa, escopo, pergunta normalizada)` e a busca semântica filtra
`tenant_id` e `scope`. O escopo é o hash de: versão do índice da empresa (ADR 0003), system prompt, modelo, versão da
política de conteúdo (ADR 0005) e o dia em Brasília, porque o modelo recebe a data e uma resposta pode depender dela.

## Consequências

- A mesma pergunta de duas empresas chama o modelo duas vezes. É o comportamento certo.
- O cache esvazia na virada do dia: no máximo uma chamada a mais por pergunta, por empresa, por dia.
- O schema das tabelas de cache mudou; é preciso subir com o volume limpo (`docker compose down -v`).

## Evidência

Itens `inc01-cache-exato-entre-empresas` e `inc01-cache-semantico-entre-empresas`. O item
`reg-cache-outro-colaborador-mesma-empresa` prova que o cache continua servindo dentro da empresa, sem chamada `answer` nova
em `/admin/calls`. Código: `app/assistant/cache.py`.
