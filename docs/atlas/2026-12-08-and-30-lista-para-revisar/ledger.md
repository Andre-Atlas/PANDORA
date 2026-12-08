# Ledger — AND-30: Lista "Para revisar"

- **Classificação:** `ATLAS · feature · design+arquitetura+dados · standard → pesquisa, descoberta, plano, G1, SDD, revisão, verificação, G2 · lanes: design, arquitetura`
- **Issue Linear:** AND-30
- **Branch:** `andrealvesacioli/and-30-38-lista-para-revisar-lancamentos`

## Decisões da Descoberta (usuário)
1. **Escopo temporal:** todos os meses recentes (`GET /transacoes?para_revisar=true`), ordenados da mais recente para a mais antiga, com paginação/expansão visual.
2. **Posicionamento na UI:** cartão dedicado `"Para revisar"` logo acima de `"Alguma categoria errada?"` em `Inicio.tsx` (some quando vazio), com botão `"Confirmar <Categoria>"` em 1 toque e `<select>` para trocar categoria.
3. **Propagação retroativa:** confirmar ou corrigir um item também propaga para as demais transações já salvas de `origem = modelo` com a mesma descrição normalizada (`chave_mesma_descricao`).

## Rulings
- `Ruling: Manter o retorno de PATCH /transacoes/{id}/categoria como TransacaoSaida sem campos extras — preserva 100% de compatibilidade com o esquema OpenAPI existente e testes de contrato; a UI calcula quantos repetidos saíram pela diferença do total retornado ao atualizar a fila — custo se errado: baixo (apenas 1 GET leve já necessário para sincronizar a fila).`
- `Ruling: Excluir confianca_categoria IS NULL do filtro para_revisar — lançamentos marcados pelo detector determinístico de apostas (DetectorSpa / contrapartes) e já corrigidos pela pessoa têm confianca_categoria = None por definição, não sendo palpites incertos do LightGBM — custo se errado: zero (evita falso pedido de revisão em apostas já detectadas por regra determinística).`

## Andamento (handoff Antigravity → Claude, 08/12/2026)

**Estado:** Gate 1 aprovado. Tasks 1 a 3 implementadas e revisadas. Falta só o **Gate 2** (resumo do diff, aprovação e depois push + PR para a `develop`). Nada foi commitado em remoto.

| Task | Estado |
|---|---|
| 1 `[arch]` domínio, porta e propagação | feito |
| 2 `[core]` config, rota, OpenAPI e cliente TS | feito |
| 3 `[design]` cartão `ParaRevisar` em `Inicio` | feito |
| 4 revisões, verificação e pilha local | feito (falta Gate 2) |

**Verificação:** `apps/api` 992 passed, 7 skipped, ruff limpo; `apps/web` typecheck, lint e 358 testes Vitest verdes; `test_postgres.py` com `PANDORA_TEST_DB_URL` passou nos testes novos. Pilha local reconstruída (`pandora-api-1`, `pandora-web-1`): o cartão aparece acima de "Alguma categoria errada?" com 82 lançamentos para conferir. Print guardado fora do repo em `~/.pandora/para-revisar-inicio-and30.png`.

**Revisões das lanes aplicadas:** code-reviewer, fastapi-reviewer, architect, security-reviewer, react-reviewer, design-director, a11y-architect. Corrigido: propagação não age em descrição mascarada (`***`) ou vazia (`chave_identificavel`); gravação em lote atômica (`atualizar_em_lote`); índice parcial `transacoes_usuario_modelo` (migração 14); limiar validado em `(0, 1]` e finito; importação só aprende de correção que `ensina_regra()`; foco, `aria-label` com valor, `aria-disabled`, `color-scheme` e separação de erro do PATCH e do GET no cartão.

**Rulings tomados na execução**
- `Ruling: chave_mesma_descricao só propaga quando a chave tem texto identificável (sem "***" e não vazia) — Pix a pessoas diferentes colapsa na mesma descrição mascarada (confirmado no extrato de teste do repo) — custo se errado: correção não propaga, a pessoa confirma item a item.`
- `Ruling: atualização em lote vira operação da porta (atualizar_em_lote) numa só transação — evita estado parcial e lost update — custo se errado: baixo, o método é pequeno e coberto por teste Postgres.`
- `Ruling: importação futura só aprende de correção da pessoa fora de NUNCA_APRENDIDAS (Transacao.ensina_regra) — mantém a mesma regra da propagação — custo se errado: uma correção antiga para aposta ou golpe deixa de forçar importações novas.`

**Pendências conhecidas (não bloqueiam o Gate 2, decidir no PR)**
- `ParaRevisar` busca no máximo 200 itens (`por_pagina` da API); com mais de 200 pendentes o "Ver mais" não pagina. Hoje são 82.
- `test_credenciais_open_finance_postgres` falha no banco `pandora_teste` por e-mail fixo já existente de execução anterior (não relacionado; limpar o banco de teste).
- 16 casos em que regras novas discordam de correções da pessoa (AND-29) estão em `~/.pandora/discordancias_pessoa_and29.json`; nenhuma correção foi alterada. O dono ainda não revisou a lista.
- `PATCH /transacoes/{id}/categoria` não devolve quantos repetidos mudaram; a tela deduz pela diferença da fila.

**Próximos passos**
1. Gate 2: o dono revisa o diff e autoriza.
2. Commits sem linha de atribuição de IA, `git push` da branch `andrealvesacioli/and-30-38-lista-para-revisar-lancamentos`, PR para a `develop` citando AND-30, esperar a CI verde.
3. Marcar AND-30 como In Review; Done só depois do merge. Depois, AND-31.
