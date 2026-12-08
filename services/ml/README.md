# pandora-ml: classificador, detector de apostas e lançamentos atípicos

Pacote Python usado pela API (`apps/api`) como dependência de caminho.

| Parte | Requisito | Onde está |
|---|---|---|
| Classificador de transações (categoria e essencialidade) | RF02 | `src/pandora_ml/classificador/` |
| Detector de apostas (MCC 7995 e lista de operadoras SPA/MF) | RF04 | `src/pandora_ml/apostas/` |
| Lançamentos fora do padrão (Isolation Forest) | RF11 | `src/pandora_ml/anomalias/` |
| Gerador de dados sintéticos | #51 | [`sintetico/`](sintetico/README.md) |
| Forecast de saldo: backtesting e baselines | RF13, #60 | `src/pandora_ml/forecast/` ([guia](../../docs/ml/forecast.md)) |

## Classificador

LightGBM sobre texto (palavras e trechos de caracteres), MCC, forma de pagamento, valor, hora e dia da semana. Um segundo modelo decide se a saída faz parte do Mínimo Existencial. O treino repete cada linha sem MCC (metade sem hora), porque extratos OFX e CSV chegam assim.

```bash
uv run pandora-ml treinar  --dados sintetico/saida/transacoes.csv --saida modelos/classificador.joblib
uv run pandora-ml avaliar  --dados sintetico/saida/transacoes.csv --saida avaliacao.json
```

O LightGBM precisa do OpenMP do sistema. Na imagem Docker da API o modelo é gerado e treinado no build (estágio `modelo` de `apps/api/Dockerfile`) e o caminho fica em `PANDORA_MODELO_CLASSIFICADOR`. Num Mac sem `libomp`, os testes marcados `modelo` são pulados; na CI e no Docker eles rodam. O arquivo do modelo é um pickle: carregue só o que este projeto gerou.

### O que o modelo lê quando está servindo

A API entrega ao modelo a descrição como veio no extrato, em memória, e guarda só a versão mascarada. Com o texto mascarado, `PIX ENVIADO MERCEARIA DO ZE` virava `PIX ENVIADO ***` e o modelo perdia o comércio: num envio de teste de ponta a ponta com uma persona fora do treino (CSV sem MCC, 77 linhas), o acerto passou de 62 para 76 depois dessa mudança.

### Trava contra falso rótulo de aposta ou fraude

Acusar alguém de apostar ou de ter sido fraudado, sem ser verdade, é o pior erro deste modelo. Por isso:

1. Se a maior parte das palavras da descrição não apareceu no treino, valem as regras de `baseline.py`, quando alguma casa.
2. O modelo sozinho só marca aposta ou fraude quando conhece a descrição e tem confiança de pelo menos 0,7.
3. Sem isso, precisa de outro indício: MCC 7995 ou termo de aposta no texto. Senão, fica a segunda categoria mais provável, com a confiança baixa que ela tiver.

### Medição (30/11/2026, dataset sintético, semente 42)

| Recorte | F1 macro de consumo (meta ≥ 0,85) | Recall essencial (meta ≥ 0,90) | Aposta: precisão / recall | Fraude: precisão / recall |
|---|---|---|---|---|
| Validação cruzada de 5 partes | 0,999 | 0,999 | 0,992 / 1,000 | 1,000 / 1,000 |
| 2 personas fora do treino, com MCC | 0,975 | 0,999 | 1,000 / 1,000 | 1,000 / 0,704 |
| 2 personas fora do treino, sem MCC | 0,975 | 0,999 | 1,000 / 1,000 | 1,000 / 0,704 |

Como ler esses números:

- **São dados sintéticos.** Treino e teste saem do mesmo gerador, com o mesmo vocabulário de lojas. As metas do escopo são atingidas nesse recorte; isso não prova o desempenho em extratos reais.
- **Fora do vocabulário do gerador o modelo vai mal:** em 30 frases escritas à mão (`frases.py`), acerta 57%. Nenhuma delas é marcada como aposta ou fraude por engano.
- **A trava foi motivada por essas frases e o limite de 0,7 foi escolhido no holdout.** Para as classes de aposta e fraude, esses dois recortes deixaram de ser uma medição independente.
- **Fraude em personas novas:** 0,70 de recall. Os casos perdidos são de um golpe com texto que o treino não tinha.
- A pessoa pode corrigir qualquer categoria no app; a correção vale mais que o modelo.

