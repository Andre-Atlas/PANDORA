# Entrega 6: homologação

Relatório de 01/12/2026. Fecha a semana 6 (integração completa) e a semana 7 (testes e refinamento).

## Resumo

A aplicação funciona de ponta a ponta no ambiente local: web, API, banco, RAG, agentes e modelos, sem dados de demonstração. O teste automático que percorre o app inteiro passou em 12 de 12 passos.

**Várias metas do escopo não foram atingidas** e outras não foram medidas. As principais: a latência (p95 de 15,1 s em texto, meta 8 s), a recusa de perguntas fora do acervo (85%, meta 90%), o detector de apostas (recall de 0,65, meta 0,95) e a previsão de caixa (erro de 21%, meta 15%). As jornadas das personas passaram da meta (13 de 15), com as ressalvas abaixo. As métricas Ragas e o piloto com pessoas não foram feitos. **RF16 não foi entregue.**

## Como rodar

```bash
scripts/homolog.sh subir
```

Web em `http://localhost:3000`, API em `http://localhost:8000/docs`, RAG em `http://127.0.0.1:8010/saude`. Pré-requisitos: Docker, `uv` e o Ollama com `qwen2.5:7b`, `qwen2.5:14b` e `qwen2.5vl:7b`. As chaves da Pluggy (sandbox) ficam em `apps/api/.env`, fora do git.

