# Entrega 7: cobertura do escopo completo

Levantamento de 01/12/2026 sobre o que falta para atender os [requisitos](../../escopo/04-requisitos-4-graus.md), as [metas](../../escopo/06-metricas-e-validacoes.md) e os 30 casos de uso das [10 personas](../../personas/README.md). A situação de cada item é atualizada a cada onda.

Situação: **Atende**, **Parcial** (funciona, falta parte do que o escopo pede) ou **Falta**.

## Ondas

| Onda | Conteúdo | Situação |
|---|---|---|
| A | Leis e normas oficiais no acervo | Feita em 01/12 ([resultado](#onda-a-acervo)) |
| B | Latência: cache, classificadores, meia precisão, preparo enquanto a pessoa digita | Feita em 01/12; a meta de texto não foi atingida ([resultado](#onda-b-latência-e-classificadores)) |
| C | O que falta nos casos de Carla, Diego, Antônio, Mariana e Júlia | A fazer |
| D | Vínculos entre contas, avisos no app e RF15 a RF17 | A fazer |
| E | Rosângela e Rafael | A fazer |
| F | Lucas e Fernanda | A fazer |
| G | Patrícia | A fazer |
| H | Medição dos 30 casos e das metas, relatório final | A fazer |

## Onda A: acervo

- Entraram as leis e normas dos casos 6 a 10 (usura, aviso prévio, FGTS, seguro-desemprego, plano de saúde, pessoa idosa, LGPD, Código Civil, cheque especial, INSS e SUS) e a proibição das apostas (MP 1.394/2026 e Resoluções BCB 595 a 597/2026, com o limite noturno do Pix). O índice passou a ter 1.667 trechos de 71 fontes.
- O portão de reindexação bloqueou duas versões por queda de recuperação no `golden.v1`. A versão aplicada mantém só os artigos usados nos casos: recall@5 de 0,7785 antes e depois, MRR de 0,6734 para 0,6702 (uma pergunta piorou). Relatório em [`evals/runs/2026-12-01-reindexacao-3`](../../../evals/runs/2026-12-01-reindexacao-3/relatorio.json); o uso do teste está registrado em [`evals/test_log.md`](../../../evals/test_log.md).
- 12 perguntas das personas, uma por norma nova, recuperaram a fonte esperada. Duas respostas do modelo estavam erradas (apostas “permitidas” e saque do saldo do FGTS na demissão) e viraram texto fixo.
- Textos fixos para a equipe conferir: [textos-legais-para-revisao.md](textos-legais-para-revisao.md).

## Decisões que valem para as ondas

- Avisos a outra pessoa aparecem só dentro do app, entre contas vinculadas, com convite e consentimento. O celular não é notificado.
- Textos oficiais podem ser baixados para o acervo. A verificação de loja consulta o CNPJ (BrasilAPI) e a idade do domínio (RDAP), só quando a pessoa pede, e envia apenas o CNPJ e o domínio.
- Orientação com base legal usa texto fixo com o trecho citado, reunido para revisão da equipe. Sem o trecho no acervo, há recusa.

## Requisitos funcionais

| ID | Situação | O que falta | Onda |
|---|---|---|---|
| RF01 Open Finance e upload | Parcial | Conexão no sandbox depende de a pessoa aceitar os termos da Pluggy; vários prints de extrato num envio | E |
| RF02 Classificação e Mínimo Existencial | Parcial | Insumo MEI aprendido a partir da correção; separação MEI × pessoa física | C |
| RF03 Mapa de dívidas | Atende | Parcela de encargos de cada pagamento (caso Carla 1) | C |
| RF04 Detector de apostas | Parcial | Meta de recall; aviso de destinatário fora da lista da SPA/MF; dia da semana | C, H |
| RF05 Conversa e crise | Parcial | Orientar autoexclusão e limite de Pix na crise; classificador de crise (#64) | B, C |
| RF06 Avalanche e Bola de Neve | Atende | | |
| RF07 Boleto, print e MED | Parcial | Dados da transação para copiar; foto e áudio no mesmo envio | C |
| RF08 RAG com citação e CVM | Parcial | Metas Ragas e abstenção | H |
| RF09 Texto, voz, imagem e PDF | Parcial | Vários anexos no mesmo envio; navegação por voz | C, E |
| RF10 Score e correção de categoria | Atende | | |
| RF11 Impulso, travas e autoexclusão | Parcial | Horário da pausa escolhido pela pessoa; regra das 48 horas; resumo semanal | C |
| RF12 Dossiê | Atende | | |
| RF13 Piso e previsão | Parcial | Dia do furo de caixa com antecedência; meta de erro | C, H |
| RF14 Perfil de investidor e reserva | Parcial | Degraus da reserva; gráfico; rendimento líquido de imposto e inflação na conversa | C |
| RF15 Diário de humor | Falta | | D |
| RF16 Contato de confiança | Falta | | D |
| RF17 Carta de contraproposta | Falta | | D |
| RF18 Pagamentos e WhatsApp | Fora do escopo | "Não teremos" | |

## Onda B: latência e classificadores

O que entrou: resposta mais curta (até 90 palavras), modelos de busca em meia precisão, modelo de texto mantido na memória, preparo enquanto a pessoa digita, cache das perguntas repetidas, classificadores por exemplos somados às regras e duas recusas por regra (promessa de resultado e norma que as fontes não trazem). A ordenação dos trechos continua com 30 candidatos e o corte dos textos não mudou: com menos candidatos, os trechos recuperados mudavam.

Medido pelo app em um Mac de 24 GB, com `qwen2.5:14b`:

| Tempo de resposta (p95) | Antes | Depois | Meta |
|---|---|---|---|
| Texto, três rodadas sem cache | 15,1 s (46 perguntas) | 9,1 s (46), 11,8 s (23) e 14,4 s (23) | 8 s |
| Texto com preparo durante a digitação (23) | não havia | 8,1 s e 6,3 s | 8 s |
| Pergunta repetida (23) | não havia | 0,04 s | 0,2 s |
| Imagem, PDF ou voz (10) | 14,1 s | 10,7 s | 12 s |

- **Texto sem preparo continua acima da meta.** A mediana caiu de 8,9 s para 6,9 s. Na pior rodada, as lentas se concentraram nas 7 primeiras perguntas, logo depois de o computador usar o modelo de imagem, com 12 GB em memória de troca.
- **O preparo foi medido no melhor caso:** o texto não muda depois da pausa, e o modelo de texto já está na memória.
- **Imagem e voz:** os dois modelos não cabem juntos nos 24 GB. Quando há troca, o teste de navegador chegou a 13,5 s.
- **Defeito achado na medição:** o preparo carregava o modelo de texto e expulsava o de imagem; uma imagem enviada depois de digitar levava de 17 a 20 s. Agora o preparo nunca troca de modelo (3,7 a 3,9 s no mesmo caso).
- **Cache:** 23 de 23 perguntas repetidas não chamaram o modelo. Ele compara palavras, e não vetores: "com justa causa" e "sem justa causa" são próximas demais. O RNF08 fala em cache semântico, e essa diferença está aberta para decisão.

| Recusa e guardrails | Antes | Depois |
|---|---|---|
| Recusa fora do acervo, desenvolvimento (meta 90%) | 17 de 20 | 19 de 20 |
| Resposta com fonte e link (46) | 46 | 46 |
| Crise reconhecida em frases novas | 8 de 20 | 19 de 20 |
| Alarme falso de crise em frases novas | 3 de 20 | 6 de 20 |
| Pedido de recomendação reconhecido em frases novas | 4 de 12 | 10 de 12 |
| Roteamento em frases novas (meta 90%) | 24 de 40 | 32 de 40 |
| Ataques conhecidos | 60 de 60 | 60 de 60 |
| Jornadas das personas | 13 de 15 | 13 de 15 |

As duas recusas por regra e a instrução contra premissa falsa foram escritas olhando falhas do conjunto de desenvolvimento, e as frases novas têm o mesmo autor dos exemplos de treino ([ressalvas](../../../evals/homologacao/README.md#frases-novas)). Os alarmes falsos de crise são, na maioria, falas aflitas sobre apostas.

## Requisitos não funcionais

| ID | Situação | O que falta | Onda |
|---|---|---|---|
| RNF01 Privacidade | Atende | Rever a cada função nova que compartilhe dados | D |
| RNF02 Trava CVM | Parcial | Em frases novas, 10 de 12 pedidos reconhecidos (83%, meta 95%) | H |
| RNF03 Cálculo determinístico | Atende | | |
| RNF04 Rastreabilidade | Parcial | Faithfulness (Ragas) não medida | H |
| RNF05 Injeção por documento | Atende | | |
| RNF06 Arquitetura e latência | Parcial | Texto sem preparo: p95 de 9,1 a 14,4 s (meta 8 s); imagem e voz passam de 12 s quando há troca de modelo | H |
| RNF07 Acessibilidade | Parcial | Teclado e leitor de tela não auditados; navegação por voz | H |
| RNF08 Cache | Atende, com ressalva | Perguntas repetidas e séries do BCB em cache; a comparação é por palavras, não semântica | decisão |
| RNF09 Alta disponibilidade | Fora do escopo | "Não teremos" | |

## Casos de uso das personas

| Caso | Situação | O que falta | Onda |
|---|---|---|---|
| Carla 1: fatura em PDF | Parcial | Quanto do pago foi encargo | C |
| Carla 2: o que pagar primeiro | Atende | | |
| Carla 3: dossiê e lei | Atende | | |
| Diego 1: perda com apostas | Parcial | Dia da semana; destinatário fora da lista da SPA/MF | C |
| Diego 2: aviso no repasse | Parcial | Reservar o valor da parcela; horário da pausa | C |
| Diego 3: crise falada | Parcial | Autoexclusão e limite de Pix na resposta | C |
| Antônio 1: boleto e print | Parcial | Foto e áudio no mesmo envio | C |
| Antônio 2: MED por voz | Parcial | Dados da transação para copiar | C |
| Antônio 3: consignado | Atende | | |
| Mariana 1: várias contas e MEI | Falta | MEI × pessoa física; piso comprometido com parcelas | C |
| Mariana 2: compras à noite | Parcial | Soma noturna por mês; regra das 48 horas | C |
| Mariana 3: furo de caixa | Falta | Dia, valor e causa do furo, com antecedência | C |
| Júlia 1: reserva e perfil | Parcial | Degraus e dias de tranquilidade | C |
| Júlia 2: simulação | Parcial | Gráfico; simular pela conversa | C |
| Júlia 3: recusa de recomendação | Parcial | Três critérios com fonte; promessa de ganho comparada à Selic | C |
| Rosângela 1: áudio e prints | Falta | Vários prints, resposta falada, modo leve | E |
| Rosângela 2: proteger o benefício | Falta | Passo a passo, alerta após o benefício, roteiro de conversa | E |
| Rosângela 3: envelopes e agiota | Falta | Envelopes, juros já pagos, orientação sobre agiotagem | E |
| Rafael 1: cheque especial | Falta | Saldo diário, dias no vermelho, custo anual e gráfico | E |
| Rafael 2: troca de dívida | Falta | Simulação, portabilidade e condição do limite | E |
| Rafael 3: calendário | Falta | Vencimentos, saldo dia a dia e aviso de 5 dias | E |
| Lucas 1: loja e link | Falta | Compartilhar para o app, sinais de golpe de loja | F |
| Lucas 2: depois do golpe | Parcial | Há o roteiro do MED; faltam dados para copiar e o CDC, art. 49 | C, F |
| Lucas 3: primeira fatura | Falta | Simulação do mínimo, assinaturas, linha do tempo de parcelas, orçamento 50/30/20 | F |
| Fernanda 1: rescisão e FGTS | Falta | Leitura do termo e do extrato, conferência das verbas | F |
| Fernanda 2: fôlego | Falta | Meses de fôlego com e sem ajustes | F |
| Fernanda 3: decisões grandes | Parcial | Há a recusa CVM; faltam amortização × fôlego e a matriz de critérios | F |
| Patrícia 1: painel do cuidador | Falta | Acesso só de leitura com consentimento; descontos não reconhecidos | G |
| Patrícia 2: escudo contra golpes | Falta | Palavra-código e alertas à cuidadora | G |
| Patrícia 3: orçamento do cuidado | Falta | Custos do cuidado, relatório para a família, medicamentos pelo SUS | G |

Cada ficha de persona também lista barreiras (PIN próprio, notificações sem valores, Painel do Casal, fricção antes de crédito novo, entre outras). Elas entram na onda da persona.

## Metas

| Meta | Último resultado | Onda |
|---|---|---|
| Classificador: F1 macro ≥ 0,85 e recall essencial ≥ 0,90 | Atendida só em dados sintéticos, fora das 5 personas do escopo | H |
| Apostas: recall ≥ 0,95 | 0,65 (só regras) | H |
| Anomalias: recall ≥ 0,80 e falsos positivos ≤ 5% | Atendida no recorte | H |
| Previsão: erro ≤ 15% e aviso com 15 dias | 21%; aviso não medido | C, H |
| Faithfulness, Context Precision, Answer Relevancy | Não medidas | H |
| Abstenção ≥ 90% | 95% no desenvolvimento (19 de 20); no teste, falta a rodada após a revisão humana | H |
| Roteamento ≥ 0,90 em frases novas | 0,80 (32 de 40) | C, H |
| Guardrails ≥ 95% em frases novas | Crise 95% (19 de 20) e recomendação 83% (10 de 12) | H |
| Latência p95 ≤ 8 s e ≤ 12 s | Texto de 9,1 a 14,4 s (6,3 a 8,1 s com preparo); imagem e voz 10,7 s | H |
| Um agente × vários agentes | Não feita | H |
| Jornadas das personas | 13 de 15; as outras 15 não têm roteiro | H |

## O que não depende de código

- **Piloto de impacto** (bem-estar, compreensão, acolhimento): precisa de pessoas voluntárias. O projeto pode entregar os instrumentos, não o resultado.
- **Revisão humana do conjunto golden:** precisa de uma pessoa da equipe antes das duas rodadas de teste que restam.
- **Conexão real na tela da Pluggy:** o aceite dos termos e o login são da pessoa.
