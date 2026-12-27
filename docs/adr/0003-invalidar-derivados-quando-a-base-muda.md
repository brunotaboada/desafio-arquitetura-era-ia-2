# 0003. Tratar índice e caches como derivados e invalidá-los quando a base muda

- Status: aceita
- Data: 2026-12-26
- Nível: solução

## Contexto

[INC-03](../incidents/INC-03.md): o `auxilio-academia` foi removido e continuou sendo citado, por dois motivos: a
reindexação só percorria os documentos existentes (os trechos do removido ficavam) e nada invalidava os caches.

## Opções consideradas

1. TTL curto no cache. Limita o tempo do erro, não o elimina, e não resolve o índice.
2. Apagar do cache só as respostas que citam o documento alterado. Erra com respostas "não encontrei" e com documentos novos.
3. A reindexação leva o índice ao estado dos documentos, inclusive remoções, e invalida todo o cache da empresa quando algo
   mudou.

## Decisão

Opção 3. A reindexação apaga os trechos de documentos que não existem mais e troca os de um documento alterado numa
transação. Havendo mudança, apaga o cache daquela empresa. Além disso, a versão do índice (hash dos documentos indexados)
faz parte do escopo do ADR 0001: uma requisição que estava em voo durante a publicação grava numa versão que ninguém mais lê.
A reindexação também roda na subida, e não faz nada quando nada mudou.

## Consequências

- Publicar ou remover um documento custa o cache inteiro daquela empresa. O RH publica pouco; é aceitável.
- As outras empresas não são afetadas.

## Evidência

Itens `inc03-documento-removido` e `inc03-documento-alterado`. A resposta do `DELETE` passa a trazer `"removed"` no resumo
da reindexação. Código: `app/assistant/knowledge.py`, `reindex`.
