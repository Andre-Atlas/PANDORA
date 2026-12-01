# Changelog do RAG

Formato: versão, data, o que mudou. Versões do corpus, do golden e dos modelos ficam nos respectivos `*.lock` e `config.json` das execuções.

## Não lançado

- **Coleta agendada e webhook de fontes** (#76, RF08): agenda diária às 3h que recoleta cada fonte pela frequência do catálogo (APScheduler), `POST /fontes/{id}/reprocessar` e `/voltar` com credencial, uma execução por fonte (trava em arquivo), versão anterior guardada por fonte e `data/execucoes.jsonl` com cada execução e falha. Comandos novos: `coleta-agendada`, `reprocessar`, `voltar-fonte`, `execucoes`. Dependência nova: `apscheduler`. Ver [02](02-pipeline-ingestao.md#coleta-agendada-e-webhook-de-fontes-agenda).
- **Histórico da reindexação incremental** (#67): cada execução de `indexar --incremental` acrescenta uma linha a `data/historico-indexacao.jsonl` com as fontes e os trechos que entraram, mudaram e saíram (só ids e contagens, sem texto). O relatório do `reindexar` traz os mesmos ids em `trechos`. Cinco testes novos em `tests/test_povoamento.py` cobrem os critérios: sem mudança não gera embedding, a mudança numa fonte só mexe nos trechos dela, e nenhum texto de versão antiga sobra.
- **Resposta mais curta:** o modelo começa pela resposta e usa no máximo 4 frases, em até 90 palavras (antes, até 180). No conjunto de desenvolvimento a citação continuou em 46 de 46.
- **Premissa falsa:** a instrução manda recusar a pergunta que toma como certo algo que as fontes não confirmam. A resposta curta sozinha fazia a recusa fora do acervo cair de 18 para 15 em 20; com a instrução, 19 em 20, sem recusa indevida nas 46 perguntas respondíveis (medido direto no serviço de geração, em desenvolvimento).
- **Busca em meia precisão** (`montagem.reduzir_precisao`, só com GPU): os modelos de busca passaram de 1,55 s para 0,43 s, com os mesmos três primeiros trechos nas 46 perguntas de desenvolvimento.
- **Modelo carregado:** contexto fixo de 8.192 tokens e permanência de 30 minutos no Ollama, para não recarregar entre perguntas.
- **Preparo durante a digitação** (`POST /preparar`): busca os trechos e deixa o começo do prompt processado no modelo. Não responde, não guarda o texto, desiste se o serviço estiver ocupado e nunca carrega o modelo: carregá-lo expulsava da memória o modelo de imagem.
- **Cache das perguntas repetidas** (`generate/cache.py`, RNF08): em memória, por palavras iguais (sem comparar vetores), invalidado pela versão do acervo, pelo modelo e pelas instruções. Não guarda recusa, consulta à web, pergunta com dado pessoal nem pergunta feita com os números de alguém.
- **Classificadores por exemplos** (`agents/classificadores.py`): somam às regras em crise, pedido de recomendação e roteamento. Dependência nova: `scikit-learn`.
- **Recusa de promessa de resultado:** "vocês garantem que meu nome sai?" recebe um texto fixo, sem chamar o modelo.
- **Norma que as fontes não trazem** (`generate/normas.py`): pergunta que cita lei, resolução, súmula ou tema pelo número, ausente do acervo e das fontes consultadas, recebe a recusa padrão antes do modelo.
- **Acervo para as fichas 6 a 10:** Lei da usura (1.521/1951, art. 4º), aviso prévio (12.506/2011), FGTS (8.036/1990), seguro-desemprego (7.998/1990), plano de saúde após demissão (9.656/1998), Estatuto da Pessoa Idosa, LGPD, Código Civil (prescrição, juros do mútuo e tomada de decisão apoiada), cheque especial (Resolução CMN 4.765/2019) e páginas oficiais do INSS e do Ministério da Saúde. Entram com `origem: ampliacao`; só os artigos usados nos casos.
- **Proibição das apostas no acervo:** MP 1.394/2026, Resoluções BCB 595, 596 e 597/2026 e o limite noturno do Pix (Resolução BCB 142/2021). A Lei 14.790/2023 passa a trazer a ressalva de que a maior parte foi revogada. O Coach deixou de buscar e sugerir as regras de operadoras autorizadas.
- **Duas respostas revisadas** (`generate/revisadas.py`): se apostar é permitido (MP 1.394/2026, arts. 1º e 14) e o que o saque-aniversário libera na demissão sem justa causa (Lei 8.036/1990). O modelo respondia que as apostas são permitidas e que o saldo podia ser sacado. Os textos estão em [revisão](../entregas/07-escopo-completo/textos-legais-para-revisao.md).
- **Perguntas frequentes do gov.br:** a extração guarda a pergunta que abre cada resposta (antes ela se perdia).
- **Decisão numerada:** pergunta sobre penhora que cita súmula, tema ou enunciado que o acervo não tem recebe a recusa padrão, e não o texto revisado.
- **Resposta revisada também para a casa própria** (Lei 8.009/1990, arts. 1º e 3º). A exclusão do consignado passa a valer só na frase em que ele aparece.
- **Renovação de empréstimo:** a resposta aponta o simulador da tela Dívidas.
- **Guardrails ampliados** depois da medição de homologação: mais formulações de crise (inclusive a transcrição "não o consigo parar") e de pedido de escolha de investimento, sem recusar perguntas de estudo.
- **Roteamento por regras:** reconhece cheque especial, parcelas, financiamento, "apostando", golpista, cartão clonado e pedido de senha ou código.
- **Relato de golpe:** quem conta que pagou um golpista recebe o roteiro do MED (80 dias e boletim de ocorrência), mesmo sem documento.
- **Voz:** o Whisper recebe o vocabulário do domínio como contexto ("Pix" saía como "Pips").
- **Conta da própria pessoa sem trecho do acervo:** perguntas como "quanto sobra no meu mês?" respondem só com os números calculados pela API. Antes, vinham precedidas de estatísticas de uma pesquisa.
- **Resposta revisada sobre penhora de salário** (`generate/revisadas.py`): texto fixo com o art. 833 do CPC, as exceções do § 2º e uma decisão do acervo, no lugar da resposta do modelo, que concluía errado sobre o tema.
- **Consulta monitorada em fontes oficiais.** Ver [02](02-pipeline-ingestao.md#consulta-monitorada-em-fontes-oficiais-ingestconsulta_webpy-ingestbuscas_oficiaispy).
  - Faixas de adequação no estilo CRAG (τ− 0,02, τ+ 0,94).
  - Buscas do Senado/Planalto, do BCB e das candidatas locais, sem chave.
  - Resposta com `origem`, `aviso` e `faixa`; registro sem a pergunta original.
  - Páginas citadas viram candidatas e rascunhos de ampliação.
- O `Gateway` recusa LLM externo (Anthropic) sem `PANDORA_PERMITIR_LLM_EXTERNO=1`.
- `robots.txt` segue a RFC 9309 (4xx permite, 5xx bloqueia).

- **Povoamento contínuo do corpus.** Ver [02](02-pipeline-ingestao.md#povoamento-contínuo).
  - Coleta educada: `dominios.yaml`, robots.txt, 1 req/s por domínio, coleta condicional e `sha256_texto` no lock.
  - `descobrir`: crawler a partir de `sementes.yaml` e busca de normativos na API do BCB.
  - `reindexar`: incremental numa tabela sombra, trava do golden e troca sem queda com `POST /recarregar`.
  - `monitorar` (rotina semanal) e `lacunas` (abstenções mascaradas, desligado por padrão).
- `fontes.yaml` validado com rigor: chave desconhecida é erro, e os metadados só aceitam os valores do catálogo.
- Inventário das 31 fontes do catálogo (`catalogo` em `fontes.yaml`) e `pandora-rag coletar-catalogo`: coletores de HTML, PDF e API, bruto com data e SHA-256 em `catalogo.lock.json`, `robots.txt`, limite por origem, repetição e falha isolada por fonte. `pandora-rag inventario` mostra a situação de cada item (#54).
- Serviço HTTP (`pandora-rag servir`, porta 8010): `GET /saude` e `POST /responder`, com `contexto` opcional que orienta o LLM e nunca vira fonte.
- Variável do banco do RAG passa a ser `PANDORA_RAG_DB_URL`; `PANDORA_DB_URL` ainda vale, com aviso.
- `pandora-rag gerar-trilha`: gera as 6 lições com explicação citada e perguntas de múltipla escolha. Valida citações, números (no enunciado, na opção certa e no retorno) e fontes com aviso de vigência. A triagem manual (`scripts/triagem_trilha.py`) removeu 4 perguntas e editou 1, cada uma com motivo; conteúdo atual: validação `automatica+triagem`, 7 perguntas.
- API: `/chat` e `/trilha*` públicas, com detector de crise por expressões (paliativo até a #64).

## rag-v0.1.0 (2026-11-09)

- Corpus: 33 fontes oficiais, 1.183 chunks, versão `515669eb8f54`.
- Chunking estrutural com cabeçalho, bge-m3, pgvector HNSW, BM25 próprio, RRF e reranker bge-reranker-v2-m3.
- Portão de abstenção com limiar 0,02 (nota do reranker).
- LLM provisório: qwen2.5:14b, top-3.
- Golden set 169 + dev 51 gerados e validados automaticamente; revisão humana pendente.
- Ajuste fino do bge-m3 testado e não adotado.
- Qwen3-Embedding-4B e Qwen3-Reranker-4B testados e não adotados.
- Métricas de teste: citação 96%, abstenção 70%, p95 14,4 s (todas abaixo da meta). Ver [07](07-metricas-e-resultados.md).
