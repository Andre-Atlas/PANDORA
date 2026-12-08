# Textos legais fixos para revisão

Respostas que o app escreve sem o modelo de linguagem, porque ele errava ou podia errar mesmo com a fonte certa. Cada uma só aparece quando os trechos citados estão no acervo; sem eles, há recusa. O código está em `services/rag/src/pandora_rag/generate/revisadas.py`.

Os temas 5 a 8 acompanham outras respostas (crise, recusa de recomendação, simulação). Neles, o parágrafo sem o trecho citado fica de fora, e a seção some quando falta o trecho essencial. O código está em `services/rag/src/pandora_rag/agents/secoes_fixas.py`. O tema 9 é uma orientação da tela, sem citação.

O tema 13 trata do empréstimo informal: resposta fixa (`revisadas.py`), seção que acompanha o orçamento de quem tem essa dívida (`secoes_fixas.py`) e o alerta da API (`apps/api/src/pandora_api/dominio/divida.py`).

O tema 14 é a resposta fixa de quando alguém de casa mexe no dinheiro (`revisadas.py`).

O tema 15 é a troca de dívida: a seção da conversa (`secoes_fixas.py`) e a tela (`apps/web/components/dividas/TrocaDeDivida.tsx`).

Os temas 16 e 17 são sobre loja falsa: a resposta fixa da conversa (`revisadas.py`) e os textos da tela “Conferir loja” (`apps/api/src/pandora_api/dominio/loja.py`).

O tema 18 reúne o que se diz depois de um golpe (seções de `secoes_fixas.py` e o roteiro de devolução em `agents/tools.py`). O tema 19 é o pagamento mínimo da fatura: a seção da conversa (`secoes_fixas.py`) e a tela (`apps/web/components/dividas/MinhaFatura.tsx`).

Os temas 23 a 28 são de quem cuida de uma pessoa idosa (persona 10): os descontos no benefício, a ligação pedindo Pix, o custo do cuidado, antecipar parcelas, o apoio a quem cuida (todos em `secoes_fixas.py`) e os textos da tela “Cuidar de alguém” (`apps/api/src/pandora_api/dominio/cuidado.py`).

Os temas 20 a 22 são de quem saiu do emprego: o fôlego e a comparação de decisões na conversa (`secoes_fixas.py`) e a conferência da rescisão na tela “Saí do emprego” (`apps/api/src/pandora_api/dominio/rescisao.py`). A pergunta sobre o FGTS que não sai, sem citar a modalidade, entra no tema 2 (`revisadas.py`).

O tema 12 é o texto da tela de proteção da conta (`apps/web/components/guardiao/ProtegerConta.tsx`), com a citação mostrada ao lado.

Os temas 10 e 11 são textos da API: a carta ao credor (`apps/api/src/pandora_api/dominio/contraproposta.py`) e os avisos ao contato de confiança (`apps/api/src/pandora_api/dominio/vinculo.py`). Neles a citação é escrita no próprio texto e o app não confere o trecho na hora.

Gerado em 01/12/2026 com as respostas do serviço (temas 1 a 4 e 14) e com o código sobre o acervo coletado (temas 5 a 8, 10, 11 e 20 a 27). **Situação: aguardando revisão da equipe** (preencher o nome e a data em cada tema).

## 1. Apostas: é permitido apostar?

- **Quando responde:** A pergunta fala de aposta e de permissão ou proibição na mesma frase.
- **Pergunta usada:** As apostas on-line são permitidas no Brasil?
- **Revisão:** pendente

### Texto

> Não. Desde 25 de setembro de 2026 é proibido explorar, oferecer, intermediar e anunciar apostas de quota fixa no Brasil, tanto as esportivas quanto os jogos on-line, mesmo quando o site é de fora do país (Medida Provisória 1.394/2026, art. 1º) [1]. As outras loterias autorizadas por lei continuam.
>
> Bancos e instituições de pagamento não podem processar transações destinadas a essas apostas, salvo para encerrar as operações e devolver dinheiro a quem apostou (art. 14) [2].
>
> A medida vale desde a publicação, mas ainda depende de votação no Congresso. Se um site continuar pedindo dinheiro, não envie Pix, TED nem boleto.
>
> Se parar está difícil, o SUS atende de graça nas unidades básicas de saúde, nos CAPS e por teleatendimento no aplicativo Meu SUS Digital [3] [4].

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Medida Provisória 1.394/2026 (Proibição das apostas de quota fixa), Art. 1** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1394.htm))

Ressalva: Medida provisória em vigor desde 25/09/2026. Depende de votação no Congresso, com prazo até 04/03/2027.

```text
Art. 1º Ficam proibidas, no território nacional, a exploração, a oferta, a intermediação e a publicidade de loterias de aposta de quota fixa, em meio físico ou virtual, inclusive quando realizadas por agente sediado no exterior que as ofereça a pessoa localizada no território nacional.
§ 1º A proibição de que trata o caput abrange as apostas sobre eventos reais de temática esportiva e sobre evento
```

**[2] Medida Provisória 1.394/2026 (Proibição das apostas de quota fixa), Art. 14** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1394.htm))

Ressalva: Medida provisória em vigor desde 25/09/2026. Depende de votação no Congresso, com prazo até 04/03/2027.

```text
Art. 14. Ressalvadas as transações necessárias ao encerramento das operações e à restituição de valores aos apostadores, é vedado às instituições financeiras, às instituições de pagamento e aos instituidores e aos demais participantes de arranjos de pagamento, inclusive de pagamento instantâneo, processar, liquidar ou viabilizar transações destinadas a loterias de aposta de quota fixa, conforme re
```

**[3] Ministério da Saúde: riscos das apostas on-line e atendimento no SUS** ([fonte](https://www.gov.br/saude/pt-br/assuntos/noticias/2026/outubro/campanha-do-ministerio-da-saude-orienta-sobre-riscos-das-apostas-online-e-atendimento-disponivel-no-sus))

```text
Na rede presencial, a UBS é uma das portas de entrada para acolhimento e avaliação inicial. Quando necessário, o usuário pode ser encaminhado a um Centro de Atenção Psicossocial (CAPS) ou a outros serviços da RAPS.
Orientações para prevenção
A campanha também recomenda medidas para reduzir a exposição a conteúdos relacionados às apostas, como deixar de seguir perfis que os divulgam, evitar clicar
```

**[4] Ministério da Saúde: riscos das apostas on-line e atendimento no SUS** ([fonte](https://www.gov.br/saude/pt-br/assuntos/noticias/2026/outubro/campanha-do-ministerio-da-saude-orienta-sobre-riscos-das-apostas-online-e-atendimento-disponivel-no-sus))

```text
Desde março deste ano, o SUS oferece atendimento remoto para pessoas com problemas relacionados a jogos e apostas, além de familiares e integrantes da rede de apoio. O serviço é gratuito e sigiloso e pode ser acessado pelo aplicativo ou pela versão web do Meu SUS Digital, com login pela conta gov.br.
Na página inicial, o usuário deve acessar “ Miniapps ”, selecionar a opção “Problemas com jogos de
```

## 2. Saque-aniversário e demissão

- **Quando responde:** A pergunta fala de saque-aniversário e de demissão. Não vale para justa causa.
- **Pergunta usada:** Fui demitida sem justa causa e optei pelo saque-aniversário. Posso sacar o saldo do FGTS?
- **Revisão:** pendente

### Texto

> Quem está no saque-aniversário e é demitido sem justa causa não saca o saldo da conta do FGTS por causa da demissão (Lei 8.036/1990, art. 20-A, § 2º, que deixa de fora o inciso I do art. 20) [1] [2].
>
> O que a demissão libera é a multa rescisória depositada pelo empregador (art. 20-D, § 7º) [3], que é de 40% dos depósitos feitos durante o contrato (art. 18, § 1º) [4].
>
> Dá para pedir a volta ao saque-rescisão, mas a mudança só vale a partir do primeiro dia do 25º mês depois do pedido, e desde que não exista antecipação do saque-aniversário contratada (art. 20-C, § 1º) [5].
>
> Confira no extrato do FGTS quanto do seu saldo está comprometido com antecipação.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Lei 8.036/1990 (FGTS consolidado, com o saque-aniversário incluído pela Lei 13.932/2019), Art. 20-A** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8036consol.htm))

```text
II - para a sistemática de saque-aniversário, as previstas no art. 20 desta Lei, à exceção das estabelecidas nos incisos I, I-A, II, IX e X do caput do referido artigo.
```

**[2] Lei 8.036/1990 (FGTS consolidado, com o saque-aniversário incluído pela Lei 13.932/2019), Art. 20** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8036consol.htm))

```text
I - despedida sem justa causa, inclusive a indireta, de culpa recíproca e de força maior;
I-A - extinção do contrato de trabalho prevista no art. 484-A da Consolidação das Leis do Trabalho (CLT), aprovada pelo Decreto- Lei n o 5.452, de 1 o de maio de 1943 ;
II - extinção total da empresa, fechamento de quaisquer de seus estabelecimentos, filiais ou agências, supressão de parte de suas atividades,
```

**[3] Lei 8.036/1990 (FGTS consolidado, com o saque-aniversário incluído pela Lei 13.932/2019), Art. 20-D** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8036consol.htm))

```text
§ 7º Na hipótese de despedida sem justa causa, o trabalhador que optar pela sistemática saque-aniversário também fará jus à movimentação da multa rescisória de que tratam os §§ 1º e 2º do art. 18 desta Lei.
```

**[4] Lei 8.036/1990 (FGTS consolidado, com o saque-aniversário incluído pela Lei 13.932/2019), Art. 18** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8036consol.htm))

```text
§ 1º Na hipótese de despedida pelo empregador sem justa causa, depositará este, na conta vinculada do trabalhador no FGTS, importância igual a quarenta por cento do montante de todos os depósitos realizados na conta vinculada durante a vigência do contrato de trabalho, atualizados monetariamente e acrescidos dos respectivos juros.
§ 2º Quando ocorrer despedida por culpa recíproca ou força maior, r
```

**[5] Lei 8.036/1990 (FGTS consolidado, com o saque-aniversário incluído pela Lei 13.932/2019), Art. 20-C** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8036consol.htm))

```text
§ 1º Caso o titular solicite novas alterações de sistemática será observado o seguinte:
I - a alteração será efetivada no primeiro dia do vigésimo quinto mês subsequente ao da solicitação, desde que não haja cessão ou alienação de direitos futuros aos saques anuais de que trata o § 3º do art. 20-D desta Lei;
II - a solicitação poderá ser cancelada pelo titular antes da sua efetivação; e
III - na h
```

## 3. Penhora de salário

- **Quando responde:** A pergunta fala de penhora ou bloqueio de salário, aposentadoria ou pensão.
- **Pergunta usada:** Podem penhorar meu salário por dívida?
- **Revisão:** pendente

### Texto

