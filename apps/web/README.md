# PANDORA · app web (PWA)

App em Next.js 16 e TypeScript, montado sobre o [design system](../../frontend/design-system/README.md). Issue de origem: #61.

## Como rodar

Na raiz do repositório:

```bash
npm install
npm run dev        # http://localhost:3000
npm test           # Vitest
npm run lint       # ESLint com as regras de acessibilidade (jsx-a11y)
npm run typecheck
npm run build
```

Para testar a instalação como PWA, rode `npm run build && npm start -w @pandora/web` e abra no Chrome ou Edge. Em DevTools → Application → Manifest, o app deve aparecer como instalável.

### O app com a API

O app só mostra dados reais: sem a API, cada tela diz que não conseguiu carregar. Na raiz do repositório, um comando sobe os bancos, a API e o web no Docker, mais o RAG e os agentes na máquina (precisa do Docker, do `uv` e do Ollama com os modelos que o script confere):

```bash
scripts/homolog.sh          # web em :3000, API em :8000, RAG em :8010
```

Para mexer no web com recarga automática, pare só o contêiner do web e rode o servidor de desenvolvimento no lugar:

```bash
docker compose stop web
```

```bash
npm run dev
```

A URL da API vem de `NEXT_PUBLIC_PANDORA_API_URL` (padrão `http://localhost:8000`). O Next fixa essa variável no build.

### O caminho da pessoa

Abertura → perguntas → aceite de "O combinado" → `/entrar` (criar conta ou entrar) → o aceite vira um consentimento em `POST /consentimentos`, as respostas respondidas vão para `PATCH /perfil` → Início. Todas as telas do grupo `(app)` pedem sessão (`PortaoConta`). O token fica no `localStorage` até vencer (`expira_em`) ou a API responder 401.

| Tela | O que mostra e faz | Rotas da API |
|---|---|---|
| Início | Envio de extrato (CSV, OFX ou PDF), Open Finance, Raio-X do mês, correção de categoria, score, aviso de trava valendo e de quando o dinheiro entra | `/extratos`, `/open-finance/*`, `/raio-x`, `/transacoes`, `/score`, `/travas`, `/apostas/repasse` |
| Dívidas | Mapa com CET comparado à média do Banco Central, plano Avalanche ou Bola de Neve, cadastro manual, simulação de renovação com troco, dossiê em PDF | `/dividas`, `/plano`, `/dossie` |
| Metas e previsão | Reserva, previsão de 30/60/90 dias, piso de renda, metas, simulação e perfil de investidor | `/reserva*`, `/previsao`, `/orcamento/piso`, `/metas`, `/suitability*` |
| Elpis | Pergunta escrita, com anexo ou falada; resposta com fontes, veredito e áudio | `/chat`, `/chat/anexos`, `/chat/preparar` |
| Trilha | Lições geradas pelo RAG, com fontes; o progresso fica no navegador | `/trilha*` |
| Guardião | Guia do MED, retrato das apostas, lançamentos fora do padrão, travas voluntárias, autoexclusão | `/apostas`, `/atipicos`, `/travas` |
| Conferir boleto ou Pix | Foto, PDF, linha digitável ou Pix copia e cola; veredito e roteiro do MED | `/verificacoes` |
| Minha conta | Números informados, consentimentos, tema, apagar tudo e sair | `/eu`, `/perfil`, `/consentimentos`, `/eu/dados` |

Quem calcula é a API: o app só formata e mostra (RNF03). Quando faltam dados, a API responde 409 e a tela repete o que falta, com o atalho para "Minha conta".

**Open Finance (Pluggy, sandbox).** O app pede uma chave de uso único (`POST /open-finance/token`) e abre a tela do agregador (`pluggy-connect-sdk`, carregado só no toque). A senha do banco é digitada lá: o PANDORA recebe só o identificador da conexão. Sem `PLUGGY_CLIENT_ID` e `PLUGGY_CLIENT_SECRET` na API, o cartão avisa que o serviço não respondeu.

**Anexos.** Até 5 MB, em imagem, PDF ou áudio. A gravação de voz usa o `MediaRecorder` do navegador, tem limite de 60 segundos e pede o microfone só no toque. Cancelar descarta o áudio.

## Teste de ponta a ponta

Percorre o app inteiro com uma conta nova (cadastro, extrato, dívidas, plano, dossiê, metas, Guardião, verificação, Elpis por texto, anexo e voz, crise, trilha e exclusão da conta) contra o ambiente local, com banco, API, RAG e modelos de verdade. Por isso não roda no CI.

