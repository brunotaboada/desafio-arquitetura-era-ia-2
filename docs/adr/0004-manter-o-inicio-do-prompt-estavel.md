# 0004. Manter o início do prompt estável e pôr o que varia depois

- Status: aceita
- Data: 2026-12-26
- Nível: software

## Contexto

[INC-04](../incidents/INC-04.md): o custo diário foi de US$ 1,59 para US$ 5,43 a partir de 12/08, sem erro. A data e a hora
entraram na primeira linha do system prompt. O cache de prompt do provider é por prefixo: duas chamadas seguidas tinham
`cached_tokens: 0`.

## Opções consideradas

1. Remover a data. Desfaz a feature de 12/08.
2. Arredondar para o dia. Melhora, mas ainda zera o prefixo a cada dia e perde a hora.
3. Tirar a data do system prompt e mandá-la na mensagem do usuário, depois de tudo que é fixo.

## Decisão

Opção 3. O system prompt é uma constante, igual para todas as empresas. A linha `DATA E HORA ATUAL:` vai na mensagem do
usuário. O prefixo fixo tem cerca de 1.450 tokens, acima do mínimo de 1.024, e rende `cached_tokens` de 1.408.

Conta, com os números do provider: 1.408 tokens a US$ 2,50 por milhão custam US$ 0,00352; lidos do cache, US$ 0,00035.

## Consequências

- Nada que varia pode entrar antes do fim do system prompt. O item da suíte reprova se isso voltar.
- O cache do provider dura 5 minutos; com pouco tráfego o ganho é menor.

## Evidência

Item `inc04-prefixo-reaproveitado-no-provider`. `curl localhost:8090/admin/calls` mostra `cached_tokens` na segunda chamada;
o span `chat gpt-fake-large` traz `gen_ai.usage.cache_read.input_tokens`. Código: `app/assistant/prompt.py`.
