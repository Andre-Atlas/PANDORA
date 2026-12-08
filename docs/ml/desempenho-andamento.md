# Desempenho dos modelos: andamento e próximos passos

Registro da rodada de 08/12/2026 de melhoria dos modelos (classificador, apostas e anomalias), com o que foi feito, o que foi medido, o que foi descartado e o que falta. Só ferramentas gratuitas e locais: nada de LangSmith, API paga ou serviço em nuvem (`PANDORA_PERMITIR_LLM_EXTERNO` continua desligado).

A fila do que falta está no Linear, projeto **PANDORA · Desempenho dos modelos**, em ordem: cada issue bloqueia a seguinte. Quem pegar o trabalho (Antigravity ou outra pessoa) segue a ordem e não começa uma issue antes de a anterior estar fechada.

## 1. Regras que valem para todo o trabalho

- O repositório é público. **Extrato real nunca entra no git**, nem em artefato do MLflow, nem em issue. O conjunto de ouro fica só na máquina de quem mede.
- Tudo vai para a `develop`, por PR com CI verde. Nunca PR para a `main`.
- Correção feita pela pessoa (`origem = pessoa`) não é sobrescrita por reclassificação.
- Toda mudança de modelo tem um run "antes" e um "depois" no MLflow, medido no conjunto de ouro real **e** numa semente sintética nova (que não foi usada para ajustar regra nenhuma).

## 2. Como medir

### Interfaces web (locais)

| Ferramenta | Endereço | Como abrir |
|---|---|---|
| MLflow 3 | http://localhost:5050 | configuração `mlflow` do `.claude/launch.json` (a porta 5000 é do AirPlay no macOS) |
| Optuna Dashboard | http://localhost:8080 | configuração `optuna` do `.claude/launch.json` |

Os dados ficam em `~/.pandora/` (`mlflow/mlflow.db`, `mlflow/artefatos`, `optuna.db`), fora do repositório.

### Comandos (em `services/ml`)

```bash
uv sync --extra rastreio
# No macOS o LightGBM precisa da libomp do scikit-learn; chame o binário do venv direto (o `uv run` perde a variável).
export DYLD_LIBRARY_PATH=$PWD/.venv/lib/python3.12/site-packages/sklearn/.dylibs

.venv/bin/pandora-ml treinar --mlflow http://127.0.0.1:5050
.venv/bin/pandora-ml avaliar --ouro ~/caminho/fora/do/repo/ouro.csv --mlflow http://127.0.0.1:5050 --nome "depois: <mudança>"
.venv/bin/pandora-ml avaliar --rapido ...   # pula a validação cruzada
.venv/bin/pandora-ml ajustar --tentativas 30 --armazenamento sqlite:///$HOME/.pandora/optuna.db --estudo classificador
```

### Conjunto de ouro

CSV local com as colunas de entrada do sintético (`description_masked`, `mcc`, `payment_method`, `amount`, `posted_at`) mais `category`, `is_essential` e `origem` (`pessoa` quando a pessoa corrigiu ou confirmou). Ele sai das transações do usuário no banco local. O recorte `corrigidos_pela_pessoa` é o mais honesto, porque são justamente os lançamentos que o modelo já errou. O relatório (`classificador/ouro.py`) nunca inclui descrições.

### Semente sintética nova

```python
import catalogo; catalogo.SEED = 99   # antes de importar o gerador
import gerar_dataset; gerar_dataset.main(["--saida", "/tmp/sint-99"])
```

As sementes 42, 7 e 2026 já foram usadas para ajustar regras. A 99 foi a medida honesta desta rodada; a próxima rodada deve usar outra.

## 3. O que foi feito