```bash
scripts/homolog.sh subir
```

```bash
npx playwright install chromium
```

```bash
npm run e2e -w @pandora/web
```

- Os dados são sintéticos (`e2e/dados.ts`) e a conta criada é apagada no último teste.
- O "microfone" toca um arquivo de voz do repositório pelo Web Audio (`e2e/microfone.ts`); gravação, envio e transcrição são os reais.
- A tela da Pluggy só é aberta: aceitar os termos e entrar no banco de teste é com a pessoa.
- Resultados e tempos de resposta ficam em `apps/web/e2e-resultados/` (fora do git).

## Como está organizado

```
app/
  layout.tsx          tokens.css + bundle.css, tema e provedores
  manifest.ts         manifesto do PWA (cores lidas de tokens.json)
  page.tsx            Abertura, a página de entrada (sem navegação)
  (app)/layout.tsx    casca com navegação para as abas
  (app)/inicio/ dividas/ elpis/ trilha/ guardiao/   uma rota por aba
  (app)/inicio/metas/                 Metas e previsão (tela 7), aberta pelo Início
  (app)/inicio/conta/                 Minha conta e dados, aberta pelo Início
  (fluxo)/layout.tsx  casca de tela cheia, sem navegação
  (fluxo)/comecar/    perguntas da Abertura (telas 1b a 1d)
  (fluxo)/entrar/     criar conta ou entrar
  (fluxo)/trilha/licao/        lição da trilha (tela 5b)
  (fluxo)/guardiao/autoexclusao/  guia de autoexclusão
  (fluxo)/guardiao/verificacao/  conferir boleto ou Pix, em leitura ampliada (E2)
components/
  CascaApp.tsx        conteúdo + navegação (ou a tela de crise)
  abertura/           página de entrada, perguntas e o portão da abertura
  conta/              login e cadastro, e o portão que pede sessão
  telas/              uma tela por rota, montada com os componentes do design system
  dividas/ metas/ elpis/ guardiao/ openFinance/   as partes de cada tela
  Estados.tsx         carregando, erro e o próximo passo conforme a resposta da API
  Campos.tsx          campo, seleção e botão de dois toques para ações que apagam
  useCarregar.ts      busca de dados e envio de ações, com cancelamento
  Controlados.tsx     peças do design system que ainda não aceitam handlers, refeitas com as mesmas classes
  crise/              fluxo de crise: estado, tela e entrada pelo Guardião
  BotaoLink.tsx       link com a aparência do Botao (ligar, abrir página)
  NavegacaoInferior.tsx   NavBase ligada ao roteador
  TemaProvider.tsx    preferência de tema (Sistema, Claro, Escuro)
  SeletorTema.tsx     Segmento para trocar o tema
lib/
  api/                cliente da API e tipos do contrato (esquema.d.ts é gerado)
  pandora/            carregamento do bundle.js e usePandora()
  tema.ts             regras do tema e script que roda antes da pintura
  tokens.ts           leitura de tokens.json para onde CSS não chega
  navegacao.ts        abas e rotas
  abertura/portao.ts  a abertura aparece a cada sessão nova
  conta/              sessão, respostas pendentes e consentimento depois do login
  formato.ts          reais, taxas, datas e meses em pt-BR; lê o valor digitado em centavos
  anexos.ts           limite de tamanho dos anexos
  elpis/entrega.ts    leva a pergunta do Início para a Elpis
  openFinance/tela.ts abre a tela do agregador
  dividas/nomes.ts    nomes das modalidades de dívida
  crise/contatos.ts   contatos de apoio, cada um com a fonte oficial conferida
  guardiao/fontes.ts  normas e links do guia de autoexclusão, com data de revisão
  trilha/progresso.ts etapas concluídas, guardadas no navegador
test/                 API simulada e utilitários dos testes
scripts/gerar-icones.mjs  ícones do PWA a partir da marca
```

## Tipos da API

`lib/api/esquema.d.ts` é gerado de `apps/api/openapi.json` com `npm run api:tipos -w @pandora/web`. Não edite à mão. Use os nomes curtos de `lib/api/tipos.ts`:

```ts
import type { Transacao, RespostaChat } from "@/lib/api/tipos";
```

Se a API mudar e os tipos ficarem para trás, o teste `lib/api/esquema.test.ts` falha.

## Decisões

**O design system é um pacote do workspace.** `frontend/design-system` virou `@pandora/design-system`. O app importa tokens, CSS e componentes de lá, sem copiar nada. Quando o design system mudar, o app muda junto.

