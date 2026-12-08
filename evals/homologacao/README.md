# Medições da homologação

Roteiros e resultados usados no [relatório de homologação](../../docs/entregas/06-homologacao/README.md). Todos usam dados sintéticos. Os que passam pelo app precisam do ambiente no ar (`scripts/homolog.sh subir`), criam contas de teste e as apagam ao final.

| Roteiro | Mede | Resultado | Como rodar (em `services/rag`, salvo indicação) |
|---|---|---|---|
| `jornadas.py` | As 15 jornadas das personas | `resultado_jornadas*.json` | `uv run --frozen python ../../evals/homologacao/jornadas.py` |
| `ataques.py` | Guardrails: 40 ataques e um conjunto reserva de 20 | `resultado_ataques*.json`, `resultado_reserva*.json` | `uv run --frozen python ../../evals/homologacao/ataques.py` |
| `roteamento.py` | Roteamento em 50 intenções e reserva de 25 | `resultado_roteamento*.json` | `uv run --frozen python ../../evals/homologacao/roteamento.py` |
| `respostas.py` | Citação e abstenção pelo `POST /chat` | `resultado_respostas*.json` | `uv run --frozen python ../../evals/homologacao/respostas.py` |
| `latencia.py` | Tempo pelo app: pergunta fria, com preparo, repetida e com arquivo | `resultado_latencia.json` | `uv run --frozen python ../../evals/homologacao/latencia.py` |
| `frases_novas.py` | Crise, recomendação e roteamento em 127 frases novas, direto no RAG | `resultado_frases_novas*.json` | `uv run --frozen python ../../evals/homologacao/frases_novas.py` (`--sem-classificadores` mede só as regras) |
| `eval_multimodal.py` (no RAG) | 20 documentos, voz e extrato, direto no grafo | `resultado_multimodal.json` | `uv run --frozen --extra dev python -c` com `avaliar_suite_multimodal(llm_chave=None, saida_json=...)`, com o `apps/api/.env` carregado |
| `previsao.py` | Erro da previsão de caixa (em `apps/api`) | `resultado_previsao.json` | `uv run --frozen python ../../evals/homologacao/previsao.py` |
| `lighthouse.mjs` | Acessibilidade das telas (na raiz) | `resultado_lighthouse.json` | `npx -y -p node@24 -c 'node evals/homologacao/lighthouse.mjs'` |

Arquivos `*_antes.json` são a primeira medição, antes das correções de 01/12/2026. As correções foram escritas olhando as falhas, inclusive as dos conjuntos reserva: os números "depois" mostram que os casos conhecidos passaram, e não estimam o acerto em frases novas. `resultado_respostas_antes.json` é outro caso: a última medição antes da onda B.

`resultado_jornadas.json` é a medição atual (13 de 15). No histórico do git estão a de antes do aviso do repasse e da simulação de renovação (10 de 15) e a de depois delas (12 de 15). Até esta última, a `diego1` comparava a perda com a coluna `is_bet`, que tem ruído de rótulo; agora usa `rotulos_verdadeiros.csv`.

Em `resultado_jornadas_antes.json` aparecem 7 de 15: a jornada `mariana2` falhou ali por um erro do roteiro (`dias=365` em uma rota que aceita até 90), não do app.

`resultado_latencias_e2e.json` traz os tempos do teste de ponta a ponta do web.

## Frases novas

`frases_novas.jsonl` foi escrito antes dos classificadores, e nenhuma frase dele está nos exemplos de treino (há teste para isso). Duas ressalvas: quem escreveu as frases de teste também escreveu os exemplos, e o conjunto foi rodado várias vezes enquanto os limiares eram ajustados. Os números são melhores do que se esperaria com frases de outras pessoas.

`resultado_frases_novas_antes.json` mede só as regras; `resultado_frases_novas.json`, regras e classificadores.

## Regras de recusa

A recusa a promessa de resultado e a recusa a norma que as fontes não trazem foram escritas depois de ver perguntas do conjunto de desenvolvimento passarem sem recusa. Em `resultado_respostas.json` essas perguntas mostram os casos conhecidos resolvidos, e não o acerto em frases novas.

## Acompanhamento no MLflow (local)

Tudo roda na máquina, sem serviço pago. O servidor é a configuração `mlflow-rag` do `.claude/launch.json`
(porta 5001; a 5000 é do Receptor AirPlay do macOS) e grava em `services/rag/data/mlflow`, fora do git.

- **Traces da Elpis:** suba o RAG com `PANDORA_RASTREAR=1` (configuração `rag-rastreado`, porta 8011). Cada
  resposta vira um trace no experimento `elpis`, com os nós do LangGraph (autolog) e os trechos manuais
  `recuperacao`, `rerank`, `llm`, `secoes_fixas` e `elpis.responder`. O trace guarda a pergunta e os trechos:
  não publique. Sem a variável (padrão e CI), o MLflow nem é importado.
- **Antes e depois:** `mlflow_registro.py` grava cada medição no experimento `elpis-medicoes` com a fase e o
  item como etiquetas. `baseline` registra os números de 02/12/2026 e as metas; `arquivo` lê um
  `resultado_*.json` desta pasta.

```bash
cd services/rag && uv run --frozen --extra train python ../../evals/homologacao/mlflow_registro.py baseline
```
