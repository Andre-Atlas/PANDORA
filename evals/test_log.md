# Registro das rodadas no conjunto de teste (golden.v1)

O teste tem no máximo 3 rodadas: baseline, pós-treino e final. Cada rodada é registrada aqui antes de ser usada.

| # | Data | Execução | Configuração | Citação | Abstenção | Acerto de número | p95 | Observação |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-11-09 | `evals/runs/2026-11-09-llm-qwen25-14b-k3-portao-golden-teste` | qwen2.5:14b, top-3, portão 0,02, 350 tokens | 96,0% | 70% | 0,60 | 14,4 s | versão base; golden validado só automaticamente |

**Nota sobre a rodada 1 (2026-11-09).** Depois da rodada, o acerto de número foi investigado. Um defeito do normalizador (`600,00` ≠ `600`) foi corrigido com teste unitário. Valor corrigido do acerto de número: 0,70 (original: 0,60), registrado em `metrica_numero_corrigida.json`. As demais métricas não mudam, porque o normalizador só afeta números. Nenhum item foi reavaliado com o LLM.

**Item visto fora de rodada (01/12/2026).** Durante o desenvolvimento da homologação, o item `g-157` (súmula inexistente) passou a ser lido: o texto fixo sobre penhora de salário respondia a ele, quando o esperado é a recusa. A correção (decisão numerada que o acervo não tem recebe a recusa) foi escrita sabendo desse item. Nas próximas rodadas, informar o resultado com e sem ele.

**Uso do teste fora de rodada (01/12/2026).** A ampliação do acervo passou pelo portão de reindexação, que mede a recuperação no `golden.v1`. O portão bloqueou duas vezes (`evals/runs/2026-12-01-reindexacao` e `-reindexacao-2`). Para decidir o corte das fontes novas, foram olhados os agregados e a contagem por fonte esperada, sem ler o texto das perguntas. Como a escolha do acervo usou essa medida, a recuperação no `golden.v1` deixa de ser uma estimativa independente para esta mudança; informar também o resultado no `dev.v1`.

**Rodadas restantes:** 2 (após a revisão humana do golden) e 3 (final).
