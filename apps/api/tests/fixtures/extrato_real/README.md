# Extrato real anonimizado (bateria de testes, #154)

Extrato de conta corrente do Nubank, de agosto a 2 de dezembro de 2026, no formato exato da exportação do banco (`Data,Valor,Identificador,Descrição`, um CSV por mês). São 51 lançamentos. É a base das issues #155 a #162.

## O que foi trocado

O repositório é público. Por isso:

- **Pessoas:** nome, CPF parcial, agência e conta de cada pessoa foram trocados por dados fictícios no mesmo formato (`•••.315.902-••`, `Agência: 1234 Conta: 9876-5`).
- **Empresa pagadora:** nome e CNPJ trocados (`INSTITUTO DE PESQUISAS AURORA`, CNPJ de exemplo).
- **Lojas com nome de pessoa ou de bairro:** nomes trocados.
- **Valores que revelam renda, fatura ou contrato:** alterados de forma consistente. Recorrências continuam iguais mês a mês, e os pares do Pix no Crédito continuam somando zero.
- **Identificador:** um UUID novo para cada lançamento, mantendo o mesmo identificador nos dois lados de cada par.
- **O que ficou como no extrato:** bancos, intermediadoras, lojas comuns, datas, sinais, valores pequenos e a estrutura das descrições.

O extrato original não entra no repositório.

## Arquivos

| Arquivo | O que tem |
|---|---|
| `nubank_2026-08.csv` … `nubank_2026-11.csv` | Meses completos |
| `nubank_2026-12_parcial.csv` | Só 1 e 2 de dezembro |
| `gabarito.csv` | O esperado para cada lançamento |
| `gabarito_totais.csv` | Totais por mês: renda, gastos, investimento, transferências e saldo do período |

### Colunas do `gabarito.csv`

- `tipo`: `renda`, `gasto`, `transferencia` ou `investimento`. É o que define os totais.
- `categoria_esperada`: fica vazia quando o extrato não permite saber a categoria. Nesse caso vale qualquer uma de `categorias_aceitas`.
- `essencial`: fica vazio quando não dá para afirmar.
- `forma_pagamento`: valores de `FormaPagamento` (`PIX`, `DEBIT_CARD`, `CREDIT_CARD`, `BOLETO`, `DIRECT_DEBIT`, `OTHER`). Registra o **correto**, não necessariamente o que o código devolve hoje. `Compra no débito` e `Débito em conta` saíam como `OTHER` antes do #164. O `Valor adicionado … Pix no Crédito` fica `PIX` de propósito: a previsão de caixa descarta lançamentos de cartão, e os dois lados do par precisam ficar na conta para o caixa fechar.
- `aposta`, `golpe`: sempre `nao`. O extrato não tem nenhum dos dois.
- `encargo`: `sim` só no débito mensal de valor fixo (provável tarifa).
- `confirmar`: `sim` onde o gabarito é uma suposição razoável, ainda não confirmada pelo dono do extrato.

## Pontos de atenção para quem testa

- **Pix no Crédito:** 7 pares de `Valor adicionado na conta por cartão de crédito` (+X) e `Transferência enviada pelo Pix` (−X), com o mesmo `Identificador`. A entrada nunca é renda. Se a coluna `Identificador` passar a ser usada como id único, o par não pode virar um lançamento só.
- **Fatura do cartão ausente:** `Pagamento de fatura` é transferência no gabarito. Como as compras do cartão não estão na fixture, o Raio-X conta o pagamento como gasto (`fatura_sem_detalhe_centavos`) e pede a fatura. Por isso o total de gastos do Raio-X passa o `gastos` de `gabarito_totais.csv`, que só soma as linhas de gasto.
- **Salário:** só a entrada mensal do Instituto (R$ 1.380, de setembro a novembro) é salário. Os Pix da família variam de R$ 110 a R$ 1.820 e são outras entradas; a folga conta só com o salário.
- **Pix a pessoa física é transferência** (decisão do dono do extrato): sai dos gastos e nunca é essencial. O classificador `lightgbm-0.3.0` (#165) aprendeu isso; a 0.2.0 punha esses Pix em Saúde, como essenciais. Pix a empresa (o pet shop) continua gasto.
- **Rajada de Pix pequenos** (R$ 2 a R$ 7) para a mesma pessoa em outubro: não é aposta (#158).
- **Mês parcial:** dezembro tem 2 dias e `mes_completo=nao` em `gabarito_totais.csv`.

O teste `apps/api/tests/test_extrato_real.py` garante que gabarito, arquivos e leitor batem entre si.
