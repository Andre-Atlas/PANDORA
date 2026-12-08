# Plano de Implementação — AND-30: Lista "Para revisar"

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expor filtro de baixa confiança (`origem = modelo` e `confianca < 0,9`) na API, propagar confirmações/correções para lançamentos repetidos de `origem = modelo` e exibir o cartão "Para revisar" na tela Início (`apps/web`).

**Architecture:** Regra pura de chave de descrição compartilhada no domínio (`dominio/transacao.py`), filtro no protocolo `RepositorioTransacoes` (implementado em memória e Postgres), configuração de limiar via `Config` (`PANDORA_LIMIAR_CONFIANCA_REVISAO=0.9`), atualização do contrato OpenAPI/TS e componente React `ParaRevisar` em `Inicio.tsx` seguindo o design system `@pandora/design-system`.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, PostgreSQL (`psycopg`), Next.js 16, React 19, TypeScript, Vitest, `@pandora/design-system`.

**Spec:** `docs/atlas/2026-12-08-and-30-lista-para-revisar/spec.md`

## Global Constraints
- `tests/test_arquitetura.py`: `dominio`, `portas` e `aplicacao` não podem importar FastAPI, Pydantic, `psycopg` ou `adaptadores`.
- Correção da pessoa (`origem_categoria = 'pessoa'`) nunca é sobrescrita.
- Contrato OpenAPI (`apps/api/openapi.json`) e tipos TS (`apps/web/lib/api/esquema.d.ts`) sempre sincronizados.
- Zero cor, espaço ou fonte fora dos tokens de `frontend/design-system/tokens.css`; não editar `frontend/design-system/`.
- Não exibir percentuais técnicos de confiança na UI; usar copy em português do Brasil com tom da Elpis.
- Linha máxima de 120 colunas no Python (`ruff check .`).

## Review Focus
1. Transação de aposta detectada por `DetectorSpa`/`DetectorDeContrapartes` (`confianca_categoria = None`) não aparece em `para_revisar=true`.
2. Confirmar em 1 toque uma transação com a **mesma** categoria sugerida pelo modelo grava `origem_categoria = "pessoa"`, `confianca_categoria = None` e a remove da lista `para_revisar`.
3. Propagação retroativa atualiza parcelas `1/4` e `2/4` de `origem = "modelo"`, mas nunca altera outra transação de `origem = "pessoa"`, nunca propaga entre sentidos opostos (entrada vs saída) e não propaga `APOSTAS_BETS`/`FRAUDE_SUSPEITA`.
4. `GET /transacoes?confianca_abaixo_de=0` ou `confianca_abaixo_de=1.5` retorna HTTP `422`.
5. Confirmar o último item da lista `"Para revisar"` desmonta o cartão, anuncia em `role="status"` persistente fora do cartão e move o foco para `"Alguma categoria errada?"` (`TransacoesDoMes`).

---

### Task 1 `[arch]`: Domínio, Repositório e Caso de Uso `Transacoes` (`apps/api`)

**Files:**
- Modify: `apps/api/src/pandora_api/dominio/transacao.py`
- Modify: `apps/api/src/pandora_api/aplicacao/importacao.py`
- Modify: `apps/api/src/pandora_api/portas/repositorios.py`
- Modify: `apps/api/src/pandora_api/adaptadores/persistencia/memoria.py`
- Modify: `apps/api/src/pandora_api/adaptadores/persistencia/postgres.py`
- Modify: `apps/api/src/pandora_api/aplicacao/raio_x.py`
- Test: `apps/api/tests/test_raio_x.py`

**Interfaces:**
- Produces:
  - `NUNCA_APRENDIDAS: frozenset[Categoria]` e `chave_mesma_descricao(t: Transacao) -> tuple[bool, str]` em `pandora_api.dominio.transacao`
  - `RepositorioTransacoes.listar(..., confianca_abaixo_de: float | None = None)`
  - `RepositorioTransacoes.de_origem_modelo(usuario_id: UUID) -> list[Transacao]`
  - `Transacoes(..., limiar_confianca_revisao: float = 0.9)`
  - `Transacoes.listar(..., para_revisar: bool = False, confianca_abaixo_de: float | None = None)`

