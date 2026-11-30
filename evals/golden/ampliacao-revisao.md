# Revisão do golden de ampliação

Para cada pergunta, confira três coisas:
- o trecho-ouro responde a pergunta sozinho;
- a resposta de referência diz só o que o trecho diz;
- a pergunta é algo que uma pessoa endividada perguntaria.

Depois, de `services/rag`:

```bash
PYTHONPATH=../.. uv run python -m evals.golden.ampliacao --aprovar a-001 a-002 --revisor SEU_NOME
PYTHONPATH=../.. uv run python -m evals.golden.ampliacao --rejeitar a-003 --revisor SEU_NOME
```

## bcb-relatorio-de-cidadania-financeira-2025

### a-001 · aprovado

**Pergunta:** Como a digitalização afetou a presença física do sistema financeiro no Brasil?

**Resposta de referência:** A digitalização levou à redução de agências e postos de atendimento eletrônico, enquanto houve aumento de postos de atendimento e correspondentes bancários.

**Trecho-ouro** (bcb-relatorio-de-cidadania-financeira-2025#s22): A presença física do sistema financeiro continuou sendo afetada pelo processo de digitalização verificado no RCF de 2021, com a redução na quantidade de agências e de postos de atendimento eletrônico (PAE) e o aumento da quantidade de postos de atendimento (PA) e de correspondentes bancários (Tabela 1.1.4).

### a-002 · aprovado

**Pergunta:** Por que as mulheres empreendedoras têm dificuldade em acessar linhas de crédito no Brasil?

**Resposta de referência:** As mulheres empreendedoras enfrentam desafios como a desigualdade no trabalho doméstico e de cuidados, além da falta de políticas que considerem a conciliação entre trabalho e maternidade, o que dificulta o acesso ao financiamento.

**Trecho-ouro** (bcb-relatorio-de-cidadania-financeira-2025#s161): Essas dificuldades são relacionadas, por exemplo, à desigualdade da carga de trabalho doméstico e de cuidados que ainda se perpetua na sociedade brasileira.

### a-003 · aprovado

**Pergunta:** Qual é a porcentagem da população brasileira com acesso a crédito em 2024?

**Resposta de referência:** Em 2024, cerca de 74% da população com relacionamento bancário no Brasil tinha acesso a crédito.

**Trecho-ouro** (bcb-relatorio-de-cidadania-financeira-2025#s58): Em 2024, o Brasil tinha quase 130 milhões de pessoas com exposição a crédito27, cerca de 74% da população com relacionamento bancário (Gráfico 1.1.12).

### a-004 · aprovado

**Pergunta:** Qual é a principal desvantagem que a população e os investidores veem em aplicar dinheiro em investimentos financeiros?

**Resposta de referência:** A principal desvantagem é o risco de perder dinheiro ou ter prejuízo se precisar resgatar o investimento antes do prazo.

**Trecho-ouro** (bcb-relatorio-de-cidadania-financeira-2025#s54): Correr o risco de perder Ter prejuízo se precisar

## mj-superendividamento

### a-005 · aprovado

**Pergunta:** O que é o Registrato Bacen e para que serve?

**Resposta de referência:** O Registrato Bacen é um sistema do Banco Central que fornece relatórios sobre relacionamentos e operações financeiras dos cidadãos.

**Trecho-ouro** (mj-superendividamento#s2): O Registrato Bacen é um sistema administrado pelo Banco Central que permite aos cidadãos terem acesso pela internet, de forma rápida e segura, a relatórios contendo informações sobre seus relacionamentos com as instituições financeiras, operações de crédito e de câmbio.

### a-006 · aprovado

**Pergunta:** O que é o mutirão Renegocia e como posso participar?

**Resposta de referência:** O Renegocia é um mutirão coordenado pela Senacon/MJSP para ajudar consumidores a negociar dívidas com instituições financeiras e empresas de serviços públicos.

**Trecho-ouro** (mj-superendividamento#s1): No ar a 2ª edição do Renegocia, mutirão de negociação de dívidas, coordenado pela Senacon/MJSP, com a participação de Procons, para ajudar os consumidores na prevenção e tratamento do endividamento.

## stj-prazo-para-devedor-fiduciante-quitar-divida-apos

### a-007 · aprovado

**Pergunta:** Como deve ser contado o prazo de cinco dias para quitar a dívida após a apreensão do bem em uma alienação fiduciária?

**Resposta de referência:** O prazo deve ser contado em dias corridos, não em dias úteis, pois é de natureza material.

**Trecho-ouro** (stj-prazo-para-devedor-fiduciante-quitar-divida-apos#s1): Por isso, mesmo na vigência do Código de Processo Civil de 2015 (CPC/2015), o prazo deve ser contado em dias corridos, não em dias úteis.

## bcb-folheto-bcb-como-pagar-as-contas

### a-008 · aprovado

**Pergunta:** Como posso organizar melhor o pagamento das minhas contas?

**Resposta de referência:** Escolha datas de vencimento que te ajudem a concentrar todas as faturas em um mesmo dia ou período do mês.

**Trecho-ouro** (bcb-folheto-bcb-como-pagar-as-contas#s4): É um facilitador para a sua organização, pois permite concentrar todas as faturas em um mesmo dia ou período do mês.

### a-009 · aprovado

**Pergunta:** Como posso lidar melhor com o pagamento de contas rotineiras?

**Resposta de referência:** É importante pagar as contas próximo da data em que você recebe seu salário ou renda para gerenciar melhor suas finanças.

**Trecho-ouro** (bcb-folheto-bcb-como-pagar-as-contas#s1): Ao longo da vida, estamos sujeitos a pagar contas das mais diversas naturezas. Como lidar sabiamente com essa situação tão rotineira?

### a-010 · aprovado

**Pergunta:** Como posso evitar pagar juros por esquecer de pagar minhas contas a tempo?

**Resposta de referência:** Pode-se usar o débito automático para evitar juros por atraso, mas é importante garantir que a conta bancária tenha saldo suficiente.

**Trecho-ouro** (bcb-folheto-bcb-como-pagar-as-contas#s3): A comodidade do débito automático é interessante, e pode livrá-lo de pagar juros por se esquecer de pagar a conta em dia. Mas tome cuidado ao escolher esse método.Você deve estar atento para que sua conta- corrente tenha saldo (recurso) suficiente na data do débito.

### a-011 · aprovado

**Pergunta:** Como posso evitar o desperdício de dinheiro com juros e multas?

**Resposta de referência:** Pague suas contas no vencimento para evitar juros e multas.

**Trecho-ouro** (bcb-folheto-bcb-como-pagar-as-contas#s2): Uma das bases da boa educação financeira é ter o hábito de pagar as contas no vencimento.Assim, você não desperdiça dinheiro, pagando juros e multas por atrasos.

## bcb-folheto-bcb-elimine-o-desperdicio

### a-012 · aprovado

**Pergunta:** Como posso melhorar minha situação financeira imediatamente?

**Resposta de referência:** Elimine o desperdício, altere comportamentos e utilize melhor seus recursos financeiros e naturais.

**Trecho-ouro** (bcb-folheto-bcb-elimine-o-desperdicio#s2): Essa é uma excelente forma de fazer seu dinheiro render, ou seja, de utilizar melhor os seus próprios recursos e os recursos naturais, que também pertencem às gerações futuras.

## bcb-folheto-bcb-orcamento-pessoal

### a-013 · aprovado

**Pergunta:** Como posso começar a elaborar um orçamento financeiro mensal?

**Resposta de referência:** Comece anotando todas as suas despesas, registrando gastos diários com detalhes básicos como local, valor e forma de pagamento.

**Trecho-ouro** (bcb-folheto-bcb-orcamento-pessoal#s5): Comece anotando todas as suas despesas. Reserve uma pequena parte do seu tempo para registrar todos os seus gastos diários e torne isso um hábito. Não é preciso fornecer muitos detalhes, apenas anote com o que ou onde gastou (padaria, mercado, ônibus, gasolina, restaurante, contas pagas), a quantia gasta e o meio de pagamento utilizado (cheque, dinheiro, cartão ou outros).

### a-014 · aprovado

**Pergunta:** Como devo organizar minhas despesas e receitas no orçamento pessoal?

**Resposta de referência:** Agrupe as receitas e despesas em categorias como Habitação, Alimentação, Saúde, Educação, Transporte, Vestuário, Lazer e Financeiro para monitorar melhor o fluxo de dinheiro.

**Trecho-ouro** (bcb-folheto-bcb-orcamento-pessoal#s3): Uma possibilidade de categorias de agrupamentos seria: Habitação,Alimentação, Saúde, Educação, Transporte,Vestuário, Lazer e Financeiro.

### a-015 · aprovado

**Pergunta:** Qual é a importância do orçamento pessoal para o planejamento financeiro?

**Resposta de referência:** O orçamento pessoal ajuda a conhecer a situação financeira atual, definir prioridades, entender hábitos de consumo e organizar a vida financeira.

**Trecho-ouro** (bcb-folheto-bcb-orcamento-pessoal#s4): O orçamento é um instrumento fundamental para você cuidar melhor de suas finanças pessoais, uma vez que permite o planejamento de como irá gastar o seu dinheiro.

### a-016 · aprovado

**Pergunta:** Como posso começar a fazer um orçamento pessoal se não sei quanto gasto em cada categoria?

**Resposta de referência:** Comece anotando suas receitas e despesas, mesmo que inicialmente não saiba exatamente quanto gasta em cada categoria.

**Trecho-ouro** (bcb-folheto-bcb-orcamento-pessoal#s1): Apenas comece a pensar em fazer o orçamento. Comece a anotar suas receitas e despesas.

## bcb-glossario-de-cidadania-financeira-bcb

### a-017 · aprovado

**Pergunta:** O que é um sacador e como ele se relaciona com um documento de crédito?

**Resposta de referência:** O sacador é quem emite um documento de crédito, como boleto, cheque ou duplicata, para receber o pagamento de uma dívida.

**Trecho-ouro** (bcb-glossario-de-cidadania-financeira-bcb#s80): O sacador (conceito que se confunde com cedente, emitente ou emissor, no contexto bancário e comercial) é quem emite o documento de crédito (boleto, cheque, duplicata, letra de câmbio, letra promissória).

### a-018 · aprovado

**Pergunta:** O que é o INPC e como ele difere do IPCA?

**Resposta de referência:** O INPC é um indicador que mede a variação de preços de uma cesta de produtos e serviços consumidos por famílias com renda de 1 a 5 salários mínimos, focando em itens básicos como alimentação, habitação, vestuário e transporte.

**Trecho-ouro** (bcb-glossario-de-cidadania-financeira-bcb#s47): A diferença em relação ao IPCA é que o INPC exibe a variação do custo de vida médio apenas de famílias com renda mensal de 1 a 5 salários mínimos, cujo rendimento é majoritariamente gasto em itens básicos, como alimentação, habitação, vestuário e transporte.

### a-019 · aprovado

**Pergunta:** O que é o programa Aprender Valor do Banco Central?

**Resposta de referência:** É um programa gratuito que oferece aulas prontas e cursos on-line para professores e gestores, integrando educação financeira às disciplinas do ensino fundamental.

**Trecho-ouro** (bcb-glossario-de-cidadania-financeira-bcb#s5): O programa oferece projetos escolares com aulas prontas em que o conteúdo é apresentado de forma transversal e integrada às disciplinas curriculares obrigatórias, de acordo com a Base Nacional Comum Curricular (BNCC).

### a-020 · aprovado

**Pergunta:** O que é uma sociedade de crédito, financiamento e investimento (SCFI)?

**Resposta de referência:** As SCFIs são instituições privadas que oferecem empréstimos, financiamentos e capital de giro, focando em bens duráveis e crédito ao consumidor, captando recursos por meio de emissão de títulos financeiros.

**Trecho-ouro** (bcb-glossario-de-cidadania-financeira-bcb#s39): As Sociedades de Crédito, Financiamento e Investimento (SCFI), popularmente conhecidas como financeiras, são instituições privadas não bancárias que concedem empréstimos, financiamentos e capital de giro, com foco especial em bens duráveis, veículos e crédito ao consumidor.

## bcb-guia-de-excelencia-na-oferta-de-produtos-e-servi

### a-021 · aprovado

**Pergunta:** Como as instituições financeiras devem proceder ao oferecer crédito por meio de canais eletrônicos?

**Resposta de referência:** As instituições devem evitar oferecer crédito na primeira tela e fornecer opções como 'Iniciar processo' ou 'Saiba mais', além de permitir que o cliente rejeite anúncios e defina como deseja receber ofertas de crédito.

**Trecho-ouro** (bcb-guia-de-excelencia-na-oferta-de-produtos-e-servi#s7): 2.4.2 nesses canais, quando houver a publicidade de operação de crédito, em vez da opção “Contratar” na tela, oferecer a opção “Iniciar processo” ou “Saiba mais”, que remeta o consumidor às informações relevantes para sua tomada de decisão.

### a-022 · aprovado

**Pergunta:** Como deve ser feita a autorização do débito em conta em caso de atraso no pagamento de uma operação de crédito?

**Resposta de referência:** A autorização deve ser realizada por meio de um opt-in, garantindo que o cliente esteja ciente e concorde com essa forma de cobrança.

**Trecho-ouro** (bcb-guia-de-excelencia-na-oferta-de-produtos-e-servi#s18): No contrato da operação de crédito, a autorização de débito em conta de depósitos ou de pagamentos, em caso de atraso no pagamento das parcelas deve ser realizado por meio de dispositivo opt-in.

### a-023 · aprovado

**Pergunta:** Como as instituições financeiras devem lidar com clientes superendividados durante a renegociação de dívidas?

**Resposta de referência:** As instituições devem evitar oferecer novos produtos ou crédito adicional e suspender o cheque especial automaticamente após a renegociação.

**Trecho-ouro** (bcb-guia-de-excelencia-na-oferta-de-produtos-e-servi#s24): Para clientes em inadimplência ou com dificuldade de pagamento, evitar renegociações de dívidas que envolvam “troca com troco” ou inclusão de novos produtos na negociação, como seguros.

### a-024 · aprovado

**Pergunta:** O que deve ser incluído na folha de rosto de um contrato de empréstimo para facilitar a compreensão do cliente?

**Resposta de referência:** A folha de rosto deve incluir informações essenciais como número do contrato, valor do empréstimo, CET, montante e data de vencimento das prestações, e consequências de atraso no pagamento.

**Trecho-ouro** (bcb-guia-de-excelencia-na-oferta-de-produtos-e-servi#s11): Destacar em folha de rosto, usando linguagem de fácil compreensão, informações essenciais do contrato, principais características do produto e principais obrigações do cliente e da instituição financeira, sendo, no mínimo:

## bcb-relatorio-de-letramento-financeiro-bcb

### a-025 · aprovado

**Pergunta:** Como o efeito Dunning-Kruger se manifesta na avaliação do conhecimento financeiro?

**Resposta de referência:** Pessoas com baixo conhecimento financeiro tendem a superestimar suas habilidades, enquanto as com maior conhecimento tendem a subestimar-se, pois não reconhecem suas limitações.

**Trecho-ouro** (bcb-relatorio-de-letramento-financeiro-bcb#s92): Tal efeito é um fenômeno psicológico em que pessoas com baixo conhecimento ou habilidade em determinada área tendem a superestimar sua competência, enquanto pessoas com maior conhecimento tendem a subestimar-se (KRUGER e DUNNING, 1999).

### a-026 · aprovado

**Pergunta:** O que é o Fundo Garantidor de Créditos (FGC) e qual é a sua importância para os clientes em caso de falência de uma instituição financeira?

**Resposta de referência:** O FGC é uma instituição que fornece cobertura aos clientes em caso de falência de uma instituição financeira, sendo percebida positivamente pela maioria dos entrevistados.

**Trecho-ouro** (bcb-relatorio-de-letramento-financeiro-bcb#s105): Informados acerca do FGC e de sua função, os entrevistados foram convidados a opinar sobre a importância da instituição para a sociedade, os bancos e o governo.

### a-027 · aprovado

**Pergunta:** Como são analisados os dados de conhecimento, uso e aquisição de produtos financeiros?

**Resposta de referência:** Os dados são analisados isoladamente, calculando-se o percentual de cada produto em relação ao total de respondentes. A análise de uso e aquisição é feita apenas para quem conhece o produto.

**Trecho-ouro** (bcb-relatorio-de-letramento-financeiro-bcb#s40): Para a análise, optou-se por analisar os dados isoladamente, sendo o percentual de cada produto e serviço testado calculado em relação ao total de respondentes, 2 mil. As perguntas de uso e aquisição foram estimuladas apenas para aqueles que reportaram conhecer o produto ou serviço.

### a-028 · aprovado

**Pergunta:** Como a preocupação com a durabilidade do dinheiro varia entre diferentes grupos sociais?

**Resposta de referência:** A preocupação com a durabilidade do dinheiro é maior entre pessoas de 45 a 59 anos com renda familiar de até dois salários-mínimos.

**Trecho-ouro** (bcb-relatorio-de-letramento-financeiro-bcb#s66): preocupação com a durabilidade do dinheiro (categoria totalmente) é maior e estatisticamente significativa entre entrevistados na faixa de 45 a 59 anos e com renda familiar mensal de até dois salários-mínimos.

## bcb-serie-cidadania-financeira-estudos-sobre-educaca

### a-029 · aprovado

**Pergunta:** Como foram analisados os subgrupos de estudantes na pesquisa de educação financeira?

**Resposta de referência:** Os subgrupos foram analisados usando um modelo de regressão linear multinível, ajustado por ano escolar, região e área de localização.

**Trecho-ouro** (bcb-serie-cidadania-financeira-estudos-sobre-educaca#s24): Na sequência do estudo, os subgrupos formados nas árvores de decisão, ajustados por ano escolar, região e área de localização, foram também analisados via modelo de regressão linear multinível, utilizando a amostra global com todos os anos de escolaridade avaliados.

### a-030 · aprovado

**Pergunta:** Qual órgão do governo brasileiro oferece recursos educacionais gratuitos para escolas sobre educação financeira?

**Resposta de referência:** O Banco Central do Brasil oferece recursos educacionais gratuitos para escolas através do programa Aprender Valor.

**Trecho-ouro** (bcb-serie-cidadania-financeira-estudos-sobre-educaca#s7): Desde 2020, o Banco Central do Brasil (BC) oferece a elas recursos educacionais gratuitos por meio do programa Aprender Valor1.

### a-031 · aprovado

**Pergunta:** O que o programa Aprender Valor oferece às escolas?

**Resposta de referência:** O programa oferece cursos de formação para professores e gestores, projetos escolares que integram educação financeira em várias disciplinas e avaliações de aprendizagem para turmas específicas.

**Trecho-ouro** (bcb-serie-cidadania-financeira-estudos-sobre-educaca#s8): O programa oferece gratuitamente às escolas e às redes de ensino, por meio de uma plataforma on-line: a. cursos de formação para professores e gestores, que preparam esses profissionais para aplicar o programa na escola, incluindo um módulo de Educação Financeira Pessoal; b. projetos escolares que integram reflexões sobre educação financeira às aulas de língua portuguesa, matemática, geografia e história para todos os anos escolares do ensino fundamental (do 1º ao 9º ano); e c. avaliações de aprendizagem, isso é, testes de letramento financeiro para as turmas do 3º, 5º, 7º e 9º anos do ensino fundamental.

### a-032 · aprovado

**Pergunta:** Qual foi o objetivo do programa Aprender Valor do Banco Central do Brasil?

**Resposta de referência:** O programa Aprender Valor visa apoiar escolas e redes de ensino na integração da educação financeira no ensino fundamental.

**Trecho-ouro** (bcb-serie-cidadania-financeira-estudos-sobre-educaca#s3): O programa Aprender Valor é uma iniciativa do Banco Central do Brasil com o objetivo de apoiar escolas e redes de ensino no desenvolvimento da educação financeira como tema transversal no ensino fundamental no país.

## defensoria-perfil-do-consumidor-superendividado-e-a-atuacao

### a-033 · aprovado

**Pergunta:** Qual é a profissão mais comum entre os consumidores superendividados?

**Resposta de referência:** A maioria dos consumidores superendividados é do serviço público, representando 68% dos casos.

**Trecho-ouro** (defensoria-perfil-do-consumidor-superendividado-e-a-atuacao#s7): Do total, 55 consumidores disseram ser do serviço público, o que corresponde a 68% dos casos com informação, sendo 37 ativos e 18 inativos.

### a-034 · aprovado

**Pergunta:** Quais são as principais modalidades de crédito utilizadas pelos consumidores?

**Resposta de referência:** As principais modalidades são crédito consignado, cartão de crédito, cartão de crédito consignado, empréstimo pessoal, CDC, cheque especial e renegociação de débito, que juntas representam 82,9% das operações de crédito.

**Trecho-ouro** (defensoria-perfil-do-consumidor-superendividado-e-a-atuacao#s10): As operações de crédito mais utilizadas pelos consumidores junto às diversas instituições são: crédito consignado; cartão de crédito; cartão de crédito consignado; empréstimo/crédito pessoal; CDC - Crédito Direto ao Consumidor; cheque especial e operações de renegociação de débito/dívida – acordo. Juntas somam 82,9% do total das operações de crédito contabilizadas, destacando-se o crédito consignado, que aparece em 41,8% dos casos.

### a-035 · aprovado

**Pergunta:** Qual é a distribuição de gênero entre os consumidores superendividados?

**Resposta de referência:** A maioria dos consumidores superendividados é feminina, representando 66% do total.

**Trecho-ouro** (defensoria-perfil-do-consumidor-superendividado-e-a-atuacao#s4): Gênero Quantidade % Feminino 63 66% Masculino 32 34% Total 95 100%

### a-036 · aprovado

**Pergunta:** Como é calculado o estoque total de dívida dos consumidores (ETDC) e o estoque médio de dívida por consumidor (EMDC)?

**Resposta de referência:** O ETDC é a soma de todos os empréstimos consignados, cartões de crédito e obrigações em conta corrente. O EMDC é a média do estoque total das modalidades informadas por consumidor.

**Trecho-ouro** (defensoria-perfil-do-consumidor-superendividado-e-a-atuacao#s21): O valor referente ao estoque total da dívida dos consumidores (ETDC) corresponde ao somatório dos empréstimos consignados, dos cartões de crédito, das obrigações debitadas em conta corrente, das obrigações desvinculadas da conta corrente, com todas as instituições, sendo adimplentes ou não.

## mj-produto-2-cenario-superendividamento-no-brasil-e

### a-037 · aprovado

**Pergunta:** Quais são os estados brasileiros com a maior porcentagem de população endividada em maio de 2021, segundo a Serasa Experian?

**Resposta de referência:** Os estados com maior porcentagem de população endividada são Amazonas, Mato Grosso, Acre e Rio de Janeiro.

**Trecho-ouro** (mj-produto-2-cenario-superendividamento-no-brasil-e#s26): Segundo análise de dados publicada pela Serasa Experian, em maio de 2021, os estados que possuem a maior parcela da população endividada são Amazonas, Mato Grosso, Acre e Rio de Janeiro.

### a-038 · aprovado

**Pergunta:** O superendividamento pode causar quais problemas econômicos?

**Resposta de referência:** O superendividamento pode levar à perda de produtividade, desemprego prolongado e desaceleração econômica, afetando a oferta de produtos no mercado.

**Trecho-ouro** (mj-produto-2-cenario-superendividamento-no-brasil-e#s40): Ademais, Soares (2013) adverte que o excessivo endividamento impõe sérios problemas econômicos, em termos de perda de produtividade de segmentos da população que, sob o fardo do débito, tem ceifado sua liberdade e debilitado sua capacidade produtiva.

### a-039 · aprovado

**Pergunta:** O que é um acordo judicial entre credor e consumidor e quais são suas vantagens?

**Resposta de referência:** O acordo judicial entre credor e consumidor é um título judicial que permite ao consumidor sair do SPC com o primeiro pagamento e ao credor recuperar dívidas consideradas perdidas.

**Trecho-ouro** (mj-produto-2-cenario-superendividamento-no-brasil-e#s47): O acordo entre o credor e o consumidor, em audiência, é considerado um título judicial. Essa sentença/título apresenta várias vantagens: para o fornecedor, poupa o processo de conhecimento e permite recuperar dívidas muitas vezes consideradas já perdidas pelos fornecedores (geralmente o acordo prevê o pagamento, em primeiro lugar, das dívidas pequenas, deixando as maiores e o próprio consignado para depois); e para o consumidor de boa-fé, permite, já no primeiro pagamento a qualquer dos credores, a retirada do seu nome do SPC (e outros bancos de dados negativos) e mantém plena sua dignidade (e de sua família)

### a-040 · aprovado

**Pergunta:** Qual é o percentual máximo da renda que pode ser comprometida por financiamentos habitacionais?

**Resposta de referência:** O percentual máximo da renda bruta comprometido por financiamentos habitacionais é de 30%, conforme a Lei nº 8.692 de 1993.

**Trecho-ouro** (mj-produto-2-cenario-superendividamento-no-brasil-e#s14): A título exemplificativo, o Art. 2º da Lei nº 8.692, de 28 de julho de 1993, que disciplina aspectos relevantes relacionados aos financiamentos habitacionais pautados no Sistema Financeiro de Habitação, estipula que o percentual máximo da renda bruta do consumidor que poderá ser comprometida em função da celebração de citados financiamentos é de 30% (trinta por cento), para fins de pagamento dos encargos mensais aplicáveis.