Falta medir em extratos reais anonimizados antes de produção.

## Detector de apostas

`apostas/detector.py` marca transações por MCC 7995 e por nome de operadora autorizada na lista da SPA/MF (`apostas/dados/operadoras_spa.csv`). Desde 25/09/2026 a MP 1394/2026 proíbe apostas de quota fixa; a lista serve para reconhecer os nomes no extrato, não para dizer que a operação é legal.

Regras de contexto, para não acusar compra comum:

- marca curta (`BZ`, `ICE`, `AI`) ou que é palavra comum (`SUPER`, `PLAY`, `ENERGIA`) só conta com outro indício (MCC 7995, “BET”, “APOSTA”, “CASSINO”);
- correspondência aproximada só em nomes de 8 caracteres ou mais;
- endereço `.bet.br` na descrição conta mesmo sem a operadora na lista;
- casa lotérica com MCC 7995 não é aposta.

Duas camadas, no dataset sintético, contra os rótulos sem ruído (`rotulos_verdadeiros.csv`, 01/12/2026; `evals/homologacao/apostas.py`, 499 apostas, prêmios incluídos):

| Camada | Recall (meta ≥ 0,95) | Precisão (meta ≥ 0,90) |
|---|---|---|
| Regras por transação (lista da SPA/MF, MCC 7995, `.bet.br`, nome no formato de casa de aposta e site de jogo) | 0,788 | 1,00 |
| Regras mais contrapartes com rajada noturna | **0,962** | 1,00 |

- **Nome no formato de casa de aposta** (`PAGBET*X`, `BETX`, `REDBETPLUS`, `PIXSORTE.COM`): casas que não estão na lista oficial. Nomes próprios (`BETO`, `ELIZABETE`, `BETANIA`) e lojas de jogos de console não contam.
- **Contrapartes com rajada noturna** (`apostas/contrapartes.py`): intermediadoras sem nome de operadora (carteiras, "pagamentos rápidos") são marcadas pelo comportamento: pelo menos 3 envios por Pix em 3 horas, a maioria entre 22h e 6h, em 2 dias, ou 4 envios quase todos de madrugada num dia só. Os envios e o prêmio devolvido pela mesma contraparte entram em apostas ao importar o extrato (`DetectorDeContrapartes`, na API). Extrato sem hora não forma rajada.
- **Limites:** as regras e os limiares foram escritos olhando este dataset, então a medição não é independente; fica de fora a intermediadora com menos de 3 envios na madrugada (7 lançamentos da PayFast de uma persona, por exemplo). O lançamento marcado pode ser corrigido pela pessoa, e a correção vence.

## Lançamentos fora do padrão

`anomalias/` compara cada saída com o histórico da própria pessoa (Isolation Forest, semente fixa) e soma sinais explicáveis de golpe. `anomaly_score ≥ 0,80` marca o lançamento como atípico. Precisa de pelo menos 30 saídas anteriores.

Duas regras evitam alarme falso comum: conta fixa (mesmo destino e valor, com folga de 2%, em dois meses anteriores) não é marcada; e a hora de juros, encargos, IOF e tarifas, lançados pelo próprio banco, não conta como comportamento da pessoa.

Simulação mês a mês no dataset sintético (30/11/2026), positivos = golpes:

| Recorte | Recall (meta ≥ 0,80) | Falsos positivos (meta ≤ 5%) |
|---|---|---|
| `antonio_67` e `mariana_28` (massa do escopo/06) | 0,86 | 2,6% |

O percentil de corte (95,5), os sinais e as duas regras foram ajustados olhando o dataset sintético, inclusive essas duas personas: a medição não é independente. Nas outras personas o resultado varia (recall de 0,43 a 1,00; falsos positivos de 1,4% a 17%, pior em quem tem pouco histórico). Desconto indevido que se repete todo mês não é detectado. Os benchmarks públicos citados no escopo (PaySim, ULB) não foram usados.

## Testes

```bash
uv run ruff check .
uv run pytest -q
```