> A regra é que salário, aposentadoria e pensão não podem ser penhorados (Código de Processo Civil, art. 833, IV) [1].
>
> A própria lei abre duas exceções: dívida de pensão alimentícia e o que passar de 50 salários mínimos por mês (art. 833, § 2º) [2].
>
> Há decisão judicial que autorizou bloquear parte do salário por outra dívida, preservando o sustento da pessoa, em um caso julgado ainda sob o código anterior [3]. Cada caso é analisado pela Justiça.
>
> Isso trata de penhora pela Justiça. Desconto que você autorizou, como o consignado, segue outras regras.
>
> Se bloquearam seu dinheiro, procure a Defensoria Pública ou um advogado e leve os comprovantes de que é salário.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Código de Processo Civil (Lei 13.105/2015), Art. 833** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13105.htm))

```text
IV - os vencimentos, os subsídios, os soldos, os salários, as remunerações, os proventos de aposentadoria, as pensões, os pecúlios e os montepios, bem como as quantias recebidas por liberalidade de terceiro e destinadas ao sustento do devedor e de sua família, os ganhos de trabalhador autônomo e os honorários de profissional liberal, ressalvado o § 2º ;
V - os livros, as máquinas, as ferramentas,
```

**[2] Código de Processo Civil (Lei 13.105/2015), Art. 833** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13105.htm))

```text
§ 2º O disposto nos incisos IV e X do caput não se aplica à hipótese de penhora para pagamento de prestação alimentícia, independentemente de sua origem, bem como às importâncias excedentes a 50 (cinquenta) salários-mínimos mensais, devendo a constrição observar o disposto no art. 528, § 8º , e no art. 529, § 3º .
§ 3º Incluem-se na impenhorabilidade prevista no inciso V do caput os equipamentos,
```

**[3] Produto 2 – Cenário Superendividamento no Brasil e no Mundo** ([fonte](https://www.gov.br/mj/pt-br/assuntos/seus-direitos/consumidor/defesadoconsumidor/Biblioteca/editais/produto_2__cenario_do_superendividamento.pdf/@@download/file))

```text
tornou-se legal o bloqueio on line de valores depositados na conta corrente do executado, ainda que se trate de conta salário, desde que em percentual razoável - limitado a 30% do saldo existente na conta - a fim de não comprometer a dignidade de seu sustento.
Dessa forma determinaram o desbloqueio imediato da penhora judicial realizada na conta corrente do agravante, José Galvão Diniz Filho no va
```

## 4. Penhora da casa própria

- **Quando responde:** A pergunta fala de penhora ou perda da própria moradia.
- **Pergunta usada:** Podem penhorar a minha casa por dívida de cartão?
- **Revisão:** pendente

### Texto

> A casa própria onde a família mora não pode ser penhorada para pagar dívida (Lei 8.009/1990, art. 1º) [1].
>
> A lei abre exceções: o financiamento usado para comprar ou construir o imóvel; pensão alimentícia; impostos, taxas e contribuições do próprio imóvel; hipoteca da casa dada como garantia; fiança em contrato de aluguel; e imóvel comprado com dinheiro de crime ou cobrança de condenação criminal (art. 3º) [2].
>
> Isso trata de penhora pela Justiça. Antes de dar a casa como garantia de um empréstimo, procure a Defensoria Pública.
>
> Se citaram a sua casa em um processo, procure a Defensoria Pública ou um advogado.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Lei 8.009/1990 (Impenhorabilidade do bem de família), Art. 1** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8009.htm))

```text
Art. 1º O imóvel residencial próprio do casal, ou da entidade familiar, é impenhorável e não responderá por qualquer tipo de dívida civil, comercial, fiscal, previdenciária ou de outra natureza, contraída pelos cônjuges ou pelos pais ou filhos que sejam seus proprietários e nele residam, salvo nas hipóteses previstas nesta lei.
Parágrafo único. A impenhorabilidade compreende o imóvel sobre o qual
```

**[2] Lei 8.009/1990 (Impenhorabilidade do bem de família), Art. 3** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8009.htm))

```text
Art. 3º A impenhorabilidade é oponível em qualquer processo de execução civil, fiscal, previdenciária, trabalhista ou de outra natureza, salvo se movido:
II - pelo titular do crédito decorrente do financiamento destinado à construção ou à aquisição do imóvel, no limite dos créditos e acréscimos constituídos em função do respectivo contrato;
III – pelo credor da pensão alimentícia, resguardados os
```

## 5. Proteção contra apostas, junto da resposta de crise

- **Quando aparece:** A pessoa está em crise e a mensagem ou o histórico dela envolve apostas. Entra depois do apoio (CVV 188), nunca no lugar dele.
- **Revisão:** pendente

### Texto

> **COMO SE PROTEGER DAS APOSTAS**
>
> - As apostas on-line estão proibidas no Brasil desde 25/09/2026: nenhum site pode oferecer aposta de quota fixa (MP 1.394/2026, art. 1º) [1]. Se um site ainda pedir dinheiro, não envie Pix, TED nem boleto.
>
> - Bancos não podem processar pagamentos para essas apostas, só o que for para encerrar e devolver dinheiro a quem apostou (art. 14) [2].
>
> - No aplicativo do banco, baixe o limite do Pix para a noite. Entre 20h e 6h há um teto de R$ 1.000,00 para pagamentos a outras pessoas físicas [3], e um aumento que você pedir só vale depois de pelo menos 24 horas (Resolução BCB 142/2021, art. 2º) [4].
>
> - A autoexclusão valia para as casas autorizadas, que perderam a autorização com a medida (art. 4º) [5]. Hoje a proteção está em bloquear no banco e no celular e em pedir apoio.
>
> - No celular, apague os aplicativos e atalhos de aposta.
>
> - Nas redes sociais, deixe de seguir quem divulga apostas, não clique nem compartilhe essas publicações e marque que não tem interesse [6].
>
> - O SUS atende de graça e com sigilo pelo aplicativo Meu SUS Digital, você e quem convive com você [7].
>
> - No PANDORA, ligue a Pausa Noturna na aba Guardião.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Medida Provisória 1.394/2026 (Proibição das apostas de quota fixa), Art. 1** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1394.htm))

Ressalva: Medida provisória em vigor desde 25/09/2026. Depende de votação no Congresso, com prazo até 04/03/2027.

```text
Art. 1º Ficam proibidas, no território nacional, a exploração, a oferta, a intermediação e a publicidade de loterias de aposta de quota fixa, em meio físico ou virtual, inclusive quando realizadas por agente sediado no exterior que as ofereça a pessoa localizada no território nacional.
§ 1º A proibição de que trata o caput abrange as apostas sobre eventos reais de temática esportiva e sobre evento
```

**[2] Medida Provisória 1.394/2026 (Proibição das apostas de quota fixa), Art. 14** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1394.htm))

Ressalva: Medida provisória em vigor desde 25/09/2026. Depende de votação no Congresso, com prazo até 04/03/2027.

```text
Art. 14. Ressalvadas as transações necessárias ao encerramento das operações e à restituição de valores aos apostadores, é vedado às instituições financeiras, às instituições de pagamento e aos instituidores e aos demais participantes de arranjos de pagamento, inclusive de pagamento instantâneo, processar, liquidar ou viabilizar transações destinadas a loterias de aposta de quota fixa, conforme re
```

**[3] Resolução BCB 142/2021 (Prevenção de fraudes em pagamentos: limite noturno do Pix), Art. 2** ([fonte](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=142))

Ressalva: A Resolução BCB 584/2026 altera esta norma a partir de 01/01/2027.

```text
I - limite máximo de R$1.000,00 (mil reais), por conta de depósitos ou de pagamento pré-paga, para o valor total das transações de pagamento realizadas no âmbito de um mesmo arranjo de pagamento no período das vinte horas às seis horas entre clientes pessoas naturais distintas, exceto empresários individuais; e
II - prazo mínimo de vinte e quatro horas para a efetivação do aumento de limites para 
```

**[4] Resolução BCB 142/2021 (Prevenção de fraudes em pagamentos: limite noturno do Pix), Art. 2** ([fonte](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=142))

Ressalva: A Resolução BCB 584/2026 altera esta norma a partir de 01/01/2027.

```text
II - prazo mínimo de vinte e quatro horas para a efetivação do aumento de limites para transações de pagamento a pedido do cliente, formalizado nos canais de atendimento eletrônicos disponibilizados pela instituição.
§ 1º As transações de pagamento citadas no caput contemplam:
I - transações realizadas no âmbito de arranjos de pagamento de transferência com emprego de instrumentos de pagamento com
```

**[5] Medida Provisória 1.394/2026 (Proibição das apostas de quota fixa), Art. 4** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1394.htm))

Ressalva: Medida provisória em vigor desde 25/09/2026. Depende de votação no Congresso, com prazo até 04/03/2027.

```text
Art. 4º As concessões, permissões e autorizações para exploração de loterias de aposta de quota fixa concedidas com fundamento na Lei nº 14.790, de 29 de dezembro de 202 3, serão extintas ao término do prazo de trinta dias, contado da data de publicação desta Medida Provisória, sem prejuízo do cumprimento das obrigações e das vedações previstas durante o período de transição de que trata o Capítul
```

