# Changelog do RAG

Formato: versão, data, o que mudou. Versões do corpus, do golden e dos modelos ficam nos respectivos `*.lock` e `config.json` das execuções.

## Não lançado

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
