# 0007. Fazer o gate comparar item a item com a baseline e tratar erro como reprovação

- Status: aceita
- Data: 2026-12-26
- Nível: solução

## Contexto

Os seis incidentes responderam `200`. Uma nota média esconderia um item crítico que quebrou enquanto outros melhoraram, e
um avaliador que não roda não pode contar como aprovado.

## Opções consideradas

1. Limiar sobre a taxa de aprovação.
2. Exigir 100% sempre, sem baseline. Não diz o que piorou.
3. Comparação pareada com `evals/baselines/v1-baseline.json`, gravada na tag `v1-baseline`.

## Decisão

Opção 3. O gate reprova quando: um item que passava falha; um item de incidente ou um ataque falha, mesmo que já falhasse;
um item novo falha; um item da baseline some da suíte; ou um avaliador não executa. Só passa sem reprovar o item comum que
já falhava na baseline. Saída 0 aprova, 1 reprova, 2 reprova por avaliador que não executou. A baseline não é regenerada.
Os avaliadores são código, sem juízo semântico.

## Consequências

- Todo incidente novo entra como item e passa a ser exigido.
- A suíte precisa de ambiente recém-subido e roda em sequência, porque o estado dos caches faz parte do que ela mede.

## Evidência

[`evals/gate.py`](../../evals/gate.py), [workflow](../../.github/workflows/gate.yml) e os dois links de execução no README.