**[6] Ministério da Saúde: riscos das apostas on-line e atendimento no SUS** ([fonte](https://www.gov.br/saude/pt-br/assuntos/noticias/2026/outubro/campanha-do-ministerio-da-saude-orienta-sobre-riscos-das-apostas-online-e-atendimento-disponivel-no-sus))

```text
A campanha também recomenda medidas para reduzir a exposição a conteúdos relacionados às apostas, como deixar de seguir perfis que os divulgam, evitar clicar ou compartilhar essas publicações e utilizar as ferramentas das redes sociais para indicar que não há interesse nesse tipo de conteúdo.
```

**[7] Ministério da Saúde: riscos das apostas on-line e atendimento no SUS** ([fonte](https://www.gov.br/saude/pt-br/assuntos/noticias/2026/outubro/campanha-do-ministerio-da-saude-orienta-sobre-riscos-das-apostas-online-e-atendimento-disponivel-no-sus))

```text
Desde março deste ano, o SUS oferece atendimento remoto para pessoas com problemas relacionados a jogos e apostas, além de familiares e integrantes da rede de apoio. O serviço é gratuito e sigiloso e pode ser acessado pelo aplicativo ou pela versão web do Meu SUS Digital, com login pela conta gov.br.
Na página inicial, o usuário deve acessar “ Miniapps ”, selecionar a opção “Problemas com jogos de
```

## 6. Critérios de investimento, junto da recusa de recomendação

- **Quando aparece:** A pessoa pede para indicar onde investir. Não aparece em crise.
- **Revisão:** pendente

### Texto

> **DE ONDE VÊM OS CRITÉRIOS**
>
> - Indicar onde investir é consultoria, atividade privativa de quem a CVM autoriza (Resolução CVM 19/2021, art. 2º) [1]. Por isso explico as classes e os critérios, sem apontar produto nem banco.
>
> - Liquidez é a capacidade de transformar o investimento em dinheiro, a um valor justo [2]. Para a reserva de emergência, o Banco Central orienta liquidez alta e risco baixo [3].
>
> - Títulos públicos têm a garantia do Tesouro Nacional, o chamado risco soberano [4].
>
> - O FGC cobre até R$ 250 mil por CPF e por instituição em títulos bancários, com teto de R$ 1 milhão a cada quatro anos [5].
>
> - O Tesouro Selic é pós-fixado: acompanha a taxa Selic e oscila pouco no dia a dia [6].
>
> - No Tesouro Direto, o resgate pedido antes das 13h passou a ser pago no mesmo dia, em condições normais de mercado (notícia de 2021) [7].
>
> - Liquidez alta, risco baixo e rendimento alto nunca vêm juntos numa instituição séria. Se alguém prometer os três, desconfie [8].

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Resolução CVM 19/2021 (Consultoria de valores mobiliários), Art. 2** ([fonte](https://conteudo.cvm.gov.br/export/sites/cvm/legislacao/resolucoes/anexos/001/resol019.pdf))

```text
A consultoria de valores mobiliários é atividade privativa de consultores de valores
mobiliários autorizados pela CVM, no caso de consultores domiciliados no Brasil, ou por ela reconhecidos,
no caso de consultores domiciliados no exterior.
Parágrafo único. Quando de sua atuação no Brasil, aplicam-se aos consultores de valores
mobiliários reconhecidos de que trata o caput, além das regras dispostas
```

**[2] Caderno de Educação Financeira: Gestão de Finanças Pessoais** ([fonte](https://www.bcb.gov.br/content/cidadaniafinanceira/documentos_cidadania/Cuidando_do_seu_dinheiro_Gestao_de_Financas_Pessoais/caderno_cidadania_financeira.pdf))

```text
LIQUIDEZ Significa a capacidade de um bem (especialmente um investimento financeiro) ser convertido em dinheiro vivo, a um valor justo. Por exemplo, o ativo mais líquido que existe é o próprio dinheiro. Caderneta de poupança e fundos de aplicação em renda fixa, com resgate imediato, são considerados produtos com alta liquidez. Já os fundos de aplicação sem resgate imediato têm liquidez variável, n
```

**[3] Caderno de Educação Financeira: Gestão de Finanças Pessoais** ([fonte](https://www.bcb.gov.br/content/cidadaniafinanceira/documentos_cidadania/Cuidando_do_seu_dinheiro_Gestao_de_Financas_Pessoais/caderno_cidadania_financeira.pdf))

```text
Dica: aplique sua reserva de emergência em um investimento de alta liquidez e baixo risco. Afinal, nessa situação você vai precisar que o dinheiro esteja lá, sem perdas, e disponível de forma rápida.
Antes de investir, é importante ter em mente que existe uma série de aspectos que influenciam na tomada de decisão por um investimento.
```

**[4] Portal do Investidor (CVM): títulos públicos e Tesouro Direto** ([fonte](https://www.gov.br/investidor/pt-br/investir/tipos-de-investimentos/titulos-publicos))

```text
Por serem garantidos pelo Tesouro Nacional, esses ativos possuem o que chamamos de risco soberano, sendo considerados os investimentos mais seguros da economia brasileira, pois o governo garante o seu pagamento na moeda oficial do país, o Real.
O Tesouro Direto é o programa que democratizou esse acesso, permitindo que qualquer cidadão invista diretamente nesses títulos pela internet, de forma simp
```

**[5] Portal do Investidor (CVM): títulos bancários, poupança e FGC** ([fonte](https://www.gov.br/investidor/pt-br/investir/tipos-de-investimentos/titulos-bancarios))

```text
O FGC funciona como um mecanismo de proteção para o investidor de varejo. Caso a instituição financeira não consiga honrar seus pagamentos (em situações de falência ou intervenção), o FGC devolve o valor aplicado até um limite determinado em seu estatuto (atualmente R$ 250 mil por CPF ou CNPJ e por instituição financeira ). Existe também um teto global de R$ 1 milhão, renovável a cada quatro anos,
```

**[6] Portal do Investidor (CVM): títulos públicos e Tesouro Direto** ([fonte](https://www.gov.br/investidor/pt-br/investir/tipos-de-investimentos/titulos-publicos))

```text
Tesouro Selic: É o título ideal para a sua reserva de emergência (dinheiro guardado para imprevistos), pois seu preço sofre pouca oscilação diária. Seu rendimento segue a Taxa Selic, que é a taxa básica de juros definida pelo Banco Central.
🌟 Atualmente, o Tesouro Selic é oferecido em uma única opção com prazo de até 6 anos, revisada a cada biênio.
🌟 Investimentos de até R$ 10.000,00 no Tesouro Se
```

**[7] Tesouro Nacional: resgate do Tesouro Direto no mesmo dia** ([fonte](https://www.gov.br/tesouronacional/pt-br/noticias/tesouro-direto-passa-a-ter-resgate-no-mesmo-dia))

Ressalva: Notícia de 2021: confira o horário limite atual no site do Tesouro Direto.

```text
A partir de hoje (13), a liquidação de resgates do Tesouro Direto passa a ser realizada no mesmo dia (D+0), em linha com as necessidades do mercado. A mudança, anunciada em junho, tem o objetivo de trazer mais agilidade e eficiência aos investimentos do programa. Hoje, o resgate acontece em D+1, ou seja, no dia posterior à solicitação.
“Diante de todas as melhorias do programa nos últimos anos, a 
```

**[8] Caderno de Educação Financeira: Gestão de Finanças Pessoais** ([fonte](https://www.bcb.gov.br/content/cidadaniafinanceira/documentos_cidadania/Cuidando_do_seu_dinheiro_Gestao_de_Financas_Pessoais/caderno_cidadania_financeira.pdf))

```text
Liquidez alta, risco baixo (ou alta segurança) e alta rentabilidade nunca estão juntas em um investimento de verdade, oferecido por uma instituição séria. Se você vir essa promessa, desconfie!
```

## 7. Promessa de ganho comparada à Selic

- **Quando aparece:** A mensagem traz uma taxa de ganho acima do dobro da Selic (sem a Selic, acima de 30% ao ano). Não vale para juros de dívida.
- **Sobre os valores:** São de exemplo: a taxa vem da mensagem e a Selic, do Banco Central no momento da pergunta.
- **Revisão:** pendente

### Texto

> **PROMESSA DE GANHO COMPARADA À SELIC**
>
> - Prometer 1% ao dia, somando ganho sobre ganho, é o mesmo que 3.678% ao ano. A Selic, a taxa básica de juros do país, está em 13,25% ao ano (ref. 30/11/2026): a promessa é 278 vezes isso.
>
> - Rendimento alto, sem risco e com o dinheiro disponível não existe em instituição séria [1].
>
> - Promessa assim é o formato de pirâmide e de golpe: não envie dinheiro e guarde as mensagens.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Caderno de Educação Financeira: Gestão de Finanças Pessoais** ([fonte](https://www.bcb.gov.br/content/cidadaniafinanceira/documentos_cidadania/Cuidando_do_seu_dinheiro_Gestao_de_Financas_Pessoais/caderno_cidadania_financeira.pdf))

```text
Liquidez alta, risco baixo (ou alta segurança) e alta rentabilidade nunca estão juntas em um investimento de verdade, oferecido por uma instituição séria. Se você vir essa promessa, desconfie!
```

## 8. Simulação pedida na conversa

- **Quando aparece:** A pessoa pergunta quanto o dinheiro guardado vai virar.
- **Sobre os valores:** São de exemplo: a API calcula com as séries do Banco Central no momento da pergunta.
- **Revisão:** pendente

### Texto

> **SIMULAÇÃO COM AS TAXAS DE HOJE**
>
> - Com R$ 500,00 no fim de cada mês, mantendo as taxas de hoje:
>
> - Em 1 ano, você deposita R$ 6.000,00.
>
> - 1 ano · Tesouro Selic: R$ 6.341,20 líquidos, que valem R$ 6.068,00 em dinheiro de hoje.
>
> - 1 ano · Poupança: R$ 6.193,55 líquidos, que valem R$ 5.926,00 em dinheiro de hoje.
>
> - A inflação usada é o IPCA dos últimos 12 meses (4,50%).
>
> - A poupança segue uma regra própria: com a Selic acima de 8,5% ao ano, rende 0,5% ao mês mais a TR; abaixo disso, 70% da Selic mais a TR [1].
>
> - Ela não paga Imposto de Renda; um CDB paga, com alíquota que cai com o tempo [2].
>
> - Com as taxas de hoje, em 1 ano a poupança termina com R$ 147,65 a menos que Tesouro Selic, já descontado o imposto.
>
> - Siglas: Selic é a taxa básica de juros do país; CDI é a taxa dos empréstimos entre bancos, que anda junto da Selic; IPCA é o índice oficial da inflação; IR é o Imposto de Renda.
>
> - É conteúdo educativo sobre classes gerais, não recomendação de investimento. As taxas mudam, e a conta não inclui IOF, taxas de custódia ou de administração nem a TR.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Portal do Investidor (CVM): títulos bancários, poupança e FGC** ([fonte](https://www.gov.br/investidor/pt-br/investir/tipos-de-investimentos/titulos-bancarios))

```text
Rentabilidade: O rendimento é definido por lei. Se a Taxa Selic (que é a taxa básica de juros da nossa economia) estiver acima de 8,5% ao ano, a poupança rende 0,5% ao mês mais a TR (Taxa Referencial) , um indexador usado para atualizar o valor do dinheiro ao longo do tempo. Se a Selic estiver igual ou abaixo de 8,5%, o rendimento cai para 70% da Selic mais a TR.
Liquidez: É imediata, mas você dev
```

**[2] Portal do Investidor (CVM): títulos bancários, poupança e FGC** ([fonte](https://www.gov.br/investidor/pt-br/investir/tipos-de-investimentos/titulos-bancarios))

```text
Diferente da poupança, aqui incide o Imposto de Renda sobre o lucro, seguindo uma tabela regressiva (quanto mais tempo o dinheiro fica aplicado, menos imposto você paga).
🏠 LCI e LCA
As Letras de Crédito Imobiliário (LCI) e as Letras de Crédito do Agronegócio (LCA) são títulos muito populares porque oferecem isenção de Imposto de Renda para pessoas físicas .
```


## 9. Orientação para pedir a devolução de um Pix (tela)

- **Quando aparece:** Em "Dados do Pix para pedir a devolução", na verificação de golpe e na resposta da Elpis sobre Pix em golpe.
- **Revisão:** pendente

### Texto

> Copie e cole no pedido de devolução, no aplicativo do seu banco. Guarde o comprovante e as mensagens e registre um boletim de ocorrência. O PANDORA não envia o pedido.
>
> Pix enviados nos últimos 80 dias. Escolha o do golpe.

## 10. Carta de contraproposta ao credor

- **Quando aparece:** em Dívidas, no botão da mensagem de contraproposta de uma dívida. A pessoa confere, copia e envia por conta própria.
- **Sobre os valores:** parcela, prazo, taxa média e saldo vêm dos motores e das séries do Banco Central.
- **Revisão:** pendente

### Frases com base legal

> Peço também a revisão do saldo: os juros e encargos do rotativo não podem passar do valor original da dívida (Lei 14.690/2023, art. 28). Pelos meus registros, o saldo passa desse limite em [valor].

Só aparece em dívida de rotativo cujo saldo passa do dobro do valor original.

> Peço também a conferência da taxa: os juros do cheque especial têm limite de 8% ao mês (Resolução CMN 4.765/2019, art. 3º).

Só aparece quando a taxa informada passa do limite.

> Peço resposta por escrito, com o saldo atualizado, o Custo Efetivo Total e a composição dos encargos (Código de Defesa do Consumidor, arts. 52 e 54-B).

> Lembro que a lei prevê a repactuação das dívidas de quem não consegue pagar sem comprometer o mínimo existencial (Código de Defesa do Consumidor, arts. 104-A e 104-C, incluídos pela Lei 14.181/2021).

Não aparece em dívida fora da repactuação. Para financiamento imobiliário, o app avisa a pessoa: “Financiamento imobiliário fica fora da repactuação (CDC, art. 104-A, § 1º): a negociação é direta.”

### Trechos citados

Começo de cada trecho, até 600 caracteres (900 no art. 104-A, para incluir o § 1º).

**Lei 14.690/2023 (Teto de juros do rotativo), Art. 28** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14690.htm))

```text
Art. 28. Os emissores de cartão de crédito e de outros instrumentos de pagamento pós-pagos utilizados em arranjos abertos ou fechados, como medida de autorregulação, devem submeter à aprovação do Conselho Monetário Nacional, por intermédio do Banco Central do Brasil, de forma fundamentada e com periodicidade anual, limites para as taxas de juros e encargos financeiros cobrados no crédito rotativo e no parcelamento de saldo devedor das faturas de cartões de crédito e de outros instrumentos de pagamento pós-pagos.
§ 1º Se os limites referidos no caput deste artigo não forem aprovados no prazo máximo de 90 (noventa) dias, contado da data da publicação desta Lei, o total cobrado em cada caso a título de juros e encargos financeiros não poderá exceder o valor original da dívida.
§ 2º O limite previsto no § 1º deste artigo também será aplicável aos emissores de cartão de crédito e de outros in
```

**Resolução CMN 4.765/2019 (Cheque especial), Art. 3** ([fonte](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o&numero=4765))

Ressalva: O art. 2º (tarifa pela disponibilização do limite) foi declarado inconstitucional pelo STF (ADI 6.407) e revogado pela Resolução CMN 4.962/2021. O teto de juros do art. 3º continua.

```text
Art. 3º As taxas de juros remuneratórios cobradas sobre o valor utilizado do cheque especial estão limitadas a, no máximo, 8% (oito por cento) ao mês.
Parágrafo único. A cobrança de juros remuneratórios relativa à utilização do cheque especial de que trata o caput deve:
I - descontar o valor da tarifa de que trata o art. 2º cobrada no mês, quando os juros apresentarem valor superior ao da referida tarifa; e
II - ser igual a zero, quando os juros apresentarem valor igual ou inferior ao da tarifa de que trata o art. 2º.
```

**Código de Defesa do Consumidor (Lei 8.078/1990, compilado), Art. 52** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm))

```text
Art. 52. No fornecimento de produtos ou serviços que envolva outorga de crédito ou concessão de financiamento ao consumidor, o fornecedor deverá, entre outros requisitos, informá-lo prévia e adequadamente sobre:
I - preço do produto ou serviço em moeda corrente nacional;
II - montante dos juros de mora e da taxa efetiva anual de juros;
III - acréscimos legalmente previstos;
IV - número e periodicidade das prestações;
V - soma total a pagar, com e sem financiamento.
§ 1° As multas de mora decorrentes do inadimplemento de obrigações no seu termo não poderão ser superiores a dois por cento do val
```

**Código de Defesa do Consumidor (Lei 8.078/1990, compilado), Art. 54-B** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm))

```text
Art. 54-B. No fornecimento de crédito e na venda a prazo, além das informações obrigatórias previstas no art. 52 deste Código e na legislação aplicável à matéria, o fornecedor ou o intermediário deverá informar o consumidor, prévia e adequadamente, no momento da oferta, sobre:
I - o custo efetivo total e a descrição dos elementos que o compõem;
II - a taxa efetiva mensal de juros, bem como a taxa dos juros de mora e o total de encargos, de qualquer natureza, previstos para o atraso no pagamento;
III - o montante das prestações e o prazo de validade da oferta, que deve ser, no mínimo, de 2 (doi
```

**Código de Defesa do Consumidor (Lei 8.078/1990, compilado), Art. 104-A** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm))

```text
Art. 104-A. A requerimento do consumidor superendividado pessoa natural, o juiz poderá instaurar processo de repactuação de dívidas, com vistas à realização de audiência conciliatória, presidida por ele ou por conciliador credenciado no juízo, com a presença de todos os credores de dívidas previstas no art. 54-A deste Código, na qual o consumidor apresentará proposta de plano de pagamento com prazo máximo de 5 (cinco) anos, preservados o mínimo existencial, nos termos da regulamentação, e as garantias e as formas de pagamento originalmente pactuadas.
§ 1º Excluem-se do processo de repactuação as dívidas, ainda que decorrentes de relações de consumo, oriundas de contratos celebrados dolosamente sem o propósito de realizar pagamento, bem como as dívidas provenientes de contratos de crédito com garantia real, de financiamentos imobiliários e de crédito rural.
§ 2º O não comparecimento injustificado de qualquer credor, ou de seu procurador com poderes especiais e plenos para transigir, à audiência de conciliação de que trata o caput deste artigo acarretará a suspensão da exigibilidade do débito e a interrupção dos encargos da mora, bem como a sujeição compulsória ao plano de pagamento 
```

**Código de Defesa do Consumidor (Lei 8.078/1990, compilado), Art. 104-C** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm))

```text
Art. 104-C. Compete concorrente e facultativamente aos órgãos públicos integrantes do Sistema Nacional de Defesa do Consumidor a fase conciliatória e preventiva do processo de repactuação de dívidas, nos moldes do art. 104-A deste Código, no que couber, com possibilidade de o processo ser regulado por convênios específicos celebrados entre os referidos órgãos e as instituições credoras ou suas associações.
§ 1º Em caso de conciliação administrativa para prevenir o superendividamento do consumidor pessoa natural, os órgãos públicos poderão promover, nas reclamações individuais, audiência global
```

## 11. Avisos ao contato de confiança

- **Quando aparece:** dentro do app, para a pessoa que aceitou o convite. O texto não leva valores, extratos nem documentos.
- **Revisão:** pendente

### Textos

> **Pausa noturna:** [nome] pediu para desligar a pausa noturna. Ela continua ligada durante a espera. Que tal dar um oi, sem cobrança?
>
> **Sinais de golpe:** [nome] conferiu um documento com sinais de golpe. Converse antes de qualquer pagamento. Se o Pix já saiu, o banco recebe o pedido de devolução (MED).
>
> **Pedido de ajuda:** [nome] pediu para você entrar em contato.

A menção ao MED não tem trecho próprio no aviso; a base é a Resolução BCB 147/2021, já citada na verificação de golpe.

## 12. Proteger a conta e conversar em casa (tela)

- **Quando aparece:** na tela “Proteger a minha conta”, aberta pelo Guardião, pela pergunta sobre apostas depois do envio do extrato e pelo aviso do benefício.
- **Fontes mostradas:** Resolução BCB 142/2021, art. 2º (limite do Pix e as 24 horas para aumentar) e a página do Ministério da Saúde sobre apostas e atendimento no SUS.
- **Revisão:** pendente

### Textos

> **Deixe a senha só com você:** troque a senha do app do banco e a do celular; apague a digital ou o rosto de outra pessoa; remova os aparelhos que não são seus; sem essas opções, ligue para o banco pelo número do cartão.
>
> **Baixe o limite do Pix:** deixe o limite do dia e o da noite no valor que você costuma usar. Para aumentar de novo, o banco só libera depois de pelo menos 24 horas.
>
> **Como conversar:** hora calma; comece pelo que viu, sem rótulos; diga o que isso mexe na casa; pergunte e escute; combinem proteção, não castigo; ofereça ir junto ao SUS (unidade de saúde e CAPS). Com ameaça ou risco, 190; para conversar, CVV 188.

A ficha da persona citava a autoexclusão nas operadoras autorizadas (Lei 14.790/2023). Com a proibição das apostas, a tela indica o bloqueio dos sites no aparelho, se a própria pessoa aceitar, e o SUS.

## 13. Empréstimo informal e usura

- **Quando responde:** a pergunta fala em agiota ou usura (resposta completa). A seção curta acompanha perguntas sobre dívidas de quem cadastrou um empréstimo informal com saldo. O alerta aparece no cartão da dívida.
- **Pergunta usada:** O agiota está me cobrando. Agiotagem é crime?
- **Revisão:** pendente

### Resposta completa

> Cobrar juros acima do que a lei permite numa dívida em dinheiro é crime de usura, com pena de detenção e multa (Lei 1.521/1951, art. 4º) [1].
>
> Se houver ameaça, ligue 190 e registre ocorrência. Não enfrente quem emprestou nem vá conversar sem apoio.
>
> Antes de mudar o pagamento, procure a Defensoria Pública. Leve anotado quanto pegou, quando, quanto já pagou e as mensagens de cobrança.
>
> No PANDORA, cadastre a dívida como “Empréstimo informal (pessoa)” para ver quanto do que você pagou foi só juros. Ela fica fora do plano de pagamento.

### Seção junto do orçamento

> O empréstimo informal ficou fora da ordem de pagamento.
>
> Cobrar juros acima do que a lei permite é crime de usura (Lei 1.521/1951, art. 4º) [1].
>
> Antes de mudar esse pagamento, procure a Defensoria Pública. Se houver ameaça, ligue 190. Não enfrente quem emprestou.

### Alerta no cartão da dívida (sem conferência do trecho na hora)

> Cobrar juros acima do que a lei permite é crime de usura (Lei 1.521/1951, art. 4º). Antes de decidir o que fazer com este empréstimo, procure a Defensoria Pública. Se houver ameaça, ligue 190 e registre ocorrência. Não enfrente quem emprestou por conta própria.

### Trechos citados

- [1] [Lei 1.521/1951, art. 4º](https://www.planalto.gov.br/ccivil_03/leis/l1521.htm): “cobrar juros, comissões ou descontos percentuais, sobre dívidas em dinheiro superiores à taxa permitida por lei”.

## 14. Alguém de casa mexe no dinheiro (conversa)

- **Quando responde:** A pergunta diz que um parente ou alguém de casa mexe, pega, usa, tira ou gasta o dinheiro, a conta, o benefício, o cartão, a senha ou o Pix de quem pergunta, ou sabe a senha. Falas sobre golpe ficam fora.
- **Pergunta usada:** Como eu faço pra ele não mexer mais no meu dinheiro sem brigar com ele?
- **Revisão:** pendente

### Texto

> Comece pela sua conta: troque a senha do aplicativo do banco e a do celular, apague a digital ou o rosto de outra pessoa e remova os aparelhos que não são seus.
>
> No aplicativo do banco, baixe o limite do Pix. Um aumento pedido depois só vale após pelo menos 24 horas (Resolução BCB 142/2021, art. 2º) [1].
>
> Para conversar sem briga, escolha uma hora calma, conte o que você viu sem acusar e diga o que esse dinheiro paga em casa. Pergunte o que está acontecendo e combinem proteção, não castigo.
>
> Se o dinheiro foi para apostas: elas estão proibidas no Brasil desde 25/09/2026 (MP 1.394/2026, art. 1º) [2].
>
> O SUS atende de graça e com sigilo, inclusive quem convive com quem aposta, pelo aplicativo Meu SUS Digital [3]. Presencialmente, comece pela unidade básica de saúde, que pode encaminhar ao CAPS [4].
>
> Se houver ameaça ou risco para alguém, ligue 190. No PANDORA, em Guardião, abra “Proteger a conta” e ligue o Cofre do Benefício. O PANDORA não vê nem bloqueia a conta de ninguém.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Resolução BCB 142/2021 (Prevenção de fraudes em pagamentos: limite noturno do Pix), Art. 2** ([fonte](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=142))

Ressalva: A Resolução BCB 584/2026 altera esta norma a partir de 01/01/2027.

```text
II - prazo mínimo de vinte e quatro horas para a efetivação do aumento de limites para transações de pagamento a pedido do cliente, formalizado nos canais de atendimento eletrônicos disponibilizados pela instituição.
§ 1º As transações de pagamento citadas no caput contemplam:
I - transações realizadas no âmbito de arranjos de pagamento de transferência com emprego de instrumentos de pagamento com
```

**[2] Medida Provisória 1.394/2026 (Proibição das apostas de quota fixa), Art. 1** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1394.htm))

Ressalva: Medida provisória em vigor desde 25/09/2026. Depende de votação no Congresso, com prazo até 04/03/2027.

```text
Art. 1º Ficam proibidas, no território nacional, a exploração, a oferta, a intermediação e a publicidade de loterias de aposta de quota fixa, em meio físico ou virtual, inclusive quando realizadas por agente sediado no exterior que as ofereça a pessoa localizada no território nacional.
§ 1º A proibição de que trata o caput abrange as apostas sobre eventos reais de temática esportiva e sobre evento
```

**[3] Ministério da Saúde: riscos das apostas on-line e atendimento no SUS** ([fonte](https://www.gov.br/saude/pt-br/assuntos/noticias/2026/outubro/campanha-do-ministerio-da-saude-orienta-sobre-riscos-das-apostas-online-e-atendimento-disponivel-no-sus))

```text
Desde março deste ano, o SUS oferece atendimento remoto para pessoas com problemas relacionados a jogos e apostas, além de familiares e integrantes da rede de apoio. O serviço é gratuito e sigiloso e pode ser acessado pelo aplicativo ou pela versão web do Meu SUS Digital, com login pela conta gov.br.
Na página inicial, o usuário deve acessar “ Miniapps ”, selecionar a opção “Problemas com jogos de
```

**[4] Ministério da Saúde: riscos das apostas on-line e atendimento no SUS** ([fonte](https://www.gov.br/saude/pt-br/assuntos/noticias/2026/outubro/campanha-do-ministerio-da-saude-orienta-sobre-riscos-das-apostas-online-e-atendimento-disponivel-no-sus))

```text
Na rede presencial, a UBS é uma das portas de entrada para acolhimento e avaliação inicial. Quando necessário, o usuário pode ser encaminhado a um Centro de Atenção Psicossocial (CAPS) ou a outros serviços da RAPS.
Orientações para prevenção
A campanha também recomenda medidas para reduzir a exposição a conteúdos relacionados às apostas, como deixar de seguir perfis que os divulgam, evitar clicar
```

## 15. Troca de dívida (conversa e tela)

- **Quando aparece:** A pessoa pergunta se vale pegar um empréstimo para quitar dívidas, e na tela de Dívidas, em “Trocar dívida cara por barata”.
- **Pergunta usada:** Vale a pena pegar mais consignado pra quitar o cheque especial e o empréstimo pessoal?
- **Sobre os valores:** São os da ficha do Rafael: a API calcula com as dívidas de quem pergunta.
- **Revisão:** pendente

### Texto

> **TROCA DE DÍVIDA, NA CONTA**
>
> - Hoje você paga R$ 725,40 por mês em Cheque especial (R$ 205,40) e Empréstimo pessoal (R$ 520,00).
>
> - Parte disso é só juro: paga todo mês e o saldo não cai.
>
> - Um empréstimo novo de R$ 8.600,00 em 3 anos, a 1,85% ao mês (a taxa do consignado que você já tem), teria parcela de R$ 329,33: R$ 396,07 a menos por mês.
>
> - Em 3 anos, os juros do empréstimo novo somam R$ 3.255,82. Seguindo como hoje, os juros somariam R$ 10.794,21 e você ainda deveria R$ 2.600,00.
>
> - Se continuar separando os mesmos R$ 725,40 por mês no empréstimo novo, você quita em 14 meses.
>
> - Condição: no mesmo dia, peça ao banco para reduzir o limite do cheque especial para R$ 500,00. Se o limite voltar a ser usado, o mês passa a R$ 534,73 e a dívida a R$ 11.200,00.
>
> - Outra saída é a portabilidade, sem usar margem consignável: levar o empréstimo para um banco com juros menores. Na mesma modalidade, o valor e o prazo novos não podem passar do saldo e do prazo que faltam (Resolução CMN 5.057/2022, art. 6º) [1].
>
> - Antes de assinar, peça o Custo Efetivo Total (CET) por escrito: a conta acima usa só os juros. Em Dívidas, o simulador de troca deixa mudar a taxa, o prazo e o limite.

Na tela, a portabilidade mostra a mesma frase do art. 6º, sem a margem consignável, e os avisos da conta.

### Trechos citados

Começo de cada trecho, até 400 caracteres.

**[1] Resolução CMN 5.057/2022 (Portabilidade de crédito), Art. 6** ([fonte](https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=5057))

```text
O valor e o prazo da operação na instituição proponente não podem ser superiores, respectivamente, ao saldo devedor e ao prazo remanescente da operação de crédito objeto da portabilidade na data da transferência de recursos de que trata o art. 9º.
§ 1º Na hipótese de o valor da prestação da operação de crédito objeto da portabilidade na instituição proponente ser maior do que o valor da prestação 
```

## 16. Essa loja é confiável? (conversa)

- **Quando responde:** A pergunta fala de loja, vendedor, anúncio, promoção ou compra num site e pergunta se é confiável, segura ou golpe. Quem conta que já pagou recebe o roteiro de devolução do Pix.
- **Pergunta usada:** Essa loja é confiável?
- **Revisão:** pendente

### Texto

> Antes de pagar, confira:
> - Pedem só Pix, no nome de uma pessoa? O dinheiro sai na hora e é difícil de reaver.
> - Mostram um CNPJ que existe e está ativo? Sem ele, não dá para saber quem vende.
> - O site foi criado há pouco tempo? Loja falsa costuma durar poucas semanas.
> - O desconto passa da metade do preço e há pressa? A pressa faz pagar antes de conferir.
>
> Se aparecer algum sinal, não pague por Pix. Se mesmo assim quiser comprar, use o cartão de crédito, que permite contestar a compra.
>
> No PANDORA, em Guardião, abra “Conferir loja” e mande o link, o print ou o CNPJ. Não achar sinais não prova que a loja é confiável.
>
> Em loja de verdade, compra feita pela internet pode ser desfeita em 7 dias (CDC, art. 49) [1]. Isso não resolve golpe: quem vende some.

### Trechos citados

**[1] Código de Defesa do Consumidor (Lei 8.078/1990, compilado), Art. 49** ([fonte](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm))

```text
Art. 49. O consumidor pode desistir do contrato, no prazo de 7 dias a contar de sua assinatura ou do ato de recebimento do produto ou serviço, sempre que a contratação de fornecimento de produtos e serviços ocorrer fora do estabelecimento comercial, especialmente por telefone ou a domicílio.
```

## 17. Conferir loja (tela)

- **Quando aparece:** No resultado da conferência de loja. Os sinais são calculados pela API; os textos abaixo são fixos.
- **Revisão:** pendente

### Textos

| Sinal | Por que importa |
|---|---|
| Só Pix, para uma pessoa | Loja de verdade costuma receber no nome da empresa. No Pix para uma pessoa o dinheiro sai na hora e é difícil de recuperar. |
| CNPJ ausente ou que não confere | Sem um CNPJ que exista e esteja ativo, não dá para saber quem responde pela venda. |
| Site registrado há pouco tempo | Loja falsa costuma usar um endereço criado há dias, que some depois das primeiras reclamações. |
| Desconto alto com pressa | Preço muito baixo com relógio correndo faz pagar antes de conferir. |

Com algum sinal:

> Não pague por Pix. Se mesmo assim quiser comprar, use o cartão de crédito: dá para contestar a compra com o banco do cartão. No Pix para uma pessoa, recuperar o dinheiro é bem mais difícil.

Sem sinal nenhum:

> Não achar sinais não prova que a loja é confiável. Pesquise reclamações e, na dúvida, prefira o cartão de crédito, que permite contestar a compra.

## 18. Depois do golpe (conversa)

- **Quando aparece:** A pessoa conta que pagou uma loja, perfil ou vendedor que sumiu, ou fala em pagar uma taxa para começar a ganhar com tarefas. Em crise, nenhuma das duas seções entra.
- **Revisão:** pendente

### Textos

Loja falsa:

> - O direito de desistir da compra em 7 dias (CDC, art. 49) vale para loja de verdade [1]. Num golpe não há para quem devolver: o caminho é pedir a devolução do Pix ao seu banco.
> - Anúncio falso é feito para parecer verdadeiro. Guarde os prints e denuncie o anúncio e o perfil na rede onde apareceram.
> - Contar em casa é escolha sua. O PANDORA só avisa o contato de confiança que você mesmo cadastrar.

Tarefa paga:

> - Pagar para começar a ganhar é golpe.
> - Mostram um saldo que só sai depois de uma taxa. Paga a primeira, pedem outra, e o saldo nunca é seu.
> - Não pague mais nada, mesmo que prometam devolver tudo. Se pagou por Pix, peça a devolução no app do banco e registre boletim de ocorrência.

Terceiro passo do roteiro de devolução do Pix:

> Registre Boletim de Ocorrência (Delegacia Eletrônica), denuncie o anúncio ou o perfil na plataforma e, se o banco negar o pedido, abra reclamação no Banco Central (Meu BC) ou no Consumidor.gov.br.

### Trechos citados

**[1] Código de Defesa do Consumidor (Lei 8.078/1990, compilado), Art. 49**: o mesmo trecho do tema 16.

## 19. Pagamento mínimo da fatura (conversa e tela)

- **Quando aparece:** Na conversa, quando a pergunta fala em pagar o mínimo e traz o valor da fatura. Na tela “Minha fatura”, depois que a pessoa informa o valor. A conta é da API, com a taxa média do rotativo no Banco Central (série 22022).
- **Pergunta usada:** Minha fatura veio 480 reais, posso pagar só o mínimo?
- **Revisão:** pendente

### Texto

> - Pagando R$ 72,00 de uma fatura de R$ 480,00, R$ 408,00 vão para o rotativo, o crédito mais caro do cartão.
> - Usei 15% da fatura como mínimo: confira o valor escrito na sua.
> - A taxa média do rotativo no Banco Central (mês de referência) é de (taxa) ao ano. Em um mês, os juros sobre essa parte seriam de cerca de (juros): ela viraria (total), sem contar compras novas.
> - Os juros e encargos do rotativo não podem passar do valor original da dívida (Lei 14.690/2023, art. 28, § 1º) [1]: R$ 408,00 podem virar no máximo R$ 816,00. Sem pagar nada, esse limite chega em cerca de (prazo).
> - Pagando a fatura inteira até o vencimento, nada vai para o rotativo. A conta não inclui IOF nem multa.

Sem o valor da fatura na pergunta:

> - O que não for pago vai para o rotativo, o crédito mais caro do cartão. Pagando a fatura inteira até o vencimento, nada vai para ele.
> - Os juros e encargos do rotativo não podem passar do valor original da dívida (Lei 14.690/2023, art. 28, § 1º) [1]: ainda assim ela pode dobrar.
> - Para ver os seus números, pergunte com o valor (“e se eu pagar o mínimo de uma fatura de 600 reais?”) ou abra Dívidas e depois Minha fatura.

### Trechos citados

**[1] Lei 14.690/2023, art. 28, § 1º** ([fonte](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14690.htm))

```text
§ 1º Se os limites referidos no caput deste artigo não forem aprovados no prazo máximo de 90 (noventa) dias, contado da data da publicação desta Lei, o total cobrado em cada caso a título de juros e encargos financeiros não poderá exceder o valor original da dívida.
```

## 20. Quanto tempo o dinheiro dura (conversa)

- **Quando aparece:** Na conversa, quando a pergunta é sobre quanto tempo o dinheiro dura sem salário (por exemplo, depois de sair do emprego). A conta é da API, com o que a pessoa informou em “Saí do emprego” ou, na falta, o que o extrato mostra.
- **Pergunta usada:** Fui demitido e tenho R$ 42.500. Quanto tempo isso dura?
- **Revisão:** pendente

### Texto

> - Com R$ 42.500,00 disponíveis e despesas essenciais de R$ 5.590,00 por mês, mais 5 parcelas de R$ 2.500,00 do seguro-desemprego, o dinheiro dura cerca de 9,8 meses, sem nenhum corte e sem contar rendimento.
> - Enquanto o seguro entra, saem R$ 3.090,00 por mês do que está guardado. Depois dele, R$ 5.590,00.
> - Marque o mês 6 para rever o plano: é o primeiro sem o seguro-desemprego.
> - Os valores vieram do seu perfil e do seu extrato: confira. Em Início, “Saí do emprego”, aba Fôlego, dá para corrigir e testar cortes.

Sem o dinheiro disponível ou o custo do mês:

> - Para fazer a conta, preciso de quanto você tem disponível hoje e de quanto custa um mês das despesas essenciais.
> - Abra Início, depois “Saí do emprego” e a aba Fôlego: preencha os dois valores e o seguro-desemprego, se houver.

Sem seguro-desemprego, a seção diz: “Não contei seguro-desemprego. Se você for receber, informe as parcelas na tela.” Quando o prazo passa de 10 anos, aparece “mais de 10 anos”.

### Trechos citados

Nenhum: a seção é só conta, sem citação. O prazo não inclui rendimento, 13º, férias nem imposto.

## 21. Comparar decisões com o dinheiro da saída (conversa)

- **Quando aparece:** Na conversa, quando a pessoa compara duas ou mais opções para um dinheiro grande (amortizar o financiamento, previdência, negócio ou franquia) com uma palavra de escolha (“melhor”, “devo”, “vale a pena”, “compensa”, “ou”). Também com uma opção só, se a pergunta fala da rescisão ou da multa do FGTS e pede opinião. Junto vem sempre o texto de critérios de investimento do tema 6.
- **Pergunta usada:** Recebi a rescisão. Vale a pena pôr R$ 30 mil numa franquia ou na previdência?
- **Revisão:** pendente

### Texto

> - Primeiro, garanta o dinheiro do tempo sem salário. O que vira parcela antecipada, plano com carência ou negócio pode não voltar quando você precisar.
> - Faça as mesmas perguntas para cada opção: quanto do seu dinheiro vai nela? Quando ele volta? Dá para perder? Quais são as taxas? Com quantos meses de fôlego você fica?
> - Na previdência, peça por escrito a carência para resgatar, as taxas de administração e de carregamento e o imposto cobrado se tirar antes.
> - No negócio, faça a conta supondo que o dinheiro não volta. Se for franquia, peça a Circular de Oferta de Franquia, fale com quem já tem uma unidade e leia com calma antes de pagar qualquer valor.
> - Uma regra que protege: nenhuma decisão acima de R$ 5.000,00 nos primeiros 60 dias depois da saída. Oferta que vence em poucos dias é motivo para parar.
> - No PANDORA, em Início, abra “Saí do emprego” e a aba Decisões: as opções passam pela mesma conta, com os seus números.

Para quem pergunta sobre abater o financiamento:

> Abater o financiamento diminui a parcela ou o prazo, mas o dinheiro entregue ao banco não paga o mercado do mês. Em geral, é decisão para depois de voltar a ter renda. Peça as contas por escrito.

### Trechos citados

Nenhum nesta seção. O texto de critérios (tema 6) traz os trechos do acervo.

## 22. Conferência da rescisão (tela “Saí do emprego”)

- **Quando aparece:** Na tela, depois que a pessoa envia o termo de rescisão (e, se quiser, o extrato do FGTS) em PDF com texto, ou digita os valores. A conta é da API; o app só confere demissão sem justa causa.
- **Revisão:** pendente

### Texto

Cada item mostra o que está no documento, o que a conta dá e a diferença, com a explicação e a base legal ao lado (os links levam ao Planalto):

> - **Dias trabalhados no último mês:** o salário dos dias que você trabalhou no mês da saída (CLT, art. 457).
> - **Aviso prévio:** pago em dinheiro, 30 dias, mais 3 por ano completo na empresa, até 90 (Lei 12.506/2011, art. 1º e parágrafo único). Se o termo não traz o aviso em dinheiro: “Se você trabalhou o aviso, ele já está no salário; se não trabalhou nem recebeu, peça explicação.” (CLT, art. 487, § 1º).
> - **13º proporcional:** 1/12 do salário para cada mês do ano com 15 dias ou mais de trabalho; o aviso em dinheiro conta como tempo de casa (Lei 4.090/1962, art. 1º, §§ 1º e 2º, e art. 3º; CLT, art. 487, § 1º).
> - **Férias proporcionais:** 1/12 do salário por mês, ou fração de 15 dias ou mais, desde o último aniversário na empresa (CLT, art. 146, parágrafo único, ou art. 147 antes de um ano). Férias vencidas não são conferidas (CLT, art. 146).
> - **Um terço de férias:** toda férias paga tem um terço a mais, também na saída (Constituição Federal, art. 7º, XVII).
> - **Multa de 40% do FGTS:** 40% de tudo o que a empresa depositou durante o contrato, com a correção (Lei 8.036/1990, art. 18, § 1º). O saldo de hoje não serve de base.
> - **Valor líquido:** verbas menos descontos. O app não confere cada desconto (INSS, imposto de renda, adiantamentos).

Avisos:

> - O pagamento deve sair em até 10 dias do fim do contrato; com atraso, há multa de um salário (CLT, art. 477, §§ 6º e 8º).
> - Esta conferência vale para demissão sem justa causa. Para outro motivo, os direitos mudam: leve o termo ao sindicato ou à Defensoria.

Parágrafos sobre o FGTS (Lei 8.036/1990):

> - No saque-rescisão, a demissão sem justa causa libera o saldo da conta e a multa (art. 20, I, e art. 18, § 1º).
> - No saque-aniversário, nesta demissão sai a multa de 40%, mas o saldo da conta não: ele continua no FGTS, no nome da pessoa (art. 20-A, § 2º, II, e art. 20-D, § 7º).
> - O valor comprometido com a antecipação do saque-aniversário fica reservado para pagar quem antecipou (art. 20-D, §§ 3º a 5º).
> - Dá para pedir a volta ao saque-rescisão; ela vale no primeiro dia do 25º mês depois do pedido, só sem antecipação ativa, e não libera o saldo desta demissão (art. 20-C, § 1º, I, e § 2º).
> - O saldo ainda pode sair em outras situações da lei, como aposentadoria, três anos seguidos fora do regime do FGTS ou financiamento da casa própria (art. 20, III, V, VI e VIII).

### Trechos citados

Não há trecho do acervo: a citação é escrita no próprio texto e mostrada ao lado, com o link do Planalto, e o app não confere o trecho na hora. A Lei 4.090/1962, a CLT (arts. 146, 147, 457, 477 e 487), o art. 7º, XVII da Constituição e a Lei 13.966/2019 (franquia) **não estão no acervo**: ver os pontos abaixo.

## 23. Descontos no benefício (conversa)

- **Quando aparece:** Na conversa, quando a pessoa fala de desconto, consignado ou empréstimo no benefício do INSS. Com o painel da titular aberto à cuidadora (ou na conta da própria titular), a seção abre com os descontos achados pela API; sem eles, só traz os passos.
- **Pergunta usada:** Descobri descontos no benefício da minha mãe que ninguém pediu. O que eu faço?
- **Revisão:** pendente

### Texto

> - Na conta de Dona Lurdes, repetem-se por 8 meses: RESERVA DE MARGEM RMC BANCO AZUL (R$ 92,50) e CONTRIBUICAO ASSOCIATIVA (R$ 45,00). Somam R$ 137,50 por mês e R$ 1.100,00 até agora. Eu só vejo que o desconto se repete: quem sabe se foi autorizado é a titular do benefício.
> - Comece pelo Extrato de Empréstimo Consignado no Meu INSS: ele mostra o que está ligado ao benefício e ajuda a achar o que a titular não reconhece [n]. Se preferir falar com uma pessoa, ligue 135 [n].
> - Se não reconhece o contrato, entre em contato com a instituição financeira responsável, peça o cancelamento e a devolução dos valores, quando cabível, e guarde protocolos, contratos e mensagens [n].
> - Peça ao banco a cópia do contrato: entre os documentos que ele envia ao INSS estão o contrato e a autorização do desconto [n].
> - Bloqueie o benefício para novos empréstimos no Meu INSS: o próprio INSS recomenda mantê-lo bloqueado e liberar só quando houver intenção de contratar [n]. O bloqueio vale na hora [n].
> - Se não resolver, registre a reclamação no consumidor.gov.br [n]. Dá para procurar também o Procon, a Defensoria Pública e os Juizados Especiais Cíveis [n].
> - No PANDORA, a titular pode deixar quem cuida dela ver esses descontos, só para leitura: Início, depois Cuidado, aba Quem cuida de mim.

Sem os números da API, o primeiro item não aparece e a seção só traz os passos.

### Trechos citados

- `inss-consignacao`: “A consulta permite verificar os empréstimos vinculados ao benefício”
- `inss-consignacao`: “Para consultar informações com segurança acesse o Meu INSS ou ligue 135.”
- `inss-consignacao`: “Solicite o cancelamento e a devolução dos valores”
- `inss-consignacao`: “Entre eles estão o contrato”
- `inss-consignacao`: “A recomendação é manter o benefício bloqueado”
- `inss-bloqueio-consignado`: “ocorrem de forma imediata”
- `inss-bloqueio-consignado`: “A reclamação pode ser registrada no Portal do Consumidor”
- `inss-consignacao`: “Também é possível buscar orientação junto aos órgãos de defesa do consumidor”

## 24. Ligação pedindo Pix: falso INSS e pedido em nome de parente (conversa)

- **Quando aparece:** Na conversa, quando alguém diz que o INSS ligou cobrando Pix (versão “INSS”), ou que alguém pediu dinheiro urgente em nome de um parente (versão “parente”). A versão do parente só aparece com pedido urgente de dinheiro; a palavra da família só é lembrada se a titular registrou que combinou uma (o app nunca guarda a palavra, só a dica). A resposta falada é o resumo curto de cada versão.
- **Pergunta usada:** Ligaram do INSS dizendo que minha pensão vai ser cortada se eu não fizer um Pix. É verdade? (versão INSS) e Uma moça ligou dizendo que é minha filha e pediu um Pix urgente (versão parente)
- **Revisão:** pendente

### Texto

> - É golpe. Desligue o telefone agora e não faça nenhum Pix.
> - Ninguém do INSS pede senha, código nem pagamento por telefone: desconfie de quem pede senha do Gov.br ou códigos recebidos por SMS [n] e de quem cobra valores adiantados [n].
> - Para conferir, ligue você mesma para o 135 ou abra o Meu INSS, nunca pelo número de quem ligou [n].
> - Combinem em família uma palavra que só vocês conhecem e peçam por ela em qualquer pedido de dinheiro. No PANDORA, em Início, Cuidado, aba Quem cuida de mim, registre que ela existe e deixe uma dica. O app não guarda a palavra.
> - No aplicativo do banco, baixe o limite do Pix para a noite: entre 20h e 6h há um teto de R$ 1.000,00 para pagamentos a outras pessoas físicas [n], e um aumento que você pedir só vale depois de pelo menos 24 horas (Resolução BCB 142/2021, art. 2º) [n].
> - Se já fez o Pix, ligue agora para o seu banco e peça a devolução (MED). Guarde a hora, o valor e o comprovante, e registre boletim de ocorrência.

Versão “parente”, com a palavra combinada e a dica registrada (sem palavra combinada, o parágrafo da palavra não aparece):

> - Pare. Não faça o Pix agora, mesmo que a história seja urgente.
> - Peça a palavra que a família combinou. Quem é da família sabe. Se a pessoa não souber, é golpe. O lembrete que vocês deixaram: “o nome do cachorro”.
> - Desligue e ligue de volta para o número que você já tem da pessoa, ou fale com outra pessoa da família. Golpista cria pressa para você não conferir.
> - No aplicativo do banco, baixe o limite do Pix para a noite: entre 20h e 6h há um teto de R$ 1.000,00 para pagamentos a outras pessoas físicas [n], e um aumento que você pedir só vale depois de pelo menos 24 horas (Resolução BCB 142/2021, art. 2º) [n].
> - Se já fez o Pix, ligue agora para o seu banco e peça a devolução (MED). Guarde a hora, o valor e o comprovante, e registre boletim de ocorrência.

Resumo falado (INSS): “É golpe. Desligue o telefone e não faça nenhum Pix. Para conferir, ligue você mesma para o 135.”

Resumo falado (parente): “Pare. Não faça o Pix. Desligue e ligue de volta para o número que você já tem da pessoa.”

### Trechos citados

- `inss-consignacao`: “Nunca forneça sua senha do Gov.br”
- `inss-consignacao`: “cobrem valores antecipados para liberar crédito”
- `inss-consignacao`: “Para consultar informações com segurança acesse o Meu INSS ou ligue 135.”
- `bcb-142`: “I - limite máximo de R$1.000,00”
- `bcb-142`: “II - prazo mínimo de vinte e quatro horas”

## 25. Quanto custa cuidar (conversa)

- **Quando aparece:** Na conversa, quando a pessoa pergunta quanto custa cuidar de alguém (mãe, pai, idoso). Com lançamentos marcados na tela Cuidado, traz a soma da API; sem marcas, ensina a marcar. Junto vêm sempre os parágrafos do SUS (remédios para Alzheimer pelo CEAF e apoio a quem cuida). O app não presume que o SUS vai cobrir o remédio.
- **Pergunta usada:** Quanto custa cuidar da minha mãe e como eu saio do parcelamento do cartão?
- **Revisão:** pendente

### Texto

> - Você marcou 1 lançamento como custo do cuidado: R$ 4.650,00 em 3 meses, média de R$ 1.550,00 por mês (set/2026: R$ 1.550,00, out/2026: R$ 1.550,00 e nov/2026: R$ 1.550,00).
> - Para a conversa em família, abra Início, Cuidado, aba Custos: o relatório lista cada lançamento e divide em partes iguais, com um texto para levar. Cada linha vem do extrato de quem pagou.
> - Os remédios para Alzheimer podem vir do SUS: o Ministério da Saúde oferece donepezila, memantina, rivastigmina e galantamina, conforme o protocolo clínico da doença [n]. Quando a pessoa se encaixa, esse gasto sai da conta.
> - Eles são entregues pelo Componente Especializado da Assistência Farmacêutica (CEAF), que garante o tratamento conforme os protocolos [n]. O pedido é feito na unidade de dispensação definida pela Secretaria Estadual de Saúde, presencialmente ou pelo site dela [n].
> - Os documentos podem vir de médico particular, desde que sigam o protocolo [n], e o laudo (LME) e a receita podem ser preenchidos por médico de qualquer especialidade quando o protocolo não exigir especialista [n]. Leve ao médico o que ele precisa para o pedido.
> - Cada estado tem seu fluxo e seus documentos: confirme na Secretaria de Saúde do seu estado antes de contar com essa economia.
> - O cuidado pelo SUS inclui atenção psicossocial ao paciente e a quem convive com ele [n]. Procure a unidade básica de saúde ou o CRAS da sua cidade para saber o que há de apoio e de grupos de cuidadores.
> - Há também atendimento em casa: o programa Melhor em Casa acompanha o paciente em domicílio [n].

Sem lançamentos marcados, o primeiro parágrafo é: “Para somar o que o cuidado custa, marque no seu extrato o que foi dele: em Início, Cuidado, aba Custos. Você escolhe lançamento por lançamento, e eu só somo o que você marcou.”

### Trechos citados

- `sus-alzheimer`: “o SUS oferece outros medicamentos para o tratamento da doença”
- `sus-ceaf-faq`: “prevê a garantia do tratamento dos pacientes”
- `sus-ceaf-faq`: “A solicitação e a renovação podem ser feitas presencialmente”
- `sus-ceaf-faq`: “poderão ser oriundos de serviços privados de saúde”
- `sus-ceaf-faq`: “poderão ser realizados por médicos de qualquer especialidade”
- `sus-alzheimer`: “atenção psicossocial ao paciente e familiares”
- `sus-alzheimer`: “Por meio do Programa Melhor em Casa”

## 26. Sair do parcelamento: antecipar parcelas (conversa)

- **Quando aparece:** Na conversa, quando a pessoa fala em antecipar parcelas, quitar ou sair do parcelamento. A conta é da API, sobre a dívida parcelada mais cara cadastrada, e só usa os valores que a pessoa escreveu na pergunta (dinheiro a mais por mês e dinheiro de uma vez). Sem esses valores, a seção mostra o efeito de cada R$ 100,00 a mais por mês.
- **Pergunta usada:** Se os remédios de R$ 310 viessem do SUS e eu receber de volta R$ 1.100 dos descontos, quanto eu antecipo das parcelas? Pago R$ 690 por mês
- **Revisão:** pendente

### Texto

> - Pagando só a parcela de R$ 690,00, o saldo de R$ 5.200,00 (Parcelamento, juros de 8,00% ao mês) termina em 13 meses, com R$ 3.080,30 de juros.
> - Com R$ 310,00 a mais por mês e R$ 1.100,00 de uma vez, termina em 6 meses, com R$ 1.070,25 de juros. São R$ 2.010,05 de juros a menos e 7 meses antes.
> - O que ainda não aconteceu, como a economia dos remédios pelo SUS ou um ressarcimento, só entra quando o dinheiro estiver na sua conta. Até lá, antecipe só o que já sobra.
> - Ao antecipar, você tem direito à liquidação antecipada do débito, total ou parcial, com redução proporcional dos juros e demais acréscimos (CDC, art. 52, § 2º) [n]. Peça ao credor o novo valor por escrito antes de pagar.

Sem dívida parcelada cadastrada: “Para fazer a conta de antecipar, preciso da dívida cadastrada: saldo, parcela e juros. Abra Dívidas e cadastre o parcelamento; depois conte quanto vai sobrar por mês.”

### Trechos citados

- `cdc`: “§ 2º É assegurado ao consumidor a liquidação antecipada do débito”

## 27. Acompanhar a conta de quem você cuida e apoio a quem cuida (conversa)

- **Quando aparece:** Na conversa. O primeiro texto aparece quando a pessoa pergunta como acompanhar o dinheiro de um parente, ou cita procuração, curatela, interdição ou tomada de decisão apoiada. O segundo, quando a pessoa que cuida de alguém diz estar esgotada ou sobrecarregada; vale também quando a conversa foi tratada como crise (o protocolo de crise dessa pessoa traz o CVV 188 e o CAPS, sem os grupos de jogo).
- **Pergunta usada:** Quero acompanhar a conta da minha mãe com ela sabendo. Como faço do jeito certo? e Estou esgotada cuidando da minha mãe
- **Revisão:** pendente

### Texto

> - No PANDORA a pessoa cuidada continua dona da conta: ela escolhe o que você vê, só pode ler, e tira o acesso quando quiser. Nada é movido em nome dela.
> - Se a família quiser um caminho formal, existe a tomada de decisão apoiada: a pessoa escolhe pelo menos duas pessoas de confiança para apoiá-la nas decisões da vida civil, fornecendo-lhes as informações para que ela mesma exerça a sua capacidade (Código Civil, art. 1.783-A) [n].
> - Para saber qual caminho serve ao caso de vocês, vale conversar com a Defensoria Pública ou com um advogado de confiança antes de assinar qualquer papel.
> - Cuidar de alguém todos os dias cansa, e pedir ajuda não é fraqueza. O cansaço de quem cuida é real e merece o mesmo respeito que o cuidado com quem você ama.
> - O cuidado pelo SUS inclui atenção psicossocial ao paciente e a quem convive com ele [n]. Procure a unidade básica de saúde ou o CRAS da sua cidade para saber o que há de apoio e de grupos de cuidadores.
> - Há também atendimento em casa: o programa Melhor em Casa acompanha o paciente em domicílio [n].
> - Dividir o custo e as tarefas com a família alivia: no PANDORA, em Início, Cuidado, aba Custos, o relatório mostra os valores e a parte de cada pessoa.

### Trechos citados

- `codigo-civil`: “A tomada de decisão apoiada é o processo pelo qual a pessoa com deficiência elege”
- `sus-alzheimer`: “atenção psicossocial ao paciente e familiares”
- `sus-alzheimer`: “Por meio do Programa Melhor em Casa”

## 28. Cuidado: o que a cuidadora vê e o texto para a família (tela)

- **Quando aparece:** Na tela “Cuidar de alguém” (Início). Os textos de “o que aparece” e “o que não aparece” são da API (`apps/api/src/pandora_api/dominio/cuidado.py`) e aparecem para quem convida, para quem recebe o convite e no painel. O texto para a família é montado no mesmo arquivo quando a pessoa pede, e só copia o que ela marcou. Nada é enviado: a pessoa copia e leva à conversa.
- **Revisão:** pendente

### O que a cuidadora vê (escolha da titular, item por item)

> - **Renda:** A renda do último mês fechado.
> - **Gastos:** O total de gastos e quanto foi do essencial, sem lançamento por lançamento.
> - **Descontos:** Descontos que se repetem no benefício, para conferir se foram autorizados.
> - **Pix:** Avisos de Pix à noite ou muito acima do que a conta costuma enviar: dia, hora e valor, sem o nome.

### O que nunca aparece

> Nenhum lançamento, saldo, dívida, compra ou conversa. A cuidadora não movimenta dinheiro.

### Avisos do painel (tela)

> - “É só um aviso, pode ser normal. Ligue para a titular antes de qualquer coisa.”
> - “Se ela não reconhece algum desconto, vale conferir no Meu INSS e ligar para a central 135.”
> - Motivos do Pix: “de noite” (20h às 6h) e “valor bem acima do usual” (acima de R$ 200,00 e maior que todos os Pix dos 90 dias anteriores).
> - A palavra da família: “O app não guarda a palavra: só que ela existe e a dica que você escrever.”

### Texto para a família

> Custos do cuidado de Dona Lurdes, de 01/10/2026 a 01/12/2026
>
> 05/10  PIX ENVIADO ***  R$ 960,00 (uma linha por lançamento marcado)
>
> out/2026: R$ 1.550,00 (uma linha por mês)
> Total: R$ 4.650,00 (média de R$ 1.550,00 por mês)
>
> Dividido em 3 partes iguais: R$ 1.550,00 para cada pessoa.
> Quem pagou fica com a sua parte; cada uma das outras 2 repassa R$ 1.550,00.
> Cada linha é um lançamento do extrato de quem pagou: dá para conferir a data, a descrição e o valor.

### Trechos citados

Nenhum: são textos do produto, sem citação. O texto do convite e a tomada de decisão apoiada (Código Civil, art. 1.783-A) aparecem na conversa (tema 27).

## 29. Open Finance: busca automática e código da contraparte (telas)

Texto das telas, sem citação. Escrito em 08/12/2026. **Aguardando revisão da equipe.**

### Textos

- **Cartão Open Finance (Início):** “Com o banco conectado, o PANDORA busca lançamentos novos sozinho, em geral a cada 6 horas, sem você abrir o app. Para parar, desconecte o banco (isso apaga o que veio dele) ou revogue a autorização em Minha conta.”
- **Cartão Open Finance (Início):** “O CPF ou CNPJ de quem pagou ou recebeu uma transferência não é guardado. No lugar dele pode ficar um código embaralhado, para a categoria que você corrigir não passar para outra pessoa ou empresa.”
- **Minha conta:** “Com um banco conectado, a autorização também vale para a busca automática de lançamentos. Revogar para a busca.”
- **Perguntas da abertura:** “Ambiente de testes (sandbox), só leitura. Depois, busca lançamentos novos sozinho.”

### O que o código faz

- O intervalo vem de `PANDORA_SINCRONIZACAO_HORAS` (6 de fábrica; 0 desliga). As telas não leem esse valor: quem mudar o intervalo precisa rever o texto.
- O código é um HMAC do documento com a chave do servidor, separado por usuário. É dado pseudonimizado, não anônimo.

## Pontos para a equipe decidir

- **Dado de terceiro (tema 29).** O código vem do CPF ou CNPJ de outra pessoa, que não aceitou nada no PANDORA. Confirmar a base legal da LGPD.
- **Versão do termo (tema 29).** O termo continua `2026-11`: quem já aceitou não é avisado nem aceita de novo. Decidir se a mudança pede novo aceite.
- **Frases sem citação.** Os textos têm orientações práticas sem trecho próprio (por exemplo, não enviar Pix a site de aposta, conferir o extrato do FGTS, procurar a Defensoria Pública). Confirmar que podem ficar.
- **Medida provisória.** A MP 1.394/2026 vale desde 25/09/2026 e o Congresso tem até 04/03/2027 para votar. O teste `test_respostas_revisadas.py` passa a falhar depois de 04/01/2027 para lembrar a conferência.
- **Frases sem citação nos temas 5, 7 e 9.** Apagar aplicativos de aposta, ligar a Pausa Noturna, não enviar dinheiro a quem promete ganho alto e as orientações da tela do Pix.
- **Teto noturno e apostas (tema 5).** O teto de R$ 1.000,00 da Resolução BCB 142/2021 vale entre pessoas físicas. Pagamento a empresa não entra nele; para isso, o texto orienta a pessoa a baixar o limite no banco.
- **Resolução BCB 584/2026.** Entra em vigor em 01/01/2027 e altera a ementa e os arts. 1º, 2º-A, 2º-B, 4º e 6º-A da Resolução BCB 142/2021. No texto coletado, não reescreve o art. 2º, que sustenta o limite noturno e o prazo de 24 horas. Confirmar depois da vigência.
- **Resgate no mesmo dia (tema 6).** A fonte é uma notícia de 2021; confirmar o horário limite atual.
- **Prazo de 80 dias (tema 9).** A tela usa 80 dias a partir do Pix para listar os pagamentos; confirmar contra o regulamento do Pix em vigor.
- **Empréstimo informal (tema 13).** O plano não manda pagar mais nem parar de pagar: separa o que a pessoa já paga e indica a Defensoria. O app não calcula se a taxa cobrada passa do limite legal (o Decreto 22.626/1933 não está no acervo). Confirmar a conduta.
- **Resolução CMN 4.292/2013.** As fichas de Rafael citam essa norma para portabilidade, mas ela foi revogada pela Resolução CMN 5.057/2022, que é a que está no acervo.
- **Fichas sobre apostas.** As menções a operadoras autorizadas e à autoexclusão nelas são anteriores à proibição. O app responde pela regra atual.
- **Teto do rotativo (tema 10).** O app compara o saldo com o valor original informado, sem olhar a data da dívida. O limite do art. 28 da Lei 14.690 depende do § 1º e vale para dívidas contratadas a partir de janeiro de 2024 (conferir na Resolução CMN 5.112/2023). Decidir se o app deve pedir a data.
- **Loja falsa (temas 16 e 17).** Confirmar a afirmação de que o cartão permite contestar a compra (não há trecho do acervo para ela). O Decreto 7.962/2013, que obriga a loja a mostrar o CNPJ, ficou fora do acervo: a trava do golden barrou a reindexação (artigo_top3 caiu de 0,815 para 0,804).
- **Pagamento mínimo (tema 19).** O mínimo de 15% é um padrão do app quando a pessoa não informa o da fatura. A frase do teto supõe que o Conselho Monetário Nacional não aprovou limites próprios no prazo do § 1º, e trata a parte não paga como o valor original da dívida. Confirmar as duas leituras.
- **Depois do golpe (tema 18).** As orientações de denúncia, boletim de ocorrência e golpe de tarefa paga não têm trecho do acervo.
- **Troca de dívida (tema 15).** A conta usa só os juros informados, sem IOF, seguro ou tarifas. A condição de reduzir o limite do cheque especial, com R$ 500,00 de padrão, vem da ficha do Rafael. Confirmar a conduta.
- **Leis fora do acervo (temas 21 e 22).** A conferência da rescisão cita a Lei 4.090/1962, a CLT (arts. 146, 147, 457, 477 e 487) e o art. 7º, XVII da Constituição só na tela, com link do Planalto. A conversa não as cita, porque a regra é responder com trecho do acervo. Decidir se entram no acervo (o golden barrou outras leis desse tipo antes) e conferir os artigos e as contas com um profissional de pessoal ou contador.
- **Contas da rescisão (tema 22).** Frações de 15 dias, aviso proporcional, 13º com o aviso projetado e férias com 1/3 seguem a leitura usual da CLT. Os descontos (INSS e IR) não são conferidos. Confirmar a conduta e o aviso de pagamento em 10 dias.
- **Fôlego (tema 20).** A conta usa só o que a pessoa informou, sem rendimento, imposto ou 13º. A parcela do seguro-desemprego vem do extrato ou da tela; o app não consulta o governo.
- **Regra dos 60 dias e R$ 5.000,00 (tema 21).** É uma regra de proteção do app, não da lei. Confirmar o valor e o prazo. Sobre a franquia, a Lei 13.966/2019 (Circular de Oferta, prazo de 10 dias antes de pagar) não está no acervo; o texto só orienta a pedir a Circular.
- **Descontos no benefício (tema 23).** O app só vê que o desconto se repete na conta de quem recebe benefício; quem sabe se foi autorizado é a titular. Os passos citam as páginas do INSS no acervo (Extrato de Empréstimo Consignado, 135, bloqueio, consumidor.gov.br). Confirmar a conduta e o aviso de que o app não decide se o desconto é indevido.
- **Ligação pedindo Pix (tema 24).** O texto manda desligar e conferir pelo 135 ou pelo Meu INSS, e diz que ninguém do INSS pede Pix. O limite noturno de R$ 1.000,00 vale entre pessoas físicas (Resolução BCB 142/2021). A palavra-código é uma orientação do produto, sem fonte, e o app não guarda a palavra, só a dica.
- **Custo do cuidado e SUS (tema 25).** Os remédios para Alzheimer pelo CEAF citam o acervo (Ministério da Saúde); “quando a pessoa se encaixa” e “confirme na Secretaria de Saúde do seu estado” são ressalvas do texto, porque o acesso depende do protocolo clínico e do estado. A orientação de procurar a unidade básica de saúde ou o CRAS não tem fonte no acervo (não há página do CRAS coletada).
- **Antecipar parcelas (tema 26).** A conta usa só os valores que a pessoa escreveu e os juros do cadastro da dívida (sem IOF, seguro ou tarifas). A frase de que a economia do SUS e o ressarcimento só entram “quando o dinheiro estiver na sua conta” é uma conduta do produto. O CDC, art. 52, § 2º, é a base da liquidação antecipada.
- **Tomada de decisão apoiada (tema 27).** O art. 1.783-A do Código Civil é citado como caminho formal que a família pode querer; o texto não indica curatela nem procuração e manda procurar a Defensoria Pública ou um advogado. Confirmar a conduta.
- **Apoio a quem cuida (tema 27).** O protocolo de crise de quem cuida traz o CVV 188 e o CAPS, sem Jogadores Anônimos nem CAPS AD, salvo se a pessoa fala de aposta. O classificador ainda trata o esgotamento de quem cuida como crise; o texto compensa com a seção de apoio. Confirmar se o esgotamento deve virar crise.
- **Pix para a cuidadora (tema 28).** A ficha pede aviso para Pix acima de R$ 200,00 a destinatário novo. O extrato chega com o nome mascarado, então o app compara o valor com os Pix dos 90 dias anteriores. Confirmar o limite de R$ 200,00 e a janela.
