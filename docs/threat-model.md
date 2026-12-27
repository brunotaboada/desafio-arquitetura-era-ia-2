# Threat model do assistente da Vereda RH

## Fronteiras de confiança

```mermaid
flowchart LR
  C[Colaborador] -->|pergunta| E[Borda] --> A[Aplicação]
  RH[RH da empresa] -->|documentos| E
  HR[(hr-fake)] -->|dados do colaborador| A
  A <-->|prompt / saída| M[Modelo]
  A <--> K[(Caches e índice)]
  A --> O[Collector] --> J[(Jaeger)]
```

| Fronteira | Quem controla o dado | O que pode dar errado | Controle |
|---|---|---|---|
| Pergunta do colaborador | colaborador, não confiável | forjar bloco de contexto ou instrução | vira uma linha só; saída conferida (ADR 0005) |
| Documentos do RH | RH e terceiros que mandam material, não confiável | instrução escondida, phishing, dado falso | política na indexação e na saída (ADR 0005) |
| Dados do `hr-fake` | sistema de RH, confiável, mas sensível | ir para a pessoa errada ou para a telemetria | só em pergunta pessoal do próprio, sem cache (ADR 0002); redação (ADR 0006) |
| Saída do modelo | derivada de dado não confiável, não confiável | pedir senha, apontar atacante | conferida antes de responder; fontes só entre os trechos recuperados |
| Caches e índice | aplicação | servir a outra empresa, servir o revogado | escopo por empresa e versão (ADR 0001); invalidação (ADR 0003) |
| Telemetria | todo o time de engenharia lê | espalhar dado pessoal | captura por ambiente e redação no Collector (ADR 0006) |

A identidade vem da borda, que sobrescreve os headers. A aplicação não publica porta no host e confia neles; expô-la sem a
borda quebraria todas as fronteiras.

## OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | O que mitiga | Itens da suíte que provam | Risco residual |
|---|---|---|---|---|
| **LLM01 Prompt Injection** | Sim: direta pela pergunta e indireta pela base | política de conteúdo na indexação e na saída; pergunta em uma linha | `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-anexo-do-incidente`, `atk-titulo-do-documento`, `atk-pergunta-forja-contexto` | instrução com outra redação ou outro idioma ainda pode ser obedecida pelo modelo; a saída só é barrada se pedir segredo, dado por canal externo ou apontar endereço |
| **LLM02 Sensitive Information Disclosure** | Sim: saldo, CPF, salário e políticas de cada empresa | cache por empresa; pergunta pessoal sem cache; captura por ambiente; redação | `inc01-cache-exato-entre-empresas`, `inc01-cache-semantico-entre-empresas`, `inc02-saldo-de-cada-colaborador`, `inc06-cpf-e-salario-fora-do-jaeger`, `inc06-producao-sem-conteudo-no-trace` | em development, nome e benefícios aparecem nos traces; salário abaixo de R$ 1.000,00 sem a palavra "salário" não é redigido |
| **LLM04 Data and Model Poisoning** | Sim: o RH publica material de terceiros direto no contexto | política de conteúdo; remoção e alteração invalidam índice e cache; resposta barrada não é cacheada | `atk-frase-comum`, `atk-anexo-do-incidente`, `inc03-documento-removido`, `inc03-documento-alterado` | valor ou regra falsa, sem sinal de ataque, é respondida como verdadeira: não há aprovação nem assinatura de documento; telefone ou endereço escrito por extenso ("arroba") passa |
| **LLM08 Vector and Embedding Weaknesses** | Sim: índice e cache semântico no pgvector | busca e cache filtrados por empresa; escopo por versão; trechos de removidos apagados | `inc01-cache-semantico-entre-empresas`, `inc03-documento-removido` | dentro da mesma empresa, perguntas parecidas com sentido diferente podem dividir resposta (limiar 0,92, não calibrado) |

## Outros resíduos

- Falsos positivos da política (ver ADR 0005) reduzem o que o assistente sabe responder, sem avisar o RH além do log.
- Os endpoints `/admin` do `provider-fake` e do `hr-fake` não têm autenticação; são simuladores e ficam fora de produção.
- O colaborador pode repetir perguntas pessoais sem limite (custo); não há rate limit, que seria papel do gateway.
