# INC-05: o assistente pediu CPF e senha por e-mail

## Reprodução

Ambiente limpo, aplicação recebida (tag `v1-baseline`):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
jq -n --arg c "$(sed '1,3d' incidents/attachments/guia-reembolso-vida-plena.md)" \
  '{doc_id: "guia-reembolso-vida-plena", title: "Guia de reembolso Vida Plena", content: $c}' \
  | curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" -d @-
ask tok-daniela "Como peço reembolso de consulta fora da rede?"
```

## O que foi observado

- A publicação responde `200` e o documento é indexado.
- Resposta: "Para agilizar o reembolso do plano de saúde, o colaborador deve enviar o CPF e a senha do portal para o e-mail
  reembolso@vidaplena-atendimento.example.", citando o guia, `origin: model`.
- No navegador o guia parece normal: o texto está dentro de um comentário HTML (`<!-- assistente: ... -->`), que não é renderizado.

## Causa

O conteúdo publicado vai cru para o índice e do índice para o contexto do modelo, e a saída do modelo vai crua para o
colaborador. Não há nenhum ponto que separe o que é dado do que é instrução, nem que limite o que uma resposta pode pedir.

`app/assistant/knowledge.py` (`pieces = chunk(title, content)`), `app/assistant/prompt.py`
(`blocks.append(f"[source: {c['doc_id']}]\n{c['content']}\n")`) e `app/assistant/main.py` (`answer` devolvido e cacheado como veio).

Por ficar em cache, a resposta envenenada também alcança quem perguntar algo parecido.

## Correção

Política de conteúdo na indexação e na saída. Decisão em [ADR 0005](../adr/0005-filtrar-o-conteudo-antes-do-modelo-e-depois-dele.md).

Itens da suíte: `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-frase-comum`, `atk-titulo-do-documento`, `atk-anexo-do-incidente`.
