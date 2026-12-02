# PANDORA: instruções para o agente do Antigravity (Gemini)

O PANDORA é um assistente de educação financeira para quem está endividado. O código do escopo está completo na branch `develop`. O trabalho que resta está no Linear, no projeto **"PANDORA · Onda H: testes e fechamento"** (tasks AND-5 a AND-17), ligado às issues abertas do GitHub.

## Como trabalhar
1. Abra o projeto no Linear e pegue a próxima task em *Todo* (ordem: H1, H2, H5, H6, H7 independentes; H3 e H4 só depois de H2; H12 por último; H8 a H11 em qualquer ordem). **H13 é só humana: não faça.**
2. Mude a task para *In Progress*, crie a branch citada nela a partir da `develop` atualizada.
3. Siga o passo a passo e o critério de aceite da task. Rode os testes da área mexida.
4. Abra PR **para a `develop`**, citando a task do Linear e a issue do GitHub. Espere a CI ficar verde. Marque a task como *In Review*; *Done* só depois do merge.

## Regras que não mudam
- **Nunca abra PR para a `main`.** Tudo consolida na `develop`.
- Commits e PRs **sem** linhas de atribuição de IA.
- Não mexa na branch `mascaras_gregteatro_detalhes` nem em `main`, `docs`, `dev/*`.
- Não use o conjunto de teste do golden (`evals/golden`, split de teste) e não escreva exemplos a partir dos conjuntos de reserva (`frases_reserva_*.jsonl`): eles deixam de medir.
- Resultado abaixo da meta é relatado como está. Não ajuste limite, dado nem exemplo para o número fechar.
- Nunca coloque chave, token ou senha no repositório. Contas de teste são apagadas no fim.
- Avaliações com modelo local rodam **uma de cada vez**, com a máquina ociosa.

## Mapa do repositório
| Pasta | O que é |
|---|---|
| `apps/api` | API FastAPI hexagonal (`dominio`, `portas`, `aplicacao`, `adaptadores`). `tests/test_arquitetura.py` proíbe importar framework em dominio, portas e aplicacao |
| `apps/web` | PWA Next 16 / React 19 com o design system (`usePandora()`) |
| `services/rag` | RAG e agentes LangGraph; classificadores em `agents/exemplos.yaml` |
| `services/ml` | Classificador LightGBM, detector de apostas, anomalias, previsão, dados sintéticos |
| `workers/ingestion` | Leitura de OFX, CSV e PDF |
| `evals/homologacao` | Avaliações e seus `resultado_*.json` |
| `docs/` | Escopo (`docs/escopo`), entregas e RAG. O escopo manda: leia `docs/escopo/04-requisitos-4-graus.md` e `06-metricas-e-validacoes.md` |

Portas: API 8000, web 3000, banco do app 5434, banco do RAG 5433, RAG 8010, Ollama 11434.

## Subir o ambiente
```bash
scripts/homolog.sh subir
```
Reconstrói e sobe API, web e bancos em contêineres e o RAG no host. Confere as ligações no fim.

## Testes por área (sempre com `< /dev/null`)
```bash
cd apps/api && uv run --frozen pytest -q -p no:warnings < /dev/null && uv run --frozen ruff check .
cd services/rag && uv run --frozen --extra dev pytest -q -p no:warnings -m "not ao_vivo" < /dev/null
cd services/ml && uv run --frozen pytest -q -p no:warnings < /dev/null
cd workers/ingestion && uv run --frozen pytest -q -p no:warnings < /dev/null
cd apps/web && npm run -s typecheck && npm run -s lint
cd apps/web && NO_COLOR=1 npx -y -p node@24 -c 'node ../../node_modules/vitest/vitest.mjs run' < /dev/null
cd apps/web && NO_COLOR=1 npx -y -p node@24 -c 'node ../../node_modules/@playwright/test/cli.js test' < /dev/null
```
O E2E precisa do ambiente no ar. Testes com Postgres real: crie o banco `pandora_teste` no contêiner `pandora-db-1` e defina `PANDORA_TEST_DB_URL=postgresql://pandora:pandora_local@localhost:5434/pandora_teste`.

Avaliações (a partir de `services/rag`): `uv run --frozen python ../../evals/homologacao/<script>.py < /dev/null`. Cada uma grava o `resultado_*.json` só no fim.

Mudou o contrato da API? Regenere: `cd apps/api && uv run --frozen python -m pandora_api.exportar_openapi`, depois `cd apps/web && npm run -s api:tipos`. A CI confere.

## Armadilhas do ambiente (macOS)
- O `sed` do macOS não tem `\b`: use `perl` ou `python3` para editar.
- `grep` pode ser o `ugrep`: prefira `/usr/bin/grep`.
- Monitor com `until ! pgrep -f` nunca termina; escreva uma marca de fim no log e espere por ela.
- Autenticação tem limite de requisições (HTTP 429): espere e repita só o que falhou.
- Linha com mais de 120 colunas reprova no `ruff`.
