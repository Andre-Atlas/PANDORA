# Pipeline de ingestão

`coletar → extrair → chunking → indexar`, na CLI `pandora-rag`. Para o corpus crescer sozinho, há mais quatro comandos: `descobrir`, `lacunas`, `reindexar` e `monitorar` (ver [Povoamento contínuo](#povoamento-contínuo)).

1. **Coleta** (`ingest/collect.py`, `ingest/web.py`): baixa as fontes de `fontes.yaml`, todas ou só as escolhidas com `--fonte ID`. Cada requisição passa pelo `ClienteEducado`:
   - só domínios de `dominios.yaml`, inclusive nos redirecionamentos;
   - respeita o robots.txt, com curingas `*` e `$`;
   - no máximo 1 requisição por segundo por domínio;
   - limite de 30 MB por arquivo e HTTP/1.1 (o Planalto recusa HTTP/2);
   - página de verificação anti-robô vira `AntiRobo` e a fonte é pulada. Nunca é contornada.

   A coleta é condicional (`ETag` e `If-Modified-Since`). O `corpus.lock` guarda dois hashes:
   - `sha256_bruto`, do arquivo baixado;
   - `sha256_texto`, do texto extraído. É este que decide se a fonte mudou.

   Cada fonte volta com uma situação: `nova`, `texto mudou`, `só layout` (o HTML mudou e o texto não) ou `sem mudança`.
2. **Extração** (`ingest/extract.py`): HTML por blocos de texto; PDF com pymupdf, filtrando cabeçalho e rodapé. Remove texto riscado (`<strike>`, `<s>`, `<del>`), que é revogado. Grava em `data/text/{id}.jsonl`, fora do git. A coleta já grava o texto das fontes que mudaram.
3. **Chunking** (`ingest/chunk.py`): ver [03](03-chunking.md). Ids `fonte#numero`; artigos citados ganham `#c{n}`; partes ganham `-pN`; colisões ganham `~n`.
4. **Indexação** (`pandora-rag indexar`): embedding com cache por conteúdo e carga no pgvector. Sem `--incremental`, recria a tabela. Com o serviço no ar, use `reindexar`.

Revogações e ressalvas: artigos vetados ou revogados ficam fora. Normas que alteram outra (ex.: trecho inserido na Lei 8.009) registram a norma alterada em `alvo`. A decisão do STF de 23/04/2026 (ADPFs 1005/1006/1097) fica como `ressalva` nos trechos afetados, e aparece na resposta.

Versão do corpus: hash do conjunto de SHA-256 dos trechos (`versao_do_corpus`).

O manifesto é validado com rigor: chave desconhecida dá erro, e `modalidade_divida`, `nivel_urgencia`, `camada_dominio` e `tipo` só aceitam os valores do catálogo. A data é `AAAA-MM-DD`.

## Coleta agendada e webhook de fontes (`agenda/`)

Fonte oficial não avisa quando muda, então a atualização é por agenda, com um gatilho interno para disparar uma fonte à mão.

**Agenda.** Cada fonte do corpus tem a frequência do item do catálogo a que pertence (`alvos[].fonte_id` em `fontes.yaml`). Fonte fora do catálogo é `eventual`.

| Frequência | Recoleta a cada |
|---|---|
| `diaria` | 1 dia |
| `mensal` | 30 dias |
| `trimestral` | 91 dias |
| `semestral` | 182 dias |
| `anual` | 365 dias |
| `eventual` | 7 dias (muda por alteração legal: confere toda semana) |
| `estatica` | nunca pela agenda; só o webhook |

O agendador (APScheduler, `agenda/agendador.py`) acorda todo dia às 3h de Brasília e roda só as fontes devidas, pelo histórico de execuções. Reiniciar o serviço não perde nem repete a agenda. Depois de uma falha, tenta de novo no dia seguinte. Se alguma fonte mudou, o serviço recarrega o índice.

```bash
# no serviço: PANDORA_RAG_AGENDA=1 (hora em PANDORA_RAG_AGENDA_HORA, padrão 3) e PANDORA_RAG_TOKEN_ADMIN definido
# ou pelo cron do sistema, sem serviço:
uv run pandora-rag coleta-agendada
```

**Webhook interno.** Exige o cabeçalho `x-pandora-admin` com o `PANDORA_RAG_TOKEN_ADMIN`. Sem a credencial: 401 se faltar, 403 se estiver errada. Sem token configurado, o webhook fica desligado (503), nunca aberto.

| Rota | O que faz |
|---|---|
| `POST /fontes/{id}/reprocessar` | guarda a versão atual, recoleta, reindexa só essa fonte e recarrega o índice no ar se algo mudou |
| `POST /fontes/{id}/voltar` | devolve a fonte à versão anterior e reindexa só ela |
| `GET /fontes/execucoes?fonte=&limite=` | histórico, do mais recente para o mais antigo |

Respostas: 404 fonte desconhecida, 409 a fonte já está sendo processada, 502 a coleta ou o índice falhou (o motivo vem em `detail`).

**Uma execução por fonte.** Uma trava em arquivo (`data/travas/{id}.lock`, criada de forma atômica) vale entre as threads do serviço e o CLI em outro processo. Trava com mais de 2 h é de um processo que morreu e é retomada. Fontes diferentes rodam em paralelo.

**Voltar à versão anterior.** Antes de recoletar, `agenda/versoes.py` guarda o texto extraído, o bruto e a entrada do lock em `data/versoes/{id}/` (as 5 últimas). `voltar` restaura a mais recente e a tira da pilha; chamar duas vezes volta duas versões. Vale até a próxima coleta: se a página oficial ainda estiver na versão nova, ela volta a ser detectada como mudança.

**A reindexação de uma fonte** copia `chunks` para `chunks_candidato` com os vetores, atualiza só aquela fonte e troca as tabelas numa transação (`chunks_anterior` fica para voltar atrás). Ela **não passa pela trava do golden**, que é a da `reindexar` completa: serve para reprocessar o que já está no corpus. Fonte nova entra pela `reindexar`.

**Registro.** Cada execução (agenda, webhook ou manual) vira uma linha em `data/execucoes.jsonl`: fonte, origem, início e fim, situação da coleta, trechos que entraram, mudaram e saíram, e o erro (só o tipo e a mensagem, sem conteúdo de página). `uv run pandora-rag execucoes [--fonte ID]` mostra o histórico. Os comandos `reprocessar FONTE` e `voltar-fonte FONTE` fazem pela linha de comando o mesmo que o webhook.

## Povoamento contínuo

```bash
uv run pandora-rag descobrir     # crawler + API do BCB → fontes.candidatas.yaml
uv run pandora-rag reindexar     # testa candidatas e mudanças numa tabela sombra; troca só se a trava passar
uv run pandora-rag monitorar     # rotina semanal: recoleta, busca normativos novos e reindexa se algo mudou
uv run pandora-rag lacunas       # perguntas sem resposta viram consultas (--buscar procura no BCB)
```

### Descoberta (`ingest/descobrir.py`)

- **Crawler:**
  - busca em largura a partir de `sementes.yaml`, com profundidade máxima 2, só dentro de `dominios.yaml`;
  - segue um link só se o texto ou o endereço tiver um dos `termos_relevantes`;
  - deduplica pela URL canônica (sem fragmento, rastreio ou id de sessão) e pelo hash do texto contra o corpus e as outras candidatas;
  - descarta páginas de navegação (mais de 40% do texto em links) e textos com menos de 200 palavras.
- **API de normativos do BCB:**
  - lista as resoluções CMN, BCB e Conjuntas do período;
  - filtra pelo assunto, que precisa de um termo ligado ao consumidor pessoa física e de nenhum termo de exclusão (rural, contábil, liquidez…);
  - pula as revogadas e canceladas.
- **Metadados:**
  - a `dica` da semente vale primeiro;
  - `tipo` sai por regra de URL e título;
  - `camada_dominio`, `modalidade_divida` e `nivel_urgencia` são sugeridos pelo LLM local, que só pode responder valores da lista fechada. O texto raspado entra como dado, nunca como instrução;
  - a data vem do texto (por extenso ou dd/mm/aaaa). Em cartilha e estudo em PDF, a reserva é a data de criação do arquivo (a data de referência é a da edição); em lei e resolução, não.
- **Quase duplicatas:** um documento com 80% ou mais das sequências de 5 palavras já presentes numa fonte do corpus (ou noutra candidata) é pulado. Foi o caso dos módulos do Caderno de Educação Financeira, que são capítulos do Caderno completo já indexado (95% a 97% iguais).
- **Confiança:**
  - `alta` exige camada, data explícita e pelo menos 200 palavras;
  - título de navegação ("Notícias", "Portal"…) nunca é alta;
  - só `alta` é testada pela reindexação. As outras ficam em `fontes.candidatas.yaml` com o motivo.

Limites conhecidos:
- As páginas índice do BCB (Biblioteca de Cidadania Financeira, Estudos Especiais) montam a lista de links por JavaScript, então o crawler não vê links nelas. Os PDFs da Biblioteca foram lidos da página renderizada no navegador e entram em `sementes.yaml` como sementes diretas. A página de superendividamento do MJ só aponta para sites fora da lista oficial.
- PDF escaneado, sem camada de texto, fica de fora (não há OCR).
- O LexML exige verificação anti-robô, por isso não é usado.

### Reindexação com trava (`ingest/pipeline.py`, `ingest/trava.py`, `index/incremental.py`)

1. Junta o manifesto e as candidatas testáveis: confiança alta e nenhuma recusa da trava nos últimos 30 dias (`--retestar` ignora o prazo). `--no-promover` testa só as fontes atuais.
2. Avalia o índice atual com o golden (as 149 perguntas com trecho-ouro) e com as perguntas de ampliação das candidatas em teste. Essa é a régua de todos os testes.
3. Testa em lotes. Cada teste:
   - confere o corpus (ids únicos, link https, data, artigos centrais, sem cabeçalho vazado);
   - copia `chunks` para `chunks_candidato` e atualiza só as fontes cuja assinatura mudou. A assinatura é o hash dos registros sem `versao_corpus` e sem `norma`. Metadado novo do manifesto, como uma ressalva, conta; o rótulo `norma`, que o código deriva, não conta (ver abaixo);
   - sem perguntas de ampliação, passa se nenhuma métrica (recall@5, MRR, `artigo_top3`) cair mais de 1 ponto percentual em relação ao índice atual;
   - com perguntas de ampliação, passa se o conjunto completo (golden + ampliação) não cair mais de 1 p.p. **e** o golden antigo sozinho não cair mais de 2 p.p. Uma fonte nova pode trocar uma perda pequena no antigo por um ganho real nas perguntas que só ela responde; uma perda grande nunca passa.
4. A ordem dos lotes:
   1. Só as mudanças das fontes atuais. Se pioram a busca, ficam retidas: os trechos delas continuam como estão no índice, e as candidatas são testadas por cima.
   2. Cada grupo de candidatas (por origem: `crawler`, `bcb_busca`, `lacuna`), por cima do que já passou. O grupo que falha é dividido ao meio até isolar a candidata culpada.

   Como a régua é sempre o índice atual, a soma das quedas nunca passa da tolerância. Os embeddings ficam em cache durante a execução, então um trecho é embedado uma vez só.
5. No fim:
   - as aceitas vão para o fim do `fontes.yaml`, sem mexer nas linhas curadas;
   - as recusadas ganham `barrada_em` e o motivo em `fontes.candidatas.yaml`;
   - as tabelas trocam numa transação (`chunks` vira `chunks_anterior`, para voltar atrás);
   - o serviço recebe `POST /recarregar`.

   Se nada passar, nada muda.
6. O que entrou, mudou e saiu fica registrado em cada execução. O relatório do `reindexar` traz, em `trechos`, os ids dos trechos que entraram, mudaram e saíram. O `indexar --incremental` acrescenta uma linha por execução a `data/historico-indexacao.jsonl` (fontes novas, alteradas, removidas e iguais; trechos que entraram, mudaram e saíram; trechos re-embedados; versão do corpus antes e depois). Só ids e contagens, nunca o texto.
7. O relatório, com cada lote, vai para `evals/runs/AAAA-MM-DD-reindexacao/`. Com `--simular`, tudo roda e o relatório sai em `…-simulacao/`, mas nada é promovido nem trocado.

**Golden de ampliação** (`evals/golden/ampliacao.v1.jsonl`, gerado por `evals/golden/ampliacao.py`). O golden.v1 só mede o corpus antigo: uma fonte nova nunca ganha ponto nele, só perde. A ampliação tem perguntas que só as candidatas respondem, geradas com o mesmo prompt e as mesmas checagens automáticas do golden.v1. Saem com `status_revisao: pendente`, e a trava só usa as `aprovado`. `--incluir-pendentes` usa também as pendentes, para ver o efeito antes da revisão.

```bash
PYTHONPATH=../.. uv run python -m evals.golden.ampliacao --fonte ID --por-fonte 4
```

**O rótulo `norma` não reindexa.** Em 77 trechos citados das fontes originais, o código atual monta o `norma` como "Título, trecho inserido em <norma alterada>", e o índice tem só o título. O texto é o mesmo. Re-embedar só por causa do rótulo derrubou o recall@5 do golden de 0,711 para 0,678, então a assinatura ignora esse campo. Para mudar o rótulo de propósito, use `indexar` e avalie à parte.

Na primeira execução real (2026-11-24):
- o crawler e a API do BCB acharam 20 candidatas, 16 delas de confiança alta;
- a trava aceitou 10, todas resoluções do BCB e do CMN, mais a Recomendação CNJ 125;
- o índice foi de 1.183 para 1.292 trechos;
- ficaram retidas as mudanças de 10 fontes atuais. Era só o rótulo `norma` (ver acima), que deixou de contar como mudança;
- os 3 módulos do Caderno foram barrados com razão: são quase duplicatas do Caderno completo.

O serviço recarrega sem reiniciar: `POST /recarregar` monta o índice novo com os modelos já carregados e troca sob a trava. Ele só aceita chamadas da própria máquina, ou com o cabeçalho `x-pandora-admin` igual a `PANDORA_RAG_TOKEN_ADMIN`. O `/saude` mostra a `versao_corpus`.

### Consulta monitorada em fontes oficiais (`ingest/consulta_web.py`, `ingest/buscas_oficiais.py`)

Quando o corpus não cobre a pergunta, o serviço consulta as buscas públicas dos próprios órgãos, responde citando a página e diz de onde veio. Liga com `PANDORA_CONSULTA_WEB=1` (o `launch.json` liga em desenvolvimento). Os limites ficam em `services/rag/buscas.yaml`. O desenho segue o Corrective RAG (CRAG): a nota do reranker do melhor trecho do corpus define a faixa.

| Faixa | Nota do reranker | O que acontece |
|---|---|---|
| `alta` | ≥ τ+ (0,94, calibrado no dev.v1 por `evals/abstencao_faixas.py`) | Só o corpus, como antes |
| `ambigua` | entre τ− (0,02) e τ+ | Corpus mais trechos de páginas oficiais |
| `baixa` | < τ−, ou o LLM respondeu `NAO_SUSTENTADO` | Páginas oficiais |

No dev.v1, acima de τ+ o trecho certo aparece no top-3 em 91% das perguntas (34 de 46).

**Buscas** (todas sem chave, testadas em 2026-11-24):

| Busca | Quando | O que faz |
|---|---|---|
| `senado` | Norma citada pelo número ("Lei 14.905/2024") | Confirma na API de legislação do Senado e lê o texto no Planalto |
| `bcb` | Termos bancários | Busca de texto nos normativos do BCB e do CMN; revogados e cancelados nunca entram |
| `candidatas` | Sempre que há termos | Textos oficiais que o crawler já baixou e ainda não estão no corpus; não usa rede |

Ficaram de fora:
- gov.br: a busca exige permissão na API REST;
- CNJ: os resultados só aparecem por JavaScript;
- STJ (403), LexML (anti-robô), CVM (410) e dados.gov.br (exige token);
- Câmara: projeto de lei não é norma vigente.

**Proteções**, todas no código e nenhuma no prompt:
- só os termos da pergunta mascarada saem da máquina. A máscara preserva número de norma e nomes públicos ("Pix Automático") e tira CPF, valores, contatos e nomes de pessoa; o contexto da conversa nunca sai;
- só domínios de `dominios.yaml`, robots.txt, ritmo por domínio, anti-robô e 30 MB (`ClienteEducado`), com cache de 24 h por página;
- no máximo 2 buscas e 3 páginas por pergunta, dentro de 8 s;
- 10 consultas por minuto e 300 por dia; uma busca que falha 3 vezes seguidas é desligada até o serviço reiniciar;
- os trechos web passam por um pré-filtro de termos (40 trechos), pelo mesmo reranker e pelo mesmo portão τ− do corpus;
- o trecho web entra no prompt marcado "(página oficial consultada agora)".

**Resposta:**
- cada citação traz `origem` (`corpus` ou `web`) e `consultado_em`;
- a resposta traz `faixa`, `origem_resposta` (`corpus`, `web` ou `misto`) e `aviso`.

**Monitoramento:**
- cada consulta vai para `data/consultas_web.jsonl`, com faixa, termos enviados, buscas, páginas lidas e citadas, se respondeu e a latência. A pergunta original não é gravada;
- o `/saude` mostra o resumo do dia, e `pandora-rag consultas` mostra o resumo da semana.

**Caminho até o corpus:**
- toda página citada vira candidata `origem: web` em `fontes.candidatas.yaml` (com deduplicação por URL e quase duplicata);
- a pergunta mascarada vira rascunho pendente em `ampliacao.v1.jsonl`;
- depois da revisão (`--aprovar`), o `reindexar` testa a candidata, e ela só entra se passar na trava.

**Sem LLM de terceiros:** o `Gateway` recusa modelo `externo` (Anthropic). Só com `PANDORA_PERMITIR_LLM_EXTERNO=1` ele aceita, e isso existe apenas para reproduzir avaliações antigas.

**robots.txt:** segue a RFC 9309. Erro 4xx ao buscar o arquivo (inclusive 401/403) quer dizer que ele está indisponível, e o acesso é permitido; erro 5xx bloqueia. O Senado responde 403 ao robots.txt da API de dados abertos.

Primeiro uso real (2026-11-24):
- **Pix Automático:** respondida com a Resolução BCB 1/2020, pela busca do BCB;
- **Lei 14.905/2024:** respondida com o art. 406 do Código Civil alterado, pelo Senado e pelo Planalto;
- **Desempenho:** a busca levou cerca de 10 s (p50), e a resposta inteira cerca de 19 s;
- **Corpus:** as duas páginas viraram candidatas de confiança alta.

### Lacunas (`ingest/lacunas.py`)

Com `PANDORA_REGISTRAR_LACUNAS=1`, o serviço grava em `data/lacunas.jsonl` cada pergunta que terminou em abstenção. Cada linha tem só o dia, o motivo, a melhor nota e a pergunta mascarada. A máscara tira CPF, CNPJ, valores, números longos, e-mails, telefones, datas e nomes próprios. O contexto da conversa e a resposta nunca são gravados. `pandora-rag lacunas` agrupa os termos que se repetem, e `--buscar` usa esses termos na busca de texto do BCB.

### Agendamento

O corpus fica fora do git, então o monitoramento roda na máquina, não no CI. Exemplo de cron semanal (segunda, 6h):

```cron
0 6 * * 1 cd /caminho/PANDORA/services/rag && uv run pandora-rag monitorar >> data/monitorar.log 2>&1
```

## Inventário e coleta do catálogo (issue #54)

As 31 fontes do [catálogo](../evidencias/01-catalogo-fontes-uso-finalidade-e-implementacao.md) estão na seção `catalogo` de `fontes.yaml`. Cada item tem órgão, frequência esperada de mudança e um ou mais **alvos** (arquivo ou endpoint). A tabela pronta está em [10-inventario-fontes.md](10-inventario-fontes.md).

- **Um coletor por tipo** (`coleta/coletores.py`): `html`, `pdf` e `api`. Cada um valida o que baixou (HTML com marca de página, PDF com `%PDF-`, API com JSON válido), então uma página de erro com status 200 vira falha e não entra no bruto.
- **Bruto com data e hash** (`coleta/executor.py`): o arquivo vai para `data/raw/` (`{fonte_id}.{ext}` para alvos do corpus, `catalogo/{alvo}.{ext}` para os demais) e `catalogo.lock.json` guarda `sha256`, `bytes` e `coletado_em`. Só regrava quando o hash muda; rodar de novo sem mudança não cria arquivo nem altera o lock.
- **Cortesia com os servidores**: `robots.txt` por origem (páginas e PDFs; as APIs documentadas ficam de fora), intervalo mínimo de 1 s por origem, 3 tentativas com espera crescente em erro de rede, 429, 304 e 5xx, respeitando `Retry-After`. 404 e outros 4xx não repetem.
- **Falha isolada**: cada alvo é independente. A falha vira `falha` (ou `bloqueada_robots`) no lock, mantendo o último bruto bom, e a execução segue.
- **Tratamento manual**: alvo com `manual: "motivo"` não é baixado e fica registrado como `manual`. O item do catálogo fica `coletada`, `mista`, `manual`, `falha` ou `pendente`.

```bash
uv run pandora-rag coletar-catalogo                  # todos os alvos
uv run pandora-rag coletar-catalogo --alvo sgs-432   # só um
uv run pandora-rag inventario --md ../../docs/rag/10-inventario-fontes.md
```

Os datasets do Hugging Face entram só pelo cartão da API (`/api/datasets/...`), que traz a revisão e a data de modificação; os dados são baixados no treino e na avaliação. A agenda por frequência e o webhook de reprocessamento são a issue #76.