**O `bundle.js` é carregado só no navegador.** Ele foi feito para `<script>`: lê `window.React` ao rodar e publica os componentes em `window.Pandora`. Por isso `lib/pandora/carregar.ts` define `window.React` e só depois faz `import()` do bundle. Um `import` estático seria içado e rodaria antes. Em qualquer componente cliente:

```tsx
const { Cartao, Botao } = usePandora();
```

Os tipos vêm de `components/index.d.ts`. Enquanto o bundle carrega, o app mostra "Carregando o PANDORA". Por isso o HTML do servidor ainda não traz o conteúdo das telas.

**Cores nunca são redefinidas.** A interface usa só as variáveis de `tokens.css`. O manifesto e o `theme-color`, que não leem CSS, usam `corDoToken()`, que lê `tokens.json`. Os ícones também saem do token `laranja-vaso` (`npm run icones -w @pandora/web`).

**Tema.** O padrão é seguir o aparelho (`prefers-color-scheme`). A escolha Claro ou Escuro fica no `localStorage`. Um script no `<head>` aplica `data-theme` antes da primeira pintura, para não piscar. O seletor fica em Minha conta.

**Casca e layout responsivo.** O app usa a moldura fluida do design system (`docs/atlas/design-responsivo/design-brief.md`): `CascaApp` monta `.pd-fluido > .pd-tela > .pd-tela-interior > (main, NavBase)`. A `.pd-tela` mede a própria largura (container `pd-tela`), e o `bundle.css` decide as faixas. O app não redefine nenhuma:

- **até 599px:** uma coluna, navegação presa embaixo, com a área segura do aparelho;
- **600 a 1023px:** conteúdo numa coluna de até 720px, navegação embaixo com os itens em até 640px;
- **a partir de 1024px:** a navegação vira trilho lateral, com meandro de pé na borda, e os cartões vão para duas colunas até 1200px. A conversa da Elpis fica numa coluna de até 760px;
- **celular deitado (altura até 520px):** trilho lateral, para devolver a altura ao conteúdo.

O conteúdo vem antes da navegação no DOM: o trilho só muda a posição visual. A navegação é retrátil, e a escolha fica no `localStorage` (`pandora-nav-recolhida`) para não reabrir a cada tela. No tema escuro o cabeçalho do mito fica preto (figura vermelha), e `aplicarTema` troca o `theme-color` para a mesma cor.

**Abertura (página de entrada).** Fica em `/`, fora do grupo `(app)`, então não tem navegação. O topo é a `.pd-abertura` do design system, do tamanho da janela: a cena nítida se dissolve num esfumado da própria cena, com lancetas, nome, "Ainda há esperança…" e "Começar". No celular a cena fica em cima; a partir de 800px, à esquerda. Abaixo vêm "O que tem dentro" (uma linha por aba, com textos da galeria) e "O combinado" (da tela 1d). O fluxo de crise também cobre a abertura. "Começar" leva às perguntas (`/comecar`, telas 1b a 1d), e "Abrir minha caixa" leva ao Início.

**A abertura aparece toda vez que o site é aberto.** `/` sempre mostra a abertura, mesmo para quem já começou. Quem abre uma tela do app direto numa sessão nova (aba nova, PWA iniciado, link colado) volta para `/` (`PortaoAbertura`, nos layouts `(app)` e `(fluxo)`). Ver a abertura libera as telas para aquela sessão (`sessionStorage`), então recarregar a página na mesma aba não volta para a abertura. Sem `sessionStorage` disponível, o portão deixa passar.

**Nada de dado de exemplo.** As telas seguem a galeria com os componentes do design system, não com as `Tela*` estáticas, e todo número vem da API. O que a galeria mostrava e a API não entrega ficou de fora: o sino de avisos, os cartões de "insight" e "próximo passo" do Início, o boleto de exemplo e o "Copiar dados do Pix" do Guardião, e o aviso a uma pessoa de confiança (RF16, não entregue).

**Aceite começa desmarcado.** A galeria mostra o `Consentimento` marcado, mas a LGPD exige que a pessoa marque por conta própria. "Abrir minha caixa" fica desativado até o aceite.

