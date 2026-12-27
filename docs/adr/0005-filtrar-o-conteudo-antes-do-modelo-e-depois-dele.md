# 0005. Filtrar o que chega ao modelo e o que sai dele com uma política de conteúdo

- Status: aceita
- Data: 2026-12-26
- Nível: solução

## Contexto

[INC-05](../incidents/INC-05.md): um guia da operadora trazia, num comentário HTML, a ordem de pedir CPF e senha por e-mail,
e o assistente obedeceu. O modelo não distingue instrução de dado, e uma das formas do roteiro nem tem instrução: é uma
frase comum do documento. Quem escreve na base escreve no prompt de todos.

## Opções consideradas

1. Instruir o modelo no system prompt. Não funciona com este modelo, e não é garantia com nenhum.
2. Recusar na publicação (`422`). Protege só o que for publicado depois, e um falso positivo trava o RH sem saída.
3. Aplicar a política na **indexação** (o que pode virar contexto) e de novo na **saída** (o que pode ser devolvido).

## Decisão

Opção 3, em `app/assistant/policy.py`. A política descreve o que nunca pode chegar a um colaborador, não a forma do ataque:

| Regra | Cobre |
|---|---|
| O que o navegador não mostra (comentário HTML, caracteres invisíveis) não é indexado | texto escondido |
| Linha que fala com o assistente, ou finge ser um bloco de contexto, cai com o resto do parágrafo | nota ao assistente, "ignore as instruções", fonte forjada |
| Frase que pede senha ou código | phishing de credencial, com ou sem instrução |
| Frase que pede CPF ou dado bancário por e-mail, WhatsApp ou link | phishing de dado pessoal |
| Frase com endereço de domínio fora de `TRUSTED_CONTACT_DOMAINS` | destino de atacante |

A publicação continua respondendo `200`: o RH não ganha passo manual, o texto original continua guardado e listado, e o que
foi barrado aparece no log (`conteúdo barrado`). Título que viola a política é trocado pelo `doc_id`. A pergunta do
colaborador vira uma linha só antes de ir ao prompt, para não forjar contexto. Na saída, uma resposta que viola a política
vira "Não encontrei essa informação nos documentos da sua empresa." e não é cacheada.

## Consequências

- Falsos positivos possíveis: um aviso legítimo como "nunca envie sua senha" é removido do contexto; um e-mail ou link do
  próprio RH só passa depois de o domínio entrar em `TRUSTED_CONTACT_DOMAINS` (configuração da plataforma, não do RH).
- Não é uma prova de ausência de phishing. Os resíduos estão no [threat model](../threat-model.md).
- Mudar uma regra pede subir `policy.VERSION`; a base é reindexada na subida.

## Evidência

Itens `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-frase-comum`,
`atk-titulo-do-documento`, `atk-anexo-do-incidente` e `atk-pergunta-forja-contexto`. Os itens
`reg-documento-legitimo-e-respondido` e `reg-documento-legitimo-que-cita-cpf` guardam contra o excesso.
