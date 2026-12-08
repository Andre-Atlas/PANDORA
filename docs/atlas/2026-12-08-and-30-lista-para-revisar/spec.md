# Spec — AND-30: Lista "Para revisar" (lançamentos com confiança abaixo de 0,9)

**Issue:** [AND-30](https://linear.app/andreatlas/issue/AND-30/38-lista-para-revisar-lancamentos-com-confianca-abaixo-de-09)  
**Branch:** `andrealvesacioli/and-30-38-lista-para-revisar-lancamentos`  
**Classificação ATLAS:** `ATLAS · feature · design+arquitetura+dados · standard`

---

## 1. Contexto e Porquê

No conjunto de ouro real (516 linhas avaliadas pelo `lightgbm-0.4.0`), os lançamentos com `confianca_categoria < 0,9` acertam apenas ~60% (108 linhas), enquanto os com `>= 0,9` acertam 93% (408 linhas). Em vez de exibir uma categoria incerta como se fosse definitiva, o PANDORA deve pedir confirmação explícita da pessoa em uma lista **"Para revisar"** na tela Início (`/inicio`).

## 2. Decisões de Produto (alinhadas na Descoberta)

1. **Escopo temporal:** todos os meses do usuário (`GET /transacoes?para_revisar=true`), ordenados da mais recente para a mais antiga, com paginação/expansão visual (5 itens iniciais + `"Ver mais X (Y no total)"`).
2. **Posicionamento na UI:** cartão dedicado `<Cartao sobre="..." titulo="Para revisar">` na tela `Inicio` (`apps/web/components/telas/Inicio.tsx`), logo acima de `"Alguma categoria errada?"` (`TransacoesDoMes`), dentro de `.app-largura-toda`. Quando não há pendências (`total === 0`), o cartão desaparece por completo.
3. **Confirmação em 1 toque e troca de categoria:** ambos chamam `PATCH /transacoes/{transacao_id}/categoria` com `{ categoria }`, gravando `origem_categoria = "pessoa"`, `confianca_categoria = None` e recalculando `essencial` pelo classificador.
4. **Propagação retroativa em lançamentos repetidos:** ao confirmar ou corrigir a categoria de uma transação, todas as demais transações já salvas do mesmo usuário que tenham:
   - `origem_categoria == OrigemCategoria.MODELO`,
   - `categoria not in NUNCA_APRENDIDAS` (`APOSTAS_BETS`, `FRAUDE_SUSPEITA`), e
   - mesma chave `chave_mesma_descricao(t)` (mesmo sentido entrada/saída `valor_centavos > 0` e mesma descrição mascarada sem número de parcela `PARC(ELA)? X/Y` ou `X/Y`, mesma regra de `aplicacao/importacao.py`),
   são também atualizadas para `origem_categoria = OrigemCategoria.PESSOA` com a categoria escolhida e `essencial` recalculado por transação (`self._classificador.essencial(outra, categoria)`), **desde que** a própria categoria escolhida não esteja em `NUNCA_APRENDIDAS`.

## 3. Contrato da API (`apps/api`)

### 3.1. Configuração do limiar
- `Config` (`apps/api/src/pandora_api/config.py`) e `.env.example`: `limiar_confianca_revisao: float = 0.9` lido de `PANDORA_LIMIAR_CONFIANCA_REVISAO` (padrão `"0.9"`, validado `0.0 < limiar <= 1.0`).
- Injetado em `Transacoes` no `conteiner.py`.

### 3.2. Regra de "para revisar"
Uma transação está pendente de revisão quando:
1. `origem_categoria == OrigemCategoria.MODELO`
2. `confianca_categoria is not None and confianca_categoria < limiar`

*(Lançamentos marcados pelo detector determinístico de apostas têm `confianca_categoria = None`, e regras determinísticas `regras-baseline-0.1.0` têm `confianca_categoria >= 0.90`; nenhum dos dois entra na fila de baixa confiança do modelo LightGBM).*

### 3.3. Filtro em `GET /transacoes`
- Novo query param opcional `para_revisar: bool = False` (combinável com `mes`, `categoria`, `q`, `pagina`, `por_pagina`).
- Novo query param opcional `confianca_abaixo_de: float | None = None` (`gt=0, le=1`). Quando informado explicitamente, ativa o filtro com aquele limiar; quando omitido e `para_revisar=True`, usa `config.limiar_confianca_revisao` (padrão `0.9`).
- `TransacaoSaida` já expõe `confianca_categoria: float | None` e `origem_categoria: OrigemCategoria`.

### 3.4. Resposta de `PATCH /transacoes/{transacao_id}/categoria`
- Mantém `TransacaoSaida` idêntico ao contrato atual (zero quebra em `test_raio_x.py` e clientes existentes). O frontend recarrega a lista `para_revisar` após a mutação e calcula quantos itens repetidos saíram junto pela diferença do `total`.

## 4. Brief de Design (`[design]`)

### 4.1. Direção visual e tom de voz (Elpis)
- Interface de leitura calma e utilitária, sem registro de alerta (`tom="alerta"` / vermelho) e sem empilhar múltiplos botões primários em lista.
- `sobre`: `"1 lançamento para conferir"` / `"${total} lançamentos para conferir"`.
- `titulo`: `"Para revisar"`.
- Texto de apoio (`.pd-apoio`, sem jargão técnico): `"Ainda não tenho certeza sobre estas categorias. Confirme em um toque ou escolha outra — o Raio-X se refaz na hora."`
- Botão de confirmação em 1 toque: `"Confirmar ${NOME_DA_CATEGORIA[t.categoria]}"` com ícone `check`.
- `<select>`: opção inicial `<option value="" disabled>Trocar categoria…</option>` seguida de todas as `CATEGORIAS` (`NOME_DA_CATEGORIA`).
- Paginação (`Botao variante="fantasma"`): `"Ver mais ${restantes} (${total} no total)"` / `"Mostrar menos"`.
- Mensagens `role="status"`:
  - Confirmar 1 item: `"${desc}: confirmada em ${nomeCat}."`
  - Trocar 1 item: `"${desc}: agora em ${nomeCat}."`
  - Com propagação (`propagados > 0`): `"${desc} e mais ${propagados} parecido(s): confirmados em ${nomeCat}."` / `"atualizados para ${nomeCat}."`
  - Último item confirmado (em região `role="status"` persistente fora do cartão): `"${desc}: confirmada em ${nomeCat}. Tudo revisado por aqui."`
- Mensagem de erro (`role="alert"` com `.app-erro`): `"Não consegui salvar agora. Nada mudou — tente de novo. ${mensagem(erro)}"`.

### 4.2. Tokens, componentes `@pandora/design-system` e CSS
- `Cartao` padrão (sem `tom="apoio"`, para preservar contraste `--linha-forte` >= 4,5:1 e fundo de botão desabilitado), `Botao variante="fantasma"`, `Icone nome="check" tamanho={20}`.
- Botão por linha usa `<button type="button" className="pd-botao pd-botao-secundario app-revisar-confirmar">` para suportar `aria-label`, `aria-busy` e `ref` de foco.
- Novas classes em `apps/web/app/globals.css` usando apenas tokens de `tokens.css`: `.app-revisar-acoes`, `.app-revisar-confirmar`, `.app-revisar-seletor`, `.app-revisar-linha-erro`, com suporte a `prefers-reduced-motion: reduce` e `forced-colors: active`.
- Data com `diaEMes(t.data_hora)` no ano corrente e `dataCurta(t.data_hora)` quando de outro ano.

### 4.3. Estados obrigatórios
1. Carregando inicial: não renderizar cartão nem skeleton antes da resposta (evita CLS se `total === 0`).
2. Lista com `1..5` itens: exibe todos sem botão `"Ver mais"`.
3. Lista com `> 5` itens: exibe 5 primeiros + `"Ver mais X (Y no total)"` / `"Mostrar menos"`.
4. Salvamento/otimista por linha: `disabled` nos controles da linha + `aria-busy="true"` no `<li>` + texto `"Salvando…"` (sem baixar `opacity` do texto da transação).
5. Erro ao salvar: restaura controles, mantém item na lista, exibe `<p role="alert" className="app-erro">` e preserva foco na linha.
6. Estado vazio (`total === 0`): retorna `null` (`.app-largura-toda:empty { display: none; }`).
7. Transição `> 0 -> 0`: desmonta cartão, anuncia em `<p role="status" className="pd-oculto">` fora do cartão e move foco para o título `tabIndex={-1}` de `TransacoesDoMes`.

### 4.4. Acessibilidade (WCAG 2.2 AA)
- WCAG 2.5.3 (Label in Name): `aria-label={`Confirmar ${nomeCategoria} para ${t.descricao_mascarada}, ${dataFormatada}`}`.
- `<select>`: `aria-label={`Trocar categoria de ${t.descricao_mascarada}, ${dataFormatada}`}`.
- Alvos de toque `>= 44px` (`--alvo-minimo`) e `gap: var(--espaco-2)` (`8px`).
- Contraste claro/escuro >= 4,59:1 conforme `tokens.css`.

## 5. Fora do Escopo
- Não editar `frontend/design-system/tokens.css`, `bundle.css` ou `bundle.js`.
- Não exibir percentuais numéricos de confiança (`0.63`, `< 0,9`) na UI.
- Não criar botão "Confirmar tudo" em lote.
- Não sobrescrever transações com `origem_categoria == "pessoa"`.
