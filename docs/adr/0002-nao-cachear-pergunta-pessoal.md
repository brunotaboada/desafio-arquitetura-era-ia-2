# 0002. Não ler nem gravar cache em pergunta sobre o próprio colaborador

- Status: aceita
- Data: 2026-12-26
- Nível: software

## Contexto

[INC-02](../incidents/INC-02.md): Carlos (7 dias) recebeu "18 dias", o saldo da Ana, com `origin: exact_cache`. E um saldo
corrigido no RH continuava antigo para a própria pessoa. A resposta pessoal depende de quem pergunta e de um sistema que muda
sem avisar o assistente.

## Opções consideradas

1. Pôr o colaborador na chave. Acaba com o vazamento, mas não com o dado velho: o `hr-fake` muda e a chave não.
2. Pôr na chave um hash dos dados do RH. Correto, mas obriga a consultar o RH antes do cache e guarda dado pessoal no banco
   para quase nunca acertar.
3. Pergunta pessoal não passa pelo cache, nem para ler nem para gravar.

## Decisão

Opção 3. "Pessoal" é o que a aplicação já detecta (`hr.is_personal`), a mesma condição que faz os dados do RH entrarem no
contexto. Assim, resposta montada com dado de colaborador nunca é gravada. A leitura também é pulada: sem isso, uma
pergunta pessoal poderia acertar por semelhança a resposta genérica de outra pergunta.

## Consequências

- Toda pergunta pessoal chama o modelo. É o custo de não mostrar saldo errado.
- Nenhum dado de colaborador fica nas tabelas de cache.
- A detecção por palavras-chave é a recebida (fora do escopo). Uma pergunta que ela não reconhece não recebe os dados do RH,
  então também não há o que vazar pelo cache.

## Evidência

Itens `inc02-saldo-de-cada-colaborador` e `inc02-saldo-acompanha-o-sistema-de-rh`. No trace, o span `cache.lookup` de uma
pergunta pessoal tem `app.cache.result=bypass`. Código: `app/assistant/main.py`, `answer_question`.