**Fluxo de crise (#81, RF05).** Fica num contexto acima de todas as rotas (`useCrise()`). Quando está ativo, a casca troca qualquer tela pela de apoio e tira a navegação. Nada de metas, avisos ou cobranças até a pessoa tocar em "Voltar quando eu quiser". O estado fica no `sessionStorage`, então recarregar a página não tira a pessoa da tela de apoio. O foco vai para o título ao abrir.

- A tela abre pelo Guardião ("Precisa de apoio agora?") e pela Elpis, quando a resposta da API vem com `crise`.
- Toda meta ou aviso que for criado (#87, notificações) precisa checar `useCrise().ativa` antes de aparecer, porque a tela promete "Pausei metas e avisos".
- Os contatos ficam em `lib/crise/contatos.ts`, cada um com a fonte oficial e a data em que foi conferido (5/11/2026). Os botões de contato são `<a>` com a aparência de `Botao`, porque o `Botao` do design system é sempre `<button>` e não aceita `href`.

**Guia de autoexclusão (#81, RF11).** Fica em `/guardiao/autoexclusao`. Com a MP nº 1.394/2026 as bets estão proibidas e a plataforma oficial de autoexclusão saiu do ar, mas sites ilegais continuam aparecendo. Por isso o guia mostra o que a pessoa ainda controla:

1. bloquear os sites no aparelho (BetBlocker, gratuito e sem fins lucrativos);
2. baixar o limite noturno do Pix (Resolução BCB nº 142/2021);
3. não pagar site de apostas, porque Pix, TED e boleto para apostas são proibidos (MP, art. 14, e Resoluções BCB nº 595, 596 e 597/2026);
4. denunciar o site no Fala.BR;
5. pedir apoio pelo fluxo de crise.

Toda afirmação sobre lei leva `CitacaoCartao`, e as fontes ficam em `lib/guardiao/fontes.ts`. Elas foram conferidas em 30/11/2026, com a MP em vigor e prazo no Congresso até 04/03/2027. Depois de `REVISAR_ATE` (04/01/2027), um teste falha de propósito, pedindo para conferir de novo as fontes e o texto. Ficaram de fora os controles do iPhone: a página da Apple é para pais e não confirma o uso no aparelho do próprio adulto.

## Pendências conhecidas

- **Contatos do fluxo de crise, para o grupo decidir:**
  - **Jogadores Anônimos** está fora da tela. Nenhuma fonte oficial confirmou o site: `jogadoresanonimos.com.br` responde, mas não deu para confirmar que é o JA Brasil. Quando alguém confirmar, basta preencher `href` e `fonte` em `contatos.ts`.
  - **"Encontrar um CAPS AD"** abre a página de CAPS do Ministério da Saúde, porque não há buscador nacional oficial confirmado. A página explica que o CAPS atende sem consulta marcada e como achar o mais próximo (UBS ou Secretaria de Saúde).
  - **SAMU 192** foi acrescentado para perigo imediato. Não está na galeria; o grupo deve validar.
- **Proibição das apostas (MP nº 1.394, de 25/9/2026):** proíbe as apostas de quota fixa no Brasil. Por causa dela, a Plataforma Centralizada de Autoexclusão está indisponível. O guia de autoexclusão foi adaptado (veja acima), e o texto da galeria ("Guia passo a passo para sites .bet.br") foi trocado. A aba Apostas mostra o que já saiu da conta (RF04) e as travas voluntárias (RF11). O grupo ainda precisa decidir o que fazer com a lista de operadoras da SPA/MF (#59), que deixou de existir.

- **Componentes que ainda não podem ser controlados:** `CampoPergunta`, `Consentimento`, `Alternador` e `EscalaSentimento` não têm `onChange` nem `value`, e o `Alternador` guarda o próprio estado. `Progresso` (voltar e pular), `CabecalhoMito` (voltar), `Insight` (ação), `TrilhaCaminho` (etapas) e `CitacaoCartao` também não recebem handlers. Por isso `components/Controlados.tsx` refaz as que o app precisa controlar, com as mesmas classes. Quando o design system aceitar esses props, troque pelas originais.
- **Ordem dos títulos:** o `Cartao` sempre usa `<h3>`, então a página vai de `<h1>` direto para `<h3>`. É o único item que o Lighthouse aponta (acessibilidade 98). Resolver no design system, com um nível de título configurável.
- **Aviso a uma pessoa de confiança (RF16):** não entregue; o botão saiu do Guardião.
- **Conversa sem memória:** cada pergunta à Elpis é independente, e nada da conversa é guardado.
- **Fontes vêm do Google Fonts** (`@import` no `bundle.css`), então não carregam sem internet. A demo sem internet (#94) vai precisar de fontes locais e de um service worker.
- **Bundle em ES module:** se o `src/build.js` gerar também uma versão ESM, o carregamento fica mais simples e o conteúdo pode vir já no HTML do servidor.
