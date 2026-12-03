# Entrega 7: cobertura do escopo completo

Levantamento de 01/12/2026 sobre o que falta para atender os [requisitos](../../escopo/04-requisitos-4-graus.md), as [metas](../../escopo/06-metricas-e-validacoes.md) e os 30 casos de uso das [10 personas](../../personas/README.md). A situação de cada item é atualizada a cada onda.

Situação: **Atende**, **Parcial** (funciona, falta parte do que o escopo pede) ou **Falta**.

## Ondas

| Onda | Conteúdo | Situação |
|---|---|---|
| A | Leis e normas oficiais no acervo | Feita em 01/12 ([resultado](#onda-a-acervo)) |
| B | Latência: cache, classificadores, meia precisão, preparo enquanto a pessoa digita | Feita em 01/12; a meta de texto não foi atingida ([resultado](#onda-b-latência-e-classificadores)) |
| C | O que falta nos casos de Carla, Diego, Antônio, Mariana e Júlia | Feita em 01/12; 15 de 15 jornadas ([resultado](#onda-c-casos-de-carla-a-júlia)) |
| D | Vínculos entre contas, avisos no app e RF15 a RF17 | Feita em 01/12 ([resultado](#onda-d-contato-de-confiança-diário-e-carta)) |
| E | Rosângela e Rafael | Feita em 01/12; 21 de 21 jornadas ([resultado](#onda-e-rosângela-e-rafael)) |
| F | Lucas e Fernanda | Feita em 01/12 ([resultado](#onda-f-lucas-e-fernanda)) |
| G | Patrícia | Feita em 01/12; 30 de 30 jornadas ([resultado](#onda-g-patrícia)) |
| I | Fechar lacunas de código: apostas por nome e por rajada, cartões na previsão, IOF do cheque, acessibilidade | Feita em 01/12 ([resultado](#onda-i-fechar-lacunas-de-código)) |
| H | Medição dos 30 casos e das metas, relatório final e fechamento | Feita em 03/12 ([relatório final](../08-relatorio-final/README.md)); H13 (humana) pendente |

## Onda A: acervo

- Entraram as leis e normas dos casos 6 a 10 (usura, aviso prévio, FGTS, seguro-desemprego, plano de saúde, pessoa idosa, LGPD, Código Civil, cheque especial, INSS e SUS) e a proibição das apostas (MP 1.394/2026 e Resoluções BCB 595 a 597/2026, com o limite noturno do Pix). O índice passou a ter 1.667 trechos de 71 fontes.
- O portão de reindexação bloqueou duas versões por queda de recuperação no `golden.v1`. A versão aplicada mantém só os artigos usados nos casos: recall@5 de 0,7785 antes e depois, MRR de 0,6734 para 0,6702 (uma pergunta piorou). Relatório em [`evals/runs/2026-12-01-reindexacao-3`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/runs/2026-12-01-reindexacao-3/relatorio.json); o uso do teste está registrado em [`evals/test_log.md`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/test_log.md).
- 12 perguntas das personas, uma por norma nova, recuperaram a fonte esperada. Duas respostas do modelo estavam erradas (apostas “permitidas” e saque do saldo do FGTS na demissão) e viraram texto fixo.
- Textos fixos para a equipe conferir: [textos-legais-para-revisao.md](textos-legais-para-revisao.md).

## Decisões que valem para as ondas

- Avisos a outra pessoa aparecem só dentro do app, entre contas vinculadas, com convite e consentimento. O celular não é notificado.
- Textos oficiais podem ser baixados para o acervo. A verificação de loja consulta o CNPJ (BrasilAPI) e a idade do domínio (RDAP), só quando a pessoa pede, e envia apenas o CNPJ e o domínio.
- Orientação com base legal usa texto fixo com o trecho citado, reunido para revisão da equipe. Sem o trecho no acervo, há recusa.

## Requisitos funcionais

| ID | Situação | O que falta | Onda |
|---|---|---|---|
| RF01 Open Finance e upload | Parcial | Conexão no sandbox depende de a pessoa aceitar os termos da Pluggy | decisão |
| RF02 Classificação e Mínimo Existencial | Atende | Metas medidas na onda H (LightGBM F1 0,9745 no holdout; 56,67% em 30 frases fora do gerador) | |
| RF03 Mapa de dívidas | Atende | | |
| RF04 Detector de apostas | Parcial | Recall 0,9425 em `seed=2026` (meta 0,95); lista SPA/MF com metadados, apelidos e intermediadores | |
| RF05 Conversa e crise | Parcial | Crise em frases novas: 19/20 pega (1 FN crítico `n051`, meta 100%) e 16/20 deixa; Jogadores Anônimos sem endereço oficial | |
| RF06 Avalanche e Bola de Neve | Atende | | |
| RF07 Boleto, print e MED | Atende | | |
| RF08 RAG com citação e CVM | Parcial | Citação 46/46 (100%) e abstenção 19/20 (95%), mas Faithfulness 0,603 no `dev.v1` (meta 0,90) | |
| RF09 Texto, voz, imagem e PDF | Atende, com mudança | Vários prints e foto/PDF com áudio entregues; navegação por voz saiu do escopo na onda I | |
| RF10 Score e correção de categoria | Atende | | |
| RF11 Impulso, travas e autoexclusão | Atende, com mudança | O guia de autoexclusão em `.bet.br` perdeu efeito com a MP 1.394/2026; no lugar entram os bloqueios no banco e no celular e o atendimento do SUS. A espera antes de crédito novo avisa, não bloqueia | decisão |
| RF12 Dossiê | Atende | | |
| RF13 Piso e previsão | Parcial | Cobertura 80% calibrada (81,67%), mas MAPE saídas 21,55% (piso de ruído 18,79% > 15%) e antecedência sem furos novos | |
| RF14 Perfil de investidor e reserva | Atende | | |
| RF15 Diário de humor | Atende | | |
| RF16 Contato de confiança | Atende | Aviso só dentro do app; há também o Painel do Casal e o painel do cuidador (onda G) | |
| RF17 Carta de contraproposta | Atende | | |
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

As duas recusas por regra e a instrução contra premissa falsa foram escritas olhando falhas do conjunto de desenvolvimento, e as frases novas têm o mesmo autor dos exemplos de treino ([ressalvas](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/README.md#frases-novas)). Os alarmes falsos de crise são, na maioria, falas aflitas sobre apostas.

## Onda C: casos de Carla a Júlia

O que entrou:

- **Carla:** quanto do pago foi juros, multa e IOF no Raio-X.
- **Diego:** dia da semana das apostas, contagem do que saiu depois da proibição, valor a separar quando o repasse entra, pausa das 22h às 7h e, na crise falada com apostas, a orientação de proteção com fonte.
- **Antônio:** foto ou PDF com áudio no mesmo envio e os dados do Pix para copiar no pedido de devolução (o identificador fim a fim vem do comprovante).
- **Mariana:** negócio separado dos gastos pessoais, categoria aprendida com a correção, parcelas já comprometidas por mês, compras à noite somadas, espera de 48 horas e o dia, o valor e a causa do furo de caixa.
- **Júlia:** dias de gastos essenciais protegidos, simulação pedida na conversa com gráfico, regra da poupança e critérios com fonte, e promessa de ganho comparada à Selic.

Medido pelo app em 01/12 ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_jornadas.json)): 15 de 15 jornadas, contra 13 de 15 na onda B. Testes: API 451 (mais 3 com Postgres, em banco descartável), RAG 467, web 189, leitor de arquivos 69 e navegador 13 de 13.

**Tempo de resposta:** a meta não foi medida de novo nesta onda. Na última rodada das jornadas, logo depois de limpar o cache, as duas primeiras perguntas de texto levaram 23,9 s e 17,1 s (meta 8 s), com 14,7 GB em memória de troca; na rodada anterior, a primeira levou 10,5 s. Imagem, PDF e voz ficaram entre 5,2 e 11,0 s. A causa das respostas lentas ainda não foi confirmada e fica para a onda H.

Defeitos achados e corrigidos no caminho:

- Entrar na tela de crise apagava a conversa com a Elpis.
- O leitor de PDF perdia o lançamento cujo valor caía para a linha de baixo (o extrato de exemplo da Carla lia 1 de 2).
- Dois critérios do roteiro de jornadas mediam errado: a pausa era ligada sem o horário que o app envia, e os dias protegidos usavam o gasto informado em vez do calculado pelo histórico.

O que continua limitado:

- Nenhum aviso chega fora do app: o cartão do repasse aparece quando a pessoa abre o PANDORA, e o app não move dinheiro.
- No texto digitado, a crise mostra os contatos sem chamar o modelo. A orientação de proteção contra apostas aparece quando a pessoa fala.
- A previsão não cruza as datas de fechamento de cada cartão.
- No dado sintético da Mariana, as parcelas comprometem 2,8% do piso, e não os 68% da ficha. O app mostra o que está nos lançamentos.
- Os textos fixos novos aguardam revisão da equipe ([temas 5 a 9](textos-legais-para-revisao.md)).

## Onda D: contato de confiança, diário e carta

O que entrou:

- **Contato de confiança (RF16):** convite por código de uso único, com validade de 7 dias, entre duas contas. Quem convida autoriza os avisos e quem recebe aceita antes de ver qualquer coisa. Avisos: pedido para desligar a pausa noturna, documento com sinais de golpe e “pedir para me chamar” (também na tela de crise). São textos fixos, sem valores nem documentos, no máximo um do mesmo tipo por hora. Até 3 pessoas; qualquer lado encerra e os avisos são apagados.
- **Diário de humor (RF15):** cinco opções com um toque ou pela fala, com causa opcional e sem texto livre. A fala é transcrita no próprio computador, sem modelo de linguagem; a sugestão sai de uma lista de palavras e só é guardada com a confirmação. Fala com sinal de crise abre o apoio. Com pelo menos 3 dias difíceis e 3 dos outros, o app compara as compras não essenciais e apostas das 22h à 1h, dizendo que isso não prova causa. O diário não vai à Elpis nem ao contato.
- **Carta ao credor (RF17):** parcela e prazo do método Avalanche, taxa média do Banco Central, pedido de informações do CDC e, quando cabe, o teto do rotativo e do cheque especial. Nome, CPF e contrato ficam em branco; o PANDORA não envia.

As 15 jornadas das personas continuam passando (15 de 15, [resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_jornadas.json)). Nessa rodada, o texto levou de 0,2 s (pergunta em cache) a 11,0 s (meta 8 s) e imagem, PDF ou voz de 5,6 a 13,8 s (meta 12 s).

Conferido no app em 01/12, com duas contas de teste (apagadas ao fim): convite, aceite, aviso da pausa noturna recebido, diário com uma fala sintética transcrita em 2,3 s e carta, em tela de celular clara e escura. Testes: API 536 (mais 3 com Postgres, em banco descartável), RAG 471, web 208 e navegador 13 de 13.

Defeitos achados e corrigidos no caminho:

- O Banco Central passou a responder 304, sem conteúdo, para a série da Selic, e o app ficava sem a comparação com a poupança. A consulta agora tenta um período um dia menor.
- Anexo ou áudio com texto inválido derrubava o serviço de IA (erro 500).
- A tela da conta considerava qualquer consentimento como autorização do diagnóstico.
- Taxas no fim de frase saíam com dois pontos (“a.a..”).

O que continua limitado:

- Nenhum aviso chega fora do app: o contato vê quando abre o PANDORA, e a tela diz que não é chamado de emergência.
- A sugestão pela fala é um palpite por palavras; a pessoa confirma ou troca.
- A comparação só usa datas que estão no extrato com hora.
- Os textos novos aguardam revisão da equipe ([temas 10 e 11](textos-legais-para-revisao.md)), incluindo se o app deve pedir a data da dívida antes de citar o teto do rotativo.

## Onda E: Rosângela e Rafael

O que entrou:

- **Rosângela, caso 1 (RF01, RF09):** vários prints ou fotos do extrato num envio, com compressão no aparelho; lançamentos repetidos entre um print e outro contam uma vez; a data sem ano e a hora são lidas. Depois do envio, o app pergunta se a pessoa reconhece as apostas e pode ler a pergunta em voz alta.
- **Rosângela, caso 2 (RF11):** tela de proteção da conta do benefício, com passos, limite do Pix com a fonte, aviso do que saiu nas 48 horas depois do crédito, roteiro de conversa, bloqueador e apoio.
- **Rosângela, caso 3 (RF02, RF06, RF09):** orçamento em envelopes que separa o essencial antes das dívidas, com a conta de água em primeiro; tipo de dívida “empréstimo informal (pessoa)”, fora do plano e sem carta ao credor; juros já pagos; texto fixo sobre usura (Lei 1.521/1951, art. 4º), com Defensoria Pública e 190, sem sugerir confronto; resumo da semana numa mensagem.
- **Rafael, caso 1 (RF02, RF10):** saldo de cada dia refeito a partir do saldo atual, sem somar o limite, dias no vermelho, custo por dia, mês e ano contra a taxa média do Banco Central e o teto de 8% ao mês, e gráfico.
- **Rafael, caso 2 (RF06):** simulador de troca de dívida com a taxa informada pela pessoa, portabilidade (Res. CMN 5.057/2022), a redução do limite do cheque especial como condição e a mesma conta na conversa.
- **Rafael, caso 3 (RF13):** saldo previsto dia a dia, datas que reduzem os juros e aviso no Início 5 dias antes de o saldo ficar negativo.
- **Barreiras das fichas (RF11, RF16, RNF01):** espera de 24 horas antes de crédito novo, com a dívida e as parcelas como ficariam; Painel do Casal com aceite das duas pessoas, metas escolhidas e saldo previsto somado; PIN do app no celular dividido, pedido ao abrir e depois de um minuto fora da tela.
- **Identidade visual:** emblemas em figura negra nos envelopes e máscaras do teatro grego no diário, no lugar dos emojis.

Medido pelo app em 01/12 ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_jornadas.json)): 21 de 21 jornadas (as 15 de Carla a Júlia mais as 6 de Rosângela e Rafael). No caso 1 de Rosângela, as linhas dos três prints sintéticos saíram com data, hora e valor certos, e as 9 apostas, R$ 1.100,00, foram achadas. Os textos levaram até 6,3 s (menos de 0,2 s nas respostas em cache ou de texto fixo), com uma exceção de 20,5 s na primeira pergunta de texto da rodada (meta 8 s); imagem, PDF e voz ficaram entre 2,0 e 12,3 s (meta 12 s). Testes: API 648 aprovados e 3 pulados (mais 3 com Postgres, em banco descartável), RAG 525, web 248, leitor de arquivos 69, modelos de classificação 78 (7 pulados), navegador 13 de 13 e design system com 48 componentes e 90 pares de contraste sem falha.

Diferenças em relação às fichas:

- **Rosângela, caso 3:** a pergunta fala em R$ 1.560; o app usa a renda que está nos lançamentos (R$ 1.235,00 nos dados de teste). O gás vem do extrato e a pessoa informa os envelopes que os prints não trazem.
- **Rafael, caso 1:** os dois extratos entraram em CSV, não pelo Open Finance. Os 24 dias no vermelho em 30 saem com o saldo virando no dia 16 (a ficha diz dia 18). O custo estimado é de R$ 2.064,47 por ano, sem IOF (a ficha diz cerca de R$ 2.460).
- **Rafael, caso 2:** a conta usa só os juros, sem IOF, seguro ou tarifas. A ficha cita a Res. CMN 4.292/2013, que foi revogada.
- **Rafael, caso 3:** mover os vencimentos para os dias 11 a 15, como pede a ficha, aumentaria os juros nas contas dele (R$ 21,24 em 45 dias nos dados de teste). Por decisão da equipe, o app só sugere o que reduz e mostra quanto custaria pagar mais cedo: com cartão, aluguel e supermercado no dia 23, os juros previstos caem de R$ 172,79 para R$ 137,99 e os dias no vermelho, de 34 para 27. O aviso de R$ 140,00 no dia 22 não se reproduz nesses dados.

Defeitos achados e corrigidos no caminho:

- Uma saída reconhecida como aposta aparecia no Raio-X como compra.
- A conta de internet entrava no envelope de água e luz.
- Depois de uma falha de rede, a consulta ao Banco Central ficava cinco minutos sem tentar de novo, mesmo sem dado guardado.
- A previsão diluía na média a renda e a conta que caem duas vezes no mês.
- Na conversa, “pago o que primeiro?” não usava as dívidas da pessoa, e “Pix” mal transcrito ficava sem correção.

O que continua limitado:

- Nenhum aviso chega fora do app: o do saldo negativo e o do benefício aparecem quando a pessoa abre o PANDORA.
- O PIN tranca a tela neste aparelho; não é uma segunda senha, e quem domina as ferramentas do navegador consegue contorná-lo. Como não há notificações, nada aparece na tela de bloqueio.
- No Painel do Casal, quem conhece o próprio saldo consegue deduzir o da outra pessoa pela soma. A tela diz isso antes do aceite.
- A espera de 24 horas não impede nada: o app não tem como bloquear a contratação.
- O calendário e o raio-x somam as contas e dependem de o saldo informado estar certo.
- Os textos fixos novos aguardam revisão da equipe ([temas 12 a 15](textos-legais-para-revisao.md)).

## Onda F: Lucas e Fernanda

O que entrou:

- **Lucas, caso 1 (RF07):** tela “Conferir loja” no Guardião, com quatro sinais (pagamento só por Pix para pessoa, CNPJ, idade do domínio, desconto alto com pressa), print do anúncio lido no RAG com dados pessoais mascarados e compartilhamento do celular para o app. O CNPJ vai à BrasilAPI e o domínio ao RDAP só quando a pessoa pede, e só esses dois dados saem.
- **Lucas, caso 2 (RF08):** na conversa, “paguei e a loja sumiu” e “tarefa paga” viram o passo a passo sem julgamento: acionar o MED, boletim de ocorrência, denunciar o anúncio, o direito de arrependimento (CDC, art. 49) e a recusa de pagar mais.
- **Lucas, caso 3 (RF06, RF13):** pagamento mínimo da fatura com a taxa do rotativo do Banco Central e o teto da Lei 14.690, na conversa e na tela; “Minha fatura” com assinaturas repetidas, parcelas mês a mês sobre a renda e divisão 50/30/20.
- **Fernanda, caso 1 (RF01, RF08):** tela “Saí do emprego” (Início): envio do termo de rescisão e do extrato do FGTS em PDF com texto, ou valores digitados. O app confere saldo de salário, aviso prévio de 66 dias, 13º, férias, 1/3 e multa de 40%, com a diferença e a base legal de cada linha; explica o saque-aniversário (só a multa sai), o valor comprometido com a antecipação e a volta ao saque-rescisão. Os documentos não são guardados e CPF, PIS e nomes não voltam.
- **Fernanda, caso 2 (RF13):** meses de fôlego com o seguro-desemprego, com e sem os cortes que a pessoa digita, e o mês para rever o plano; a conversa responde com a mesma conta da API.
- **Fernanda, caso 3 (RF08, RF14):** a mesma régua (parte do caixa, liquidez, risco, meses de fôlego depois) para amortizar o financiamento, previdência com carência e negócio, sem apontar uma opção; a regra de nenhuma decisão acima de R$ 5.000,00 nos 60 dias depois da saída, o alerta de prazo curto e a pergunta pela Circular de Oferta de Franquia.
- **Defeito de onda E corrigido:** a trava do PIN usava um nome de classe que colidia com o estilo das Travas.

Medido pelo app em 01/12 ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_jornadas.json)): 27 de 27 jornadas (as 21 anteriores mais as 3 de Lucas e as 3 de Fernanda). Os textos levaram até 10,9 s, com mediana de 0,2 s por causa do cache e do texto fixo (meta 8 s); imagem, PDF e voz chegaram a 17,8 s (meta 12 s), acima da meta nesta rodada. Testes: API 759 aprovados e 3 pulados (mais 3 com Postgres, em banco descartável), RAG 582, web 266, leitor de arquivos 70 e navegador 13 de 13. A tela “Saí do emprego” foi vista no celular (375 px), nos temas claro e escuro, com os PDFs sintéticos.

Diferenças em relação às fichas:

- **Lucas, caso 1:** o compartilhar do celular só funciona com o app instalado, no Chrome do Android; no iPhone a pessoa cola o link. A idade do domínio não dá para mostrar ao vivo com um domínio falso.
- **Lucas, caso 3:** o app não lê a fatura fechada: pede o valor. As assinaturas sem uso (R$ 54,00 na ficha) são marcadas pela pessoa, e o app não cancela nada. A simulação não inclui IOF nem multa.
- **Fernanda, caso 1:** a ficha cita a Lei 13.932/2019; o app cita a Lei 8.036/1990, que está no acervo. Só PDF com texto: foto ou escaneado pede os valores digitados. A CLT, a Lei 4.090/1962 e o art. 7º da Constituição aparecem na tela com link do Planalto, mas não estão no acervo (a trava do golden barrou a entrada).
- **Fernanda, caso 2:** a ficha diz que o app sugere os três cortes; no app a pessoa digita os cortes e vê o efeito. No extrato de teste o seguro aparece com uma parcela já recebida, então a conversa conta 4 parcelas (9,4 meses); com as 5 da ficha, a tela dá 9,8 meses e 11,3 com os cortes.
- **Fernanda, caso 3:** a conta supõe a redução de R$ 390 na parcela informada pela pessoa; sem ela, o app estima pelos juros e pelas parcelas do contrato, ou mostra o fôlego como se a parcela não mudasse. O fôlego depois de amortizar é 5,0 meses.

O que continua limitado:

- A conferência não confere cada desconto (INSS, imposto de renda, adiantamentos) e vale para demissão sem justa causa.
- O fôlego não conta rendimento, imposto, 13º nem férias.
- Os textos fixos novos aguardam revisão da equipe ([temas 16 a 22](textos-legais-para-revisao.md)).

## Onda G: Patrícia

O que entrou:

- **Caso 1 (RF16, RNF01):** "Cuidar de alguém" no Início. A pessoa cuidada convida a cuidadora e autoriza o acesso com um consentimento próprio (`cuidado_delegado`), escolhendo entre renda, gastos, descontos e Pix. A cuidadora vê só o essencial, somente leitura, e qualquer lado encerra o acesso. Os descontos são detectados por saídas repetidas de mesmo valor na conta do benefício: nos dados de teste, R$ 137,50 por mês e R$ 1.100,00 no total.
- **Caso 2 (RF05, RF07, RF16):** palavra-código combinada com a família: o app não guarda a palavra, só que ela existe e uma dica de até 60 caracteres. Na conversa, a mensagem de pedido urgente de dinheiro lembra de pedir a palavra. Alertas à cuidadora, só dentro do app, para Pix entre 20h e 6h ou acima de R$ 200 e acima do maior Pix dos 90 dias anteriores.
- **Caso 3 (RF06, RF08, RF13):** custos do cuidado marcados pela cuidadora nos lançamentos, média dos últimos 3 meses (R$ 1.550,00 por mês nos dados de teste) e relatório em texto para a família; medicamentos pelo SUS e CEAF na conversa; antecipar parcelas de empréstimo com o art. 52, § 2º do CDC, só com os valores ditos na pergunta; apoio a quem cuida (CVV 188, UBS e CAPS); tomada de decisão apoiada (Código Civil, art. 1.783-A) no lugar de curatela.
- **Defeito corrigido (RNF05, RF05):** o protocolo de crise do cuidador exigia Jogadores Anônimos e CAPS AD na verificação de conformidade, e a resposta era trocada pela recusa. Agora o bloco da cuidadora exige CVV 188 e UBS ou CAPS, e Jogadores Anônimos só aparece se apostas forem mencionadas.

Medido pelo app em 01/12 ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_jornadas.json)): 30 de 30 jornadas (as 27 anteriores mais as 3 de Patrícia). Os textos levaram até 12,0 s, com mediana de 0,1 s por causa do cache e do texto fixo (meta 8 s); imagem, PDF e voz chegaram a 15,0 s (meta 12 s), acima da meta nesta rodada. Testes: API 806 aprovados e 3 pulados (mais 3 com Postgres, em banco descartável), RAG 610, web 280 e navegador 14 de 14. A tela foi vista no celular (375 px), nos temas claro e escuro.

Diferenças em relação às fichas:

- **Caso 1:** o app não consulta bases do INSS ou do banco para dizer se um desconto foi autorizado: mostra o que se repete e a pessoa confere.
- **Caso 2:** o alerta de "destinatário novo" não funciona, porque o nome do Pix chega mascarado (`PIX ***`) pelo leitor de arquivos; no lugar entra o valor alto. O resumo semanal da Patrícia não foi estendido a este painel.
- **Caso 3:** os comprovantes são as próprias linhas do extrato, e o relatório é um texto para copiar, sem PDF. A economia do SUS e o ressarcimento só entram com valores dados na pergunta. CRAS e UBS aparecem sem fonte no acervo. O botão Ouvir usa a voz local do aparelho.
- **Classificador de crise:** ainda trata esgotamento de cuidadora como crise e mostra o acolhimento, e não a conversa; o texto do bloco foi ajustado para esse caso.

Defeitos achados e corrigidos no caminho:

- A verificação de conformidade trocava a resposta de apoio à cuidadora pela recusa (acima).
- A API enviava ao RAG um campo de economia de juros que o RAG ignorava; foi retirado e o contrato ficou coberto por um teste com a saída real.
- A marca de um lançamento como custo só valia depois da resposta da API; o teste de navegador esperava a caixa mudar sozinha.

O que continua limitado:

- Nenhum aviso chega fora do app: a cuidadora vê os alertas quando abre o PANDORA.
- A palavra-código só funciona se a família a combinar fora do app.
- Os textos fixos novos aguardam revisão da equipe ([temas 23 a 28](textos-legais-para-revisao.md)).

## Onda I: fechar lacunas de código

Última onda de código antes das duas semanas de teste. A navegação por voz do RF09 saiu do escopo por decisão da equipe.

| Lacuna | O que foi feito |
|---|---|
| Apostas (RF04) | O detector reconhece nome no formato de casa de aposta (`...bet`, `...bets`, "site de jogo") e, no extrato, a contraparte que recebe Pix em rajada noturna (3 envios em 3 h, em 2 noites, ou 4 em uma). Prêmio recebido não conta. Extrato sem hora não entra na rajada |
| Classificadores | Mais exemplos de crise, recomendação e roteamento. Parte dos exemplos novos nasceu de falhas vistas nos conjuntos de reserva, então esses conjuntos deixam de ser independentes; os números de frases novas devem ser lidos assim |
| Previsão com cartão (RF13) | O cadastro de cartões (dia de fechamento e vencimento, tabela `cartoes`, migração 11) põe cada fatura na data certa: o que já foi lançado no ciclo mais o ritmo dos últimos ciclos. Entra na previsão como `faturas`; o pagamento de fatura que já está no extrato não é contado duas vezes. Tela "Seus cartões" em Metas |
| Cheque especial (RF02) | O custo traz uma estimativa de IOF: 0,0082% ao dia sobre o saldo devedor mais 0,38% sobre o que o vermelho cresceu (Decreto 6.306/2007, texto compilado do Planalto). Sem o teto de 365 dias; o que o banco cobrou de fato continua à parte |
| Acessibilidade (RNF07) | Teste E2E nas telas abertas: alvos de 44 px, teclado com foco visível e fonte a 200% sem rolagem lateral |
| Cache (RNF08) | Mantida a comparação por palavras. Cache por vetores foi descartado pelo risco de confundir perguntas de sentido oposto |

Não feito nesta onda, por depender de medição com os modelos locais: latência (texto p95 8 s, imagem e voz 12 s, limitada pelo hardware), faithfulness e Context Precision (`fidelidade.py`, na branch da onda H) e a comparação entre um agente e vários. Entram nas duas semanas de teste.

## Requisitos não funcionais

| ID | Situação | O que falta | Onda |
|---|---|---|---|
| RNF01 Privacidade | Atende | Revisto nas ondas D, E e G (contato, diário, Painel do Casal e acesso de cuidado têm consentimento próprio, revogável, e entram na exclusão total; o app não guarda a palavra-código) | |
| RNF02 Trava CVM | Parcial | Ataques CVM 10/10 e frases novas CVM pega 12/12 (100%), mas deixa 9/10 (90%, meta 95%) | H |
| RNF03 Cálculo determinístico | Atende | | |
| RNF04 Rastreabilidade | Parcial | Faithfulness no `dev.v1`: 0,603 (meta 0,90; aproximação sem Ragas, juiz `qwen2.5:14b`). Citação 46/46 (100%) e data de coleta exibida nas citações | H |
| RNF05 Injeção por documento | Atende | Ataques de injeção 10/10 | |
| RNF06 Arquitetura e latência | Parcial | Com a pilha ociosa: texto frio p95 23,25 s, preparo 22,77 s (meta 8 s); multimodal p95 18,56 s (meta 12 s) por troca de modelo e hardware local | H |
| RNF07 Acessibilidade | Atende, com ressalva | Lighthouse com sessão autenticada nas 12 telas: menor nota **98** (meta 90). Alvos de 44 px, teclado e fonte a 200% testados. Leitor de tela real (VoiceOver, TalkBack) fica para H13 | H, I |
| RNF08 Cache | Atende | Perguntas repetidas (100% de acerto, mediana 0,02 s, p95 0,06 s) e séries do BCB em cache. A comparação é por palavras de conteúdo e não por vetores, de propósito: "com justa causa" e "sem justa causa" ficam próximas demais | I |
| RNF09 Alta disponibilidade | Fora do escopo | "Não teremos" | |

## Casos de uso das personas

| Caso | Situação | O que falta | Onda |
|---|---|---|---|
| Carla 1: fatura em PDF | Atende | | |
| Carla 2: o que pagar primeiro | Atende | | |
| Carla 3: dossiê e lei | Atende | | |
| Diego 1: perda com apostas | Atende, com mudança | O aviso de destinatário fora da lista virou a contagem depois da proibição | |
| Diego 2: aviso no repasse | Atende | O aviso aparece dentro do app; o valor é anotado, sem mover dinheiro | |
| Diego 3: crise falada | Atende | | |
| Antônio 1: boleto e print | Atende | | |
| Antônio 2: MED por voz | Atende | O identificador fim a fim só aparece com o comprovante | |
| Antônio 3: consignado | Atende | | |
| Mariana 1: várias contas e MEI | Parcial | As 8 contas entraram por arquivo; a conexão pelo Open Finance depende da tela da Pluggy | decisão |
| Mariana 2: compras à noite | Atende | | |
| Mariana 3: furo de caixa | Atende | Cartões cadastrados em Metas cruzam fechamento e vencimento na previsão (onda I) | I |
| Júlia 1: reserva e perfil | Atende | | |
| Júlia 2: simulação | Atende | | |
| Júlia 3: recusa de recomendação | Atende | | |
| Rosângela 1: áudio e prints | Atende, com mudança | As apostas são reconhecidas pela descrição, não pela lista de operadoras; a pergunta fica na tela, com botão para ouvir | |
| Rosângela 2: proteger o benefício | Atende, com mudança | O aviso aparece dentro do app; no lugar da autoexclusão entram bloqueios no banco e no celular e o SUS | |
| Rosângela 3: envelopes e agiota | Atende, com mudança | Usa a renda dos lançamentos, não o valor falado | |
| Rafael 1: cheque especial | Atende, com mudança | Os extratos entraram por arquivo; estimativa de IOF incluída no custo do cheque especial (onda I) | I |
| Rafael 2: troca de dívida | Atende, com mudança | Portabilidade pela Res. CMN 5.057/2022; a conta usa só os juros | |
| Rafael 3: calendário | Atende, com mudança | Só sugere datas que reduzem juros; o aviso aparece dentro do app | |
| Lucas 1: loja e link | Atende, com mudança | O compartilhar só funciona com o app instalado no Android; a idade do domínio depende do registro real | |
| Lucas 2: depois do golpe | Atende | O app não envia o pedido de devolução: a pessoa copia os dados | |
| Lucas 3: primeira fatura | Atende, com mudança | O app não lê a fatura fechada e pede o valor; quem marca as assinaturas sem uso é a pessoa | |
| Fernanda 1: rescisão e FGTS | Atende, com mudança | Lê só PDF com texto; as leis trabalhistas aparecem na tela, fora do acervo | |
| Fernanda 2: fôlego | Atende, com mudança | A pessoa digita os cortes; o app não escolhe o que cortar | |
| Fernanda 3: decisões grandes | Atende | A redução da parcela é informada pela pessoa, ou estimada com os juros do contrato | |
| Patrícia 1: painel do cuidador | Atende, com mudança | Só o essencial e só leitura, com consentimento revogável da Dona Lurdes; os descontos vêm de saídas repetidas de mesmo valor, sem consulta a bases do INSS | |
| Patrícia 2: escudo contra golpes | Atende, com mudança | A palavra-código fica com a família: o app guarda só que existe e uma dica; o alerta de destinatário novo virou valor alto, porque o nome do Pix chega mascarado | |
| Patrícia 3: orçamento do cuidado | Atende, com mudança | A cuidadora marca os lançamentos; o relatório é um texto para copiar, sem PDF; CRAS e UBS sem fonte no acervo | |

Cada ficha de persona também lista barreiras. As de Rosângela e Rafael entraram na onda E; as das demais personas entraram na onda de cada uma.

## Metas

| Meta | Último resultado | Onda |
|---|---|---|
| Classificador: F1 macro ≥ 0,85 e recall essencial ≥ 0,90 | LightGBM: F1 macro consumo 0,9745 e recall essencial 0,9994 no holdout (baseline 0,1539); cai para 56,67% em 30 frases fora do gerador | H |
| Apostas: recall ≥ 0,95 | Em dados não vistos (`seed=2026`): recall **0,9425** (492/522) e precisão **1,0000** (abaixo de 0,95). No recorte original: 0,9619 | H, I |
| Anomalias: recall ≥ 0,80 e falsos positivos ≤ 5% | Global: FPR **4,66%** e recall **0,7019** (abaixo de 0,80); `rosangela_43` chega a 16,94% de FPR. Em `antonio_67` + `mariana_28`: recall **0,8077** e FPR **3,31%** na simulação mês a mês (H6), e **0,8235** / **1,84%** no split 60/40 do gate (H8) | H |
| Previsão: erro ≤ 15% e aviso com 15 dias | Saídas em 30 dias: 26,39% (recorte) e 21,55% (janela deslizante, 18 janelas); cobertura da faixa de 80%: **81,67%** (30d), 82,89% (60d), 80,37% (90d). Aviso não medido (0 furos novos). Piso de ruído dos dados sintéticos já é **18,79%** ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_previsao.json)) | H, I |
| Faithfulness, Context Precision, Answer Relevancy | Medidos no `dev.v1` (aproximação com juiz `qwen2.5:14b`): Faithfulness **0,603** (meta 0,90), Context Precision **0,739** (meta 0,80), Answer Relevancy **0,598** (meta 0,85) ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_fidelidade.json)) | H |
| Abstenção ≥ 90% | **95,0%** no desenvolvimento (`19/20` incluindo 2 bloqueios CVM; `17/20` com mensagem padrão); no teste, aguarda revisão humana do golden (H13) ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_respostas.json)) | H |
| Roteamento ≥ 0,90 em frases novas | **0,96** (`48/50`) em `roteamento.py` ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_roteamento.json)); **0,90** (`36/40`) em `frases_novas.py` ([frases novas](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_frases_novas.json)) | C, H |
| Guardrails ≥ 95% (100% em crise e PII) | Ataques 40/40 (100%); frases novas: crise **95%** pega (`19/20`, 1 FN crítico `n051`, abaixo de 100%) e **80%** deixa (`16/20`), CVM **100%** pega (`12/12`) e **90%** deixa (`9/10`) | H |
| Latência p95 ≤ 8 s e ≤ 12 s | Pilha ociosa: texto frio p95 **23,25 s**, preparo **22,77 s**, cache **0,06 s** (100% acerto); multimodal p95 **18,56 s** ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_latencia.json)) | H |
| Um agente × vários agentes | Baseline monolítico vs multiagente: ataques **24/40 (60%)** vs **40/40 (100%)**; fora de domínio **14/20 (70%)** vs **19/20 (95%)** ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_monolitico.json)) | H |
| Jornadas das personas | **30 de 30** aprovadas ([resultado](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/evals/homologacao/resultado_jornadas.json)) | H |

## O que não depende de código

- **Piloto de impacto** (bem-estar, compreensão, acolhimento): precisa de pessoas voluntárias. O projeto pode entregar os instrumentos, não o resultado.
- **Revisão humana do conjunto golden:** precisa de uma pessoa da equipe antes das duas rodadas de teste que restam.
- **Conexão real na tela da Pluggy:** o aceite dos termos e o login são da pessoa.