- [ ] **Step 1: Escrever testes que falham em `apps/api/tests/test_raio_x.py`**
  - `test_listar_para_revisar_filtra_modelo_com_confianca_abaixo_do_limiar`: envia transações, inclui aposta (`confianca=None`), transação `>= 0.9`, transação `< 0.9` e transação confirmada pela pessoa; valida que `?para_revisar=true` retorna só `< 0.9` e `?confianca_abaixo_de=0.5` filtra pelo limiar customizado.
  - `test_confirmar_mesma_categoria_vira_pessoa_e_sai_da_revisao`: `PATCH /transacoes/{id}/categoria` com a mesma categoria já sugerida grava `origem_categoria == "pessoa"`, `confianca_categoria is None` e remove da fila `para_revisar`.
  - `test_corrigir_categoria_propaga_para_repetidas_de_modelo_sem_tocar_em_pessoa`: valida propagação para parcelas `1/4` e `2/4` de `origem = modelo`, mantendo intocada outra transação já `origem = pessoa` e sem misturar entrada vs saída.
- [ ] **Step 2: Rodar os testes novos e confirmar que falham**
  - Run: `cd apps/api && uv run --frozen pytest tests/test_raio_x.py -k "revisar or propaga" -v`
- [ ] **Step 3: Implementar regra compartilhada no domínio e filtro/propagação nos repositórios e caso de uso**
  - Mover `NUNCA_APRENDIDAS` e `_mesma_descricao` (como `chave_mesma_descricao`) para `dominio/transacao.py` e reusar em `aplicacao/importacao.py` e `aplicacao/raio_x.py`.
  - Atualizar `listar` e adicionar `de_origem_modelo` em `portas/repositorios.py`, `adaptadores/persistencia/memoria.py` e `adaptadores/persistencia/postgres.py`.
  - Atualizar `Transacoes` em `aplicacao/raio_x.py` para filtrar `para_revisar` / `confianca_abaixo_de` e propagar confirmações/correções.
- [ ] **Step 4: Rodar `pytest` e `test_arquitetura.py`**
  - Run: `cd apps/api && uv run --frozen pytest tests/test_raio_x.py tests/test_arquitetura.py -v`
  - Expected: PASS

---

### Task 2 `[core]`: Configuração, Rota HTTP e Contratos OpenAPI / TypeScript

**Files:**
- Modify: `apps/api/src/pandora_api/config.py`
- Modify: `.env.example`
- Modify: `apps/api/src/pandora_api/adaptadores/http/conteiner.py`
- Modify: `apps/api/src/pandora_api/adaptadores/http/rotas/raio_x.py`
- Regenerate: `apps/api/openapi.json`
- Regenerate: `apps/web/lib/api/esquema.d.ts`
- Modify: `apps/web/lib/api/cliente.ts`
- Test: `apps/api/tests/test_raio_x.py`
- Test: `apps/web/lib/api/cliente.test.ts`

**Interfaces:**
- Consumes: `Transacoes.listar(..., para_revisar, confianca_abaixo_de)` da Task 1
- Produces:
  - `GET /transacoes?para_revisar=true&confianca_abaixo_de=0.9`
  - `Config.limiar_confianca_revisao: float = 0.9` (`PANDORA_LIMIAR_CONFIANCA_REVISAO`)
  - `FiltroTransacoes.paraRevisar?: boolean` e `FiltroTransacoes.confiancaAbaixoDe?: number` em `apps/web/lib/api/cliente.ts`

- [ ] **Step 1: Escrever testes de validação HTTP (422 para `confianca_abaixo_de <= 0` ou `> 1`) e de `listarTransacoes({ paraRevisar: true })` em `cliente.test.ts`**
- [ ] **Step 2: Implementar `Config.limiar_confianca_revisao`, injetar em `conteiner.py` e expor query params em `rotas/raio_x.py`**
- [ ] **Step 3: Regenerar `openapi.json` e `apps/web/lib/api/esquema.d.ts` e atualizar `cliente.ts`**
  - Run: `cd apps/api && uv run --frozen python -m pandora_api.exportar_openapi`
  - Run: `cd apps/web && npm run -s api:tipos`