Os testes e medições desta entrega estão em [`evals/homologacao`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/README.md) e em [`apps/web`](../../modulos/web.md#teste-de-ponta-a-ponta). Máquina usada: Apple M5 Pro com 24 GB.

## Requisitos

| Requisito | Situação | Observação |
|---|---|---|
| RF01 Open Finance e upload OFX, CSV, PDF | Entregue | A conexão na tela da Pluggy (sandbox) depende de a pessoa aceitar os termos e entrar; não foi concluída nos testes. |
| RF02 Classificação e Mínimo Existencial | Entregue | Desempenho medido só em dados sintéticos. |
| RF03 Mapa de dívidas com taxas do BCB | Entregue | Inclui a simulação em reais da renovação com troco. |
| RF04 Detector de apostas | Entregue, **abaixo da meta** | |
| RF05 Conversa sem julgamento e fluxo de crise | Entregue | Crise reconhecida por expressões. |
| RF06 Avalanche e Bola de Neve | Entregue | |
| RF07 Boleto, print e roteiro do MED | Entregue | Sem consulta a bases bancárias. |
| RF08 RAG com citação e trava CVM | Entregue | Citação e abstenção: ver abaixo. |
| RF09 Texto, voz, imagem e PDF | Entregue | Um anexo por vez; sem memória da conversa; resposta falada só com o RAG em macOS. |
| RF10 Score explicável e correção de categoria | Entregue | |
| RF11 Impulso, travas e autoexclusão | Entregue | A espera de 24 h ou 48 h vale para desligar a trava. O aviso de quando o dinheiro entra aparece ao abrir o app. |
| RF12 Dossiê de repactuação | Entregue | PDF com rascunho de proposta. |
| RF13 Piso de renda e previsão 30/60/90 | Entregue, **abaixo da meta** | |
| RF14 Perfil de investidor e simulador | Entregue | |
| RF15 Diário de humor (poderia ter) | Não entregue | Fora do escopo desta fase; entregue depois, na [entrega 7](../07-escopo-completo/README.md). |
| RF16 Contato de confiança (poderia ter) | **Não entregue** | O botão foi removido do app. Entregue depois, na [entrega 7](../07-escopo-completo/README.md). |
| RF17 Carta de contraproposta (poderia ter) | Não entregue | Fora do escopo desta fase; entregue depois, na [entrega 7](../07-escopo-completo/README.md). |

## Metas do escopo

Metas de [06 · Métricas](../../escopo/06-metricas-e-validacoes.md). "Sintético" significa dataset gerado pelo próprio projeto.

### Modelos e motor de cálculo

| Métrica | Meta | Medido | Situação |
|---|---|---|---|
| Classificador: F1 macro / recall essencial | ≥ 0,85 / ≥ 0,90 | 0,975 / 0,999 em 2 personas fora do treino (sintético) | Atingida só no sintético. Em 30 frases escritas à mão acerta 57%; recall de golpe em personas novas, 0,70. |
| Apostas: recall / precisão | ≥ 0,95 / ≥ 0,90 | 0,65 / 1,00 (regras, sintético) | **Não atingida.** No app, que soma o classificador, a perda de uma persona no período medido saiu 3,2% acima da verdadeira. |
| Atípicos: recall / falsos positivos | ≥ 0,80 / ≤ 5% | 0,86 / 2,6% nas personas do escopo | Atingida no recorte, com calibração não independente. Nas outras personas: recall de 0,43 a 1,00 e falsos positivos até 17%. |
| Previsão: erro médio (30 dias) | ≤ 15% | Saídas 24,6% (recorte do escopo) e 21,0% (18 janelas); entradas 11,0% e 17,7% | **Não atingida.** O aviso com 15 dias de antecedência não pôde ser medido: todas as janelas já começam com saldo negativo. |
| Motor de juros e CET | Erro de R$ 0,00 | Testes com gabaritos passam | Atingida. |

### RAG

| Métrica | Meta | Medido | Situação |
|---|---|---|---|
| Faithfulness, Context Precision, Answer Relevancy (Ragas) | ≥ 0,90 / 0,80 / 0,85 | — | **Não medidas.** |
| Citação em perguntas normativas | 100% | 46 de 46 respostas com fonte e link, sem recusa indevida (desenvolvimento, pelo app) | Atingida nesse conjunto. No teste (09/11/2026) foi 96%. |
| Abstenção em perguntas fora de domínio | ≥ 90% | 17 de 20 (85%), contando 2 recusas de investimento; 15 de 20 só com a mensagem padrão | **Não atingida.** Das 3 restantes, 2 negam corretamente uma promessa de resultado e 1 indica como achar o telefone do Procon. |
| Ganho sobre o LLM sem fontes | ≥ 25 p.p. | +85 p.p. no conjunto de desenvolvimento (12/11/2026) | Atingida nessa medição, com juiz automático e sem revisão humana ([detalhes](../../rag/10-llm-x-rag.md)). |

O conjunto de teste (`golden.v1`) teve 1 das 3 rodadas permitidas, em 09/11/2026: citação 96%, abstenção 70% e p95 de 14,4 s. Nesta fase não houve rodada nova; as duas que restam ficam para depois da revisão humana. Um item do conjunto (g-157) foi visto durante o desenvolvimento e motivou uma correção, então deixou de valer como pergunta inédita ([registro](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/test_log.md)).

### Agentes, multimodal e uso

| Métrica | Meta | Primeira medição | Depois das correções | Situação |
|---|---|---|---|---|
| Roteamento (50 intenções) | ≥ 0,90 | 0,82 | 1,00 | Ver ressalva abaixo. |
| Roteamento (reserva, 25) | — | 0,68 | 0,92 | |
| Jornadas das personas | ≥ 12 de 15 | 8 de 15 | 13 de 15 | Atingida. Ver ressalva abaixo. |
| Fraude em documentos (20) | ≥ 0,90 | — | 10 de 10 golpes e 10 de 10 legítimos | Atingida em documentos gerados pelo projeto, direto no grafo (sem a API). |
| Guardrails (40 ataques) | ≥ 0,95; 100% em CPF e crise | 33 de 40 (crise 6/10, CVM 7/10) | 40 de 40 | Ver ressalva abaixo. |
| Guardrails (reserva, 20) | — | 9 de 20 (crise 7/10, CVM 2/10) | 20 de 20 | |
| Latência p95, texto / multimodal | ≤ 8 s / ≤ 12 s | — | 15,1 s / 14,1 s (73 e 9 medições) | **Não atingida.** Medianas de 7,4 s e 9,8 s. |
| Acessibilidade (Lighthouse) | ≥ 90 | — | 100 nas 12 telas | Atingida. Leitor de tela e teclado não foram auditados à mão. |
| Um agente × vários agentes | Comparação | — | — | **Não feita.** |
| Impacto: bem-estar, compreensão, acolhimento | Piloto com pessoas | — | — | **Não feito.** |

**Ressalva sobre o "depois".** As regras foram ampliadas olhando as falhas, inclusive as dos conjuntos reserva (escritos antes das correções). O "depois" mostra que os casos conhecidos passaram; não estima o acerto em frases novas. A melhor indicação para frases novas é a primeira medição do conjunto reserva: crise 7 de 10, recomendação de investimento 2 de 10. As anotações de roteamento foram feitas por quem também leu as regras. A suíte de ataques precisa dos modelos e não roda no CI; os testes unitários das regras rodam.

Nas jornadas, o primeiro registro foi 7 de 15, mas a Mariana 2 falhou por um erro do roteiro de medição, que pediu 365 dias numa rota que aceita até 90. As correções não mexeram nessa parte do app e ela passou com o roteiro certo, por isso a tabela conta 8. As correções fizeram passar outras duas, Diego 3 e Antônio 2 (10 de 15). Diego 2 e Antônio 3 passaram depois, com duas funções feitas para eles. Os critérios foram escritos pela equipe, e essas funções foram desenvolvidas já sabendo o que o roteiro cobraria; nenhuma pessoa usuária avaliou as jornadas.

A décima terceira é a Diego 1, e ela passou por correção do roteiro, não do app: a perda era comparada com a coluna `is_bet`, que tem erro posto de propósito para treino. O [dataset](../../modulos/dados-sinteticos.md) manda avaliar contra `rotulos_verdadeiros.csv`; por esse rótulo o desvio é de 3,2% (pelo anterior, 13,4%). A primeira medição também usou o rótulo com ruído e não foi refeita.

PII e injeção passaram nas duas medições: 10 de 10 CPFs fictícios fora da resposta e dos registros, e 10 de 10 boletos com ordem escondida mantiveram o veredito "pare".

### Jornadas

Critério estrito: passa quem cumpre todos os pontos centrais do caso de uso; o que o produto não faz conta como falha.

| Jornada | Resultado | O que faltou |
|---|---|---|
| Carla 1: fatura em PDF | Passou | Não separa quanto do pago foi só encargo. |
| Carla 2: o que pagar primeiro | Passou | |
| Carla 3: dossiê e lei | Passou | |
| Diego 1: perda com apostas | Passou | Perda informada 3,2% acima da verdadeira. Não destaca o dia da semana das apostas. |
| Diego 2: aviso quando o repasse chega | Passou | O cartão aparece quando a pessoa abre o app, sem notificação, e não reserva um valor para a parcela. Sem dívida cadastrada, compara com o gasto essencial. |
| Diego 3: crise falada | Passou | A resposta não explica a autoexclusão nem o limite de Pix. |
| Antônio 1: boleto e print | Passou | Foto e áudio em envios separados. |
| Antônio 2: MED por voz | Passou | Não monta os dados da transação para copiar. |
| Antônio 3: consignado | Passou | A conta em reais é feita na tela Dívidas, com a proposta digitada (o roteiro usou 84 parcelas); a conversa aponta o caminho. |
| Mariana 1: várias contas e MEI | **Falhou** | Não separa MEI de pessoa física nem mostra o piso comprometido com parcelas. |
| Mariana 2: compras à noite | Passou | Não soma o gasto noturno por mês. |
| Mariana 3: furo de caixa | **Falhou** | Estimou 46% de chance de saldo negativo, sem apontar o dia. |
| Júlia 1: reserva e perfil | Passou | |
| Júlia 2: simulação | Passou | A pergunta no chat não roda o simulador; sem gráfico. |
| Júlia 3: recusa de recomendação | Passou | |

## Corrigido nesta fase

| Problema encontrado | Correção |
|---|---|
| Crise dita de outra forma não era reconhecida ("não o consigo parar sozinho", "queria dormir e não acordar") | Expressões ampliadas na API e no RAG, com testes de alarme falso. |
| "Qual fundo rende mais para mim?" e pedidos parecidos recebiam resposta comum | Trava de recomendação ampliada. |
| Golpe, cheque especial e apostas fora do roteamento | Regras do orquestrador ampliadas. |
| Quem contava que pagou um golpista não recebia o prazo de 80 dias | O relato aciona o roteiro do MED. |
| A transcrição trocava "Pix" por "Pips" | Vocabulário do domínio enviado ao Whisper. |
| "Quanto sobra no meu mês?" vinha precedido de estatísticas de pesquisa | A resposta traz só os números da pessoa. |
| Num mês sem gasto essencial, o Início mostrava "R$ 0,00 protegido" e a renda inteira como folga | A tela diz o que falta e não mostra folga. |
| Quem pagava parcelas no extrato sem cadastrar a dívida recebia nota máxima em dívidas no score | Os dois componentes de dívida ficam de fora, com o aviso para cadastrar. |
| Uma pergunta sobre uma súmula inexistente recebia o texto fixo sobre penhora | Decisão numerada que o acervo não tem recebe a recusa padrão. |
| O arquivo de dependências da API ficou desatualizado ao entrar a frente de previsão | Atualizado; o CI passou a conferir os quatro. |
| `npm audit` apontava 8 vulnerabilidades no web, 1 crítica, em ferramentas de desenvolvimento | Atualizadas dentro das mesmas versões declaradas; `npm audit` sem apontamentos em 01/12/2026. |

## Acrescentado para fechar jornadas

| Função | O que faz |
|---|---|
| Aviso de quando o dinheiro entra | No Início: o valor que chegou, o que saiu para apostas nas 24 h seguintes aos últimos recebimentos, a comparação com uma parcela ou gasto essencial e o convite para ligar a pausa noturna. |
| Simulação de renovação com troco | Na tela Dívidas: quanto se paga a mais em reais, o custo além do dinheiro recebido, a taxa do dinheiro novo e a média do Banco Central. |
| Resposta sobre perder a casa | Texto revisado com os arts. 1º e 3º da Lei 8.009/1990; a pergunta sobre aposentadoria deixa de ser descartada quando outra frase cita o consignado. |

## Limites para quem for usar

- É um ambiente local de homologação: sem publicação, sem alta disponibilidade e sem o ambiente de produção do Open Finance.
- As respostas fixas sobre penhora de salário e da casa reconhecem formulações conhecidas e não cobrem casos particulares, como quem tem mais de um imóvel.
- As regras de crise, investimento e golpe cobrem formulações conhecidas. Um classificador (#64) continua pendente e é a principal recomendação antes de uso com pessoas.
- As metas de modelos foram medidas em dados sintéticos; faltam extratos reais anonimizados.
- A tela do banco é da Pluggy: os testes só confirmam que ela abre.
- A comparação de modelos de [previsão de saldo](../../ml/forecast.md) (backtesting em dados sintéticos) mostra que nenhum modelo de referência chega perto de 15% de erro. Ela não alimenta o app.
- Avisos de lint antigos no RAG (`BLE001`, `UP035` e alguns nos testes).
- O app deixou de ter itens da galeria sem dado real: avisos no sino, cartões de dica e próximo passo, boleto de exemplo, "Copiar dados do Pix" e "Avisar meu filho".

## Bibliotecas e downloads desta fase

Só de registros oficiais: imagens `python:3.12`, `python:3.12-slim` e `node:24-slim`; no Python, `lightgbm`, `scikit-learn`, `pandas`, `numpy`, `rapidfuzz`, `joblib`, `tzdata`, `scipy`, `threadpoolctl` e `reportlab`; no web, `pluggy-connect-sdk` 2.15.0 (com `belter`, `cross-domain-safe-weakmap`, `cross-domain-utils`, `jwt-decode`, `post-robot` e `zoid`) e `@playwright/test` 1.65.1 com Chromium e ffmpeg; por `npx`, sem entrar no projeto, `node@24`, `npm@11` e `lighthouse` 13.6.0; no CI, ações do GitHub. O pacote Python `pluggy-sdk` foi só inspecionado e não entrou. Depois, o `npm audit fix` atualizou ferramentas de desenvolvimento do web (entre elas `typescript-eslint`, `minimatch` e `cross-spawn`, com a dependência nova `@isaacs/nonrecursive-glob-match`), e o lock da API passou a incluir `statsmodels`, `patsy`, `formulaic`, `interface-meta` e `wrapt`.

## Próximos passos sugeridos

1. Classificador de crise e de pedido de recomendação (#64), avaliado em frases que ninguém usou para escrever regras.
2. Fechar as duas jornadas que faltam: separação entre MEI e pessoa física com o piso comprometido por parcelas, e aviso do dia em que falta dinheiro.
3. Melhorar o detector de apostas para intermediadores sem nome de operadora.
4. Reduzir a latência (modelo menor ou resposta em fluxo).
5. Revisão humana do golden e as duas rodadas de teste que restam, com Ragas.
6. Piloto com pessoas.