| PR | O que muda | Estado em 08/12 |
|---|---|---|
| [#180](https://github.com/Andre-Atlas/PANDORA/pull/180) | MLflow e Optuna (extra `rastreio`), `avaliar --ouro --mlflow --rapido`, `rastreio.py`, `ouro.py` | na `develop` |
| [#182](https://github.com/Andre-Atlas/PANDORA/pull/182) | Classificador `lightgbm-0.4.0`: lojas e MCC conhecidos (`conhecidos.py`) valem mais que o modelo nas categorias de consumo; `pandora-ml ajustar` (Optuna) | na `develop` |
| [#183](https://github.com/Andre-Atlas/PANDORA/pull/183) | Apostas: MCC 7995/7801/7802, ciclo envio → prêmio em 24 h, chave de pessoa fora da rajada noturna | na `develop` |
| [#184](https://github.com/Andre-Atlas/PANDORA/pull/184) | Anomalias: golpes conhecidos (desconto de associação, taxa de liberação, rendimento garantido); aposta não vira anomalia | na `develop` |

### Números medidos

| Modelo | Métrica | Antes | Depois |
|---|---|---|---|
| Classificador | acerto no ouro real | 0,671 | **0,859** |
| | F1 macro no ouro real | 0,538 | **0,684** |
| | essencial certo no ouro real | 0,762 | **0,897** |
| | acerto no que a pessoa corrigiu | 0,139 | **0,876** |
| | F1 holdout sintético | 0,989 | 0,991 |
| | frases fora do gerador | 0,533 | 0,567 |
| Apostas | recall / precisão, semente 99 | 0,940 / 1,0 | **0,954 / 1,0** |
| | precisão, semente 7 | 0,892 | 1,0 |
| Anomalias | recall, semente 99 | 0,333 | **0,564** |
| | falsos positivos, semente 99 | 3,74% | **1,93%** |
| | pior persona, falsos positivos | 17,5% | 4,0% |

Confiança do classificador no ouro real: abaixo de 0,9 ficam 108 linhas com cerca de 60% de acerto; de 0,9 para cima, 408 linhas com 93%. Essa é a base da lista "Para revisar".

## 4. O que foi testado e descartado (não repetir sem ideia nova)

- **Embeddings da descrição** (bge-m3 e MiniLM, sozinhos ou misturados ao TF-IDF): o acerto no ouro caiu de 0,86 para 0,73–0,83.
- **Hiperparâmetros do Optuna**: a validação subiu (0,899 → 0,983), mas o holdout caiu para 0,971 e o ouro para 0,812. O modelo padrão ficou.
- **Correção da pessoa por aproximação** (rapidfuzz): ganho zero a partir de 85; com token_set 80, 17 acertos contra 4 erros novos. Não compensa.
- **MCC ambíguos** (5943, 5712, 5719, 5734, 5945, 4899, 5499): derrubavam o holdout sintético. Ficaram fora de `conhecidos.py`.
- **Marca sem limite de palavra**: "NATURA" casava com "ASSINATURA". Toda marca curta usa `\b`.

## 5. Erros que ainda sobram no classificador cru

- Entradas de dinheiro previstas como renda quando são transferência: as regras da API já tratam.
- Previdência privada prevista como conta da casa: as regras da API já tratam.
- Categorias fora do modelo (Pet) vêm das regras da API e ficam de fora da conta do ouro.

## 6. Em andamento em outro lugar

Latência e qualidade da Elpis (RAG, streaming, tracing no MLflow) estão numa sessão própria do Claude Code e não fazem parte desta fila.

## 7. Fila (Linear, em ordem)

Projeto **PANDORA · Desempenho dos modelos** no Linear (equipe AND). Cada issue é bloqueada pela anterior:

1. **AND-28** (feito em 08/12) — Revisar e juntar #182, #183, #184 e #185 na `develop`. CI da `develop` verde.
2. **AND-29** (feito em 08/12) — Pilha local com `lightgbm-0.4.0`: 1.081 lançamentos de modelo reclassificados (72 mudaram de categoria); os 157 de `origem = pessoa` ficaram idênticos (mesma contagem e mesmo hash). Run "depois" no MLflow no ouro local: acerto 0,8585 (todos) e 0,8759 (corrigidos pela pessoa). Há 16 casos em que regras novas discordam de correções da pessoa, listados fora do repo para o dono decidir.
3. **AND-30** (feito em 08/12, [#186](https://github.com/Andre-Atlas/PANDORA/pull/186)) — Lista "Para revisar": lançamentos com confiança < 0,9 (API e web). Registro em `docs/atlas/2026-12-08-and-30-lista-para-revisar/`.
4. **AND-31** (feito em 08/12, [#187](https://github.com/Andre-Atlas/PANDORA/pull/187)) — Anomalias: recall ≥ 0,80 em 7 de 8 sementes novas, falsos positivos ≤ 5% em todas as personas. Detalhe na seção 8.
5. **AND-32** (feito em 08/12, [#188](https://github.com/Andre-Atlas/PANDORA/pull/188)) — Apostas: metas atingidas nas sementes novas; corrigido um falso alarme em Pix à família. Detalhe na seção 9.
6. **AND-33** (feito em 08/12, [#189](https://github.com/Andre-Atlas/PANDORA/pull/189)) — CNAE do comerciante e pseudônimo da contraparte do Pix. Detalhe na seção 10.
7. **AND-34** (feito em 08/12, [#190](https://github.com/Andre-Atlas/PANDORA/pull/190)) — Sincronização periódica do Open Finance. Detalhe na seção 11.
8. **AND-35** (feito em 08/12, [#192](https://github.com/Andre-Atlas/PANDORA/pull/192)) — Lint do `services/ml` e `ruff check` no CI. Detalhe na seção 12.

**Fila concluída em 08/12.** Ficaram em aberto: conferir com dados reais da Pluggy os sinais da AND-33 e a sincronização da AND-34; dizer nas telas e nos textos de privacidade que a busca é automática e que se guarda um pseudônimo da contraparte; decidir os 16 casos da AND-29.

## 8. Anomalias em sementes novas (AND-31)

A semente 99 (recall 0,564) era um caso ruim, não o retrato do detector. Medido em oito sementes nunca usadas antes (314, 101, 202, 303, 404, 505, 606, 707):

| | Antes | Depois |
|---|---|---|
| recall mediano | 0,862 | **0,891** |
| recall mínimo (semente 202) | 0,651 | 0,651 |
| sementes com recall ≥ 0,80 | 7 de 8 | 7 de 8 |
| pior persona, falsos positivos | 4,6% | 4,6% |

- **Mudou:** "taxa de cadastro de benefício/auxílio" entrou nos golpes conhecidos. O padrão segue o texto do gerador sintético; em extrato real o ganho não foi medido.
- **Descartado:** baixar o percentil do limiar (95,5 → 94,5 ou 93,5) ou o múltiplo de "muito acima do comum", e um piso para Pix a destino novo a partir de 3x ou 4x. Ganham pouco recall e levam a pior persona acima de 5%.
- **O que sobra:** Pix de valor baixo, de dia, para destino novo, com texto que não diz nada (loja falsa e falsa central). Sem outro sinal (dado do destinatário), não há como separar de um Pix comum.
- Nas sementes 42 e 7, usadas no ajuste, a pior persona fica em 5,1% antes e depois.
- Runs no MLflow, experimento `anomalias`.

## 9. Apostas em sementes novas (AND-32)

O gate media as regras de nome e a rajada noturna, mas **não** o depósito fracionado, que o produto também aplica. Medindo o conjunto completo, Pix pequeno e redondo a contato da família virava aposta (de 120 a 180 lançamentos por semente em várias delas).

Oito sementes novas para apostas (314, 101, 202, 303, 404, 505, 606, 707), conjunto que a pessoa vê:

| | Antes | Depois |
|---|---|---|
| recall (mínimo – máximo) | 0,970 – 0,993 | igual |
| precisão (mínimo) | 0,761 | **0,997** |

- **Corrigido:** contato da agenda e CPF mascarado não contam como depósito fracionado. O gate passou a incluir essa regra.
- **Meta da issue** (recall ≥ 0,96, precisão ≥ 0,98): atingida em todas as sementes novas, então o Optuna sobre os limiares não foi rodado.
- **O que sobra:** envios a intermediadoras sem rajada (recall) e um ou dois pagamentos em lotérica por semente (precisão).
- **Dados reais locais:** nenhum alarme antes nem depois.
- **Não coberto:** um nome de pessoa escrito por extenso (Open Finance) ainda pode contar no depósito fracionado, porque o mesmo formato é usado por empresas.

## 10. Sinais do Open Finance (AND-33)

Pela documentação pública da Pluggy, o lançamento pode trazer `merchant.cnae` e o documento de quem pagou ou recebeu (`paymentData`). Ela não diz em quais lançamentos esses campos vêm preenchidos.

- **CNAE:** sem MCC do cartão, um CNAE de leitura única vira o MCC equivalente (`dominio/cnae.py`) e segue o caminho de sempre: abaixo da marca conhecida, acima do modelo.
- **Contraparte:** o CPF ou CNPJ vira um HMAC com `PANDORA_CHAVE_CREDENCIAIS`, separado por usuário (migração 15). O documento não é guardado e o pseudônimo não sai pela API. Com o texto mascarado (`***`), a correção só vale para a mesma contraparte. Sem a chave, nada é guardado.
- **Categoria da Pluggy:** não usada, porque a documentação não lista as categorias possíveis.
- **Não medido:** o ganho no ouro real. O ouro e o banco local não têm CNAE nem documento, e a pilha local está sem credencial da Pluggy para ler uma resposta real. O classificador não mudou.
- **Efeito na próxima sincronização:** lançamento já salvo que ganhar MCC é classificado de novo (a correção da pessoa permanece); os demais só recebem o pseudônimo.
- Correções antigas de Pix mascarado (sem pseudônimo) deixam de valer para lançamentos novos que tenham pseudônimo.
- Trocar a chave muda os pseudônimos.

## 11. Sincronização periódica (AND-34)

Decisão do dono em 08/12: a cada 6 horas, dentro da API. Como funciona está em `apps/api/README.md`, seção do Open Finance.

- **Testado:** rodar duas vezes não duplica; sem consentimento nada é buscado; banco que pede um passo da pessoa ou recusa o acesso não é insistido; falha da Pluggy não muda a conexão. A subida real da API inicia e encerra o relógio.
- **Não verificado:** um lançamento novo da sandbox da Pluggy entrando sozinho na pilha local, porque ela está sem credencial.
- **Avisos de aposta ou anomalia nova:** nada foi criado. Os avisos no app do escopo são entre contas vinculadas e nenhum parte de importação; a própria pessoa vê apostas e anomalias nas telas, calculadas na hora. Um aviso novo seria mudança de escopo.
- **Tela e textos de privacidade:** não dizem que a busca passou a ser automática.

## 12. Lint do services/ml (AND-35)

- Mesmas regras da API (`E, F, I, B, UP`, 120 colunas), mais `ISC004`. O job "Modelos" do CI roda `ruff check`.
- `E501` fica desligado só nas duas tabelas do gerador sintético (`catalogo.py` e `gerar_dataset.py`).
- **Comportamento igual:** o dataset gerado e o relatório do gerador saíram idênticos antes e depois (hash), assim como as regex de marcas; 200 testes passavam antes e depois (1 pulado); com a develop mais nova, 208.
- `ruff format` não foi aplicado nem entrou no CI: reformataria 23 arquivos. Fica para o time decidir.