- [ ] **Step 4: Rodar testes da API e do cliente web**
  - Run: `cd apps/api && uv run --frozen pytest -q -p no:warnings < /dev/null && uv run --frozen ruff check .`
  - Run: `cd apps/web && npm run -s typecheck && NO_COLOR=1 npx -y -p node@24 -c 'node ../../node_modules/vitest/vitest.mjs run lib/api/cliente.test.ts' < /dev/null`

---

### Task 3 `[design]`: Cartão "Para revisar" na tela Início (`apps/web`)

**Files:**
- Modify: `apps/web/app/globals.css`
- Create: `apps/web/components/telas/ParaRevisar.tsx`
- Modify: `apps/web/components/telas/Inicio.tsx`
- Test: `apps/web/components/telas/Inicio.test.tsx`

**Interfaces:**
- Consumes: `listarTransacoes({ paraRevisar: true, porPagina: 200 })`, `corrigirCategoria(id, categoria)`, `NOME_DA_CATEGORIA`, `CATEGORIAS`, `diaEMes`, `dataCurta`, `reais`, `usePandora()`
- Produces: Componente `<ParaRevisar>` integrado em `Inicio.tsx` com todos os 7 estados e requisitos WCAG 2.2 AA do brief de design.

- [ ] **Step 1: Escrever testes Vitest em `apps/web/components/telas/Inicio.test.tsx` cobrindo:**
  - Quando não há pendências (`para_revisar`), o cartão `"Para revisar"` não aparece.
  - Quando há pendências, exibe `"Para revisar"` acima de `"Alguma categoria errada?"`, com botão `"Confirmar <Categoria>"` e `<select>` `"Trocar categoria…"`.
  - Confirmar em 1 toque envia `PATCH /transacoes/:id/categoria` com a categoria sugerida, mostra `role="status"` e atualiza lista e Raio-X.
  - Trocar categoria no `<select>` envia `PATCH` com a nova categoria e remove repetidos propagados anunciando a contagem.
  - Paginação `"Ver mais X (Y no total)"` / `"Mostrar menos"` quando `> 5` itens.
  - Erro no `PATCH` reverte estado otimista, exibe `role="alert"` e preserva item na lista.
  - Confirmar o último item desmonta o cartão, anuncia `"Tudo revisado por aqui."` em `role="status"` fora do cartão e move o foco para `"Alguma categoria errada?"`.
- [ ] **Step 2: Rodar Vitest e confirmar que os testes novos falham**
- [ ] **Step 3: Adicionar classes `.app-revisar-*` em `apps/web/app/globals.css` usando apenas tokens de `tokens.css`**
- [ ] **Step 4: Criar `apps/web/components/telas/ParaRevisar.tsx` e integrar em `apps/web/components/telas/Inicio.tsx`**
- [ ] **Step 5: Rodar `typecheck`, `lint` e `vitest`**
  - Run: `cd apps/web && npm run -s typecheck && npm run -s lint`
  - Run: `cd apps/web && NO_COLOR=1 npx -y -p node@24 -c 'node ../../node_modules/vitest/vitest.mjs run components/telas/Inicio.test.tsx' < /dev/null`

---

### Task 4 `[core]`: Verificação Completa, Revisões ATLAS e Pilha Local

- [ ] **Step 1: Rodar suítes completas (`apps/api` + `apps/web`)**
- [ ] **Step 2: Executar revisões paralelas via `invoke_subagent`:**
  - `code-reviewer`, `python-reviewer`, `fastapi-reviewer`, `typescript-reviewer`, `react-reviewer`, `architect`, `type-design-analyzer`, `design-director`, `a11y-architect`, `security-reviewer`.
- [ ] **Step 3: Aplicar eventuais correções apontadas pelos revisores e revalidar testes**
- [ ] **Step 4: Subir na pilha Docker local (`pandora-api-1` e `pandora-web-1`) e verificar em `http://localhost:3000/inicio` que a lista "Para revisar" aparece e que confirmar um item o remove da lista (salvar screenshot fora do repo em `~/.pandora/`).**
- [ ] **Step 5: Parar no Gate 2 antes de `git push` / abertura de PR para a `develop`.**
