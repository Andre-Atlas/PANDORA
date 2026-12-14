# Alternativas ao Pluggy para ler contas bancárias

Levantamento de 14/12/2026. Preços e condições vêm das páginas listadas no fim e mudam sem aviso; várias são de
empresas que vendem o próprio produto. Nenhuma alternativa foi testada em código.

## Resumo

Para ler contas brasileiras **de graça e com dados reais**, a única opção encontrada é o **Meu Pluggy**, para uso
pessoal: cada pessoa lê as próprias contas, até 5 conexões, sem uso comercial. Para atender clientes, todas as
opções encontradas são pagas. A recomendação é **manter o Pluggy**, com o Meu Pluggy para uso real e o Sandbox
para demonstração, e deixar a importação de extrato como caminho que não depende de ninguém.

## Comparação

| Opção | Dados reais de graça | Preço publicado | Pessoa física | Observação |
|---|---|---|---|---|
| Meu Pluggy | Sim | Grátis | Sim, as próprias contas | Até 5 conexões, atualiza a cada 24 h, autorização vale 1 ano |
| Pluggy (plano pago) | Só no teste de 15 dias | Dados: a partir de R$ 2.500/mês; Pagamentos: R$ 500/mês | Exige produto | Sandbox grátis sem prazo |
| Belvo | Não | US$ 1.000/mês (plano Launch, página global) | Não, segundo terceiros | Sandbox grátis só com dados de teste; um blog cita R$ 1.500/mês para alguns segmentos |
| Klavi | Não informado | Sob consulta | Não informado | Voltada a crédito e risco |
| TecnoSpeed PlugBank | Não informado | Sob consulta | Não | Vende para empresas de software; 47 bancos |
| Nortcash API | Não | A partir de R$ 358/mês | Voltada a empresas | Contrato de 12 meses |
| Open Finance direto | Não se aplica | Não se aplica | Não | Só instituição autorizada pelo Banco Central |
| Enable Banking, SimpleFIN | Não cobrem bancos brasileiros | | | Europa, EUA e Canadá |
| Importação de extrato (OFX, CSV, XLSX, PDF) | Sim | Grátis | Sim | Já existe no PANDORA; é manual |

## Como usar o Meu Pluggy no PANDORA

O app já aceita as chaves da Pluggy por pessoa (cifradas no banco) e já trata o Meu Pluggy, que não aceita
atualização manual. Então não é preciso mudar código nem a configuração do servidor:

1. Criar a conta em `meu.pluggy.ai` e autorizar ali cada banco.
2. Em `dashboard.pluggy.ai`, com a mesma conta, ativar o conector **MeuPluggy** na aplicação.
3. No PANDORA, informar o Client ID e o Client Secret dessa aplicação no cartão do Open Finance.
4. Conectar pelo app e, na tela da Pluggy, escolher **MeuPluggy** (não o banco).

A documentação da Pluggy descreve a conexão pela aplicação Demo do painel. O caminho pela tela de conexão do
PANDORA ainda precisa ser testado com uma conta real.

## O que isso não resolve

- Um produto aberto a clientes precisa do plano pago de um agregador.
- Quem não quiser criar conta na Pluggy usa a importação de extrato.
- A autorização expira em um ano; depois as leituras voltam vazias até renovar.

## Fontes

- [Pluggy: uso pessoal com o Meu Pluggy](https://docs.pluggy.ai/pt/docs/guides/meu-pluggy-personal-use)
- [Pluggy: preços](https://www.pluggy.ai/en/pricing)
- [Belvo: preços](https://belvo.com/pricing)
- [Securo: alternativas ao Pluggy](https://blog.usesecuro.com/alternativas-ao-pluggy-conectar-bancos)
- [Nortcash: API de Open Finance no Brasil](https://www.nortcash.com.br/blog/api-open-finance)
