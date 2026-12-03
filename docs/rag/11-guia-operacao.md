# Guia de operação do corpus e do inventário

Procedimento operacional para subir o RAG do zero, ler o relatório `inventario` e agir diante dos alertas de frescor.

## 1. Como rodar do zero

Na pasta `services/rag`:

```bash
# 1. Subir o PostgreSQL + pgvector do RAG (porta 5433)
docker compose up -d

# 2. Instalar dependências
uv sync --frozen

# 3. Coletar as fontes do corpus, extrair texto e indexar os embeddings
uv run pandora-rag coletar
uv run pandora-rag extrair
uv run pandora-rag indexar

# 4. Coletar os 31 itens do catálogo completo (gera/atualiza catalogo.lock.json)
uv run pandora-rag coletar-catalogo
```

Para manter o corpus atualizado no dia a dia:

```bash
# Rotina periódica: recoleta, busca novos normativos no BCB e reindexa com trava se algo mudou
uv run pandora-rag monitorar
```

## 2. Como ler o relatório `inventario`

```bash
uv run pandora-rag inventario
# Para atualizar a tabela em Markdown:
uv run pandora-rag inventario --md ../../docs/rag/10-inventario-fontes.md
```

Cada linha traz:

- **Situação**:
  - `coletada`: todos os alvos automáticos foram baixados sem erro.
  - `mista`: parte automática coletada e parte marcada como manual.
  - `manual`: todos os alvos exigem tratamento manual (sem URL estável ou fora de coleta automática).
  - `falha`: ao menos um alvo falhou ou foi bloqueado por `robots.txt` na última execução.
  - `pendente`: alvo ainda não registrado em `catalogo.lock.json`.
- **Coletado em**: data (`AAAA-MM-DD`) da coleta bem-sucedida mais recente entre os alvos do item, ou `—` quando ainda não houve coleta automática. Em caso de falha posterior, o lock preserva a data e o arquivo bruto da última coleta válida.
- **Frequência** e **Formato**: periodicidade esperada (`diaria`, `mensal`, `trimestral`, `semestral`, `anual`, `eventual`, `estatica`) e tipos de alvo (`html`, `pdf`, `api`, `manual`).

No fim da saída (e nas seções finais do Markdown), o comando lista **Alvos com falha na última execução** e **Alertas** ativos.

## 3. O que fazer diante de cada alerta

### `[falha_repetida]` — mesma fonte falhou em 2 ou mais execuções seguidas

O contador `falhas_consecutivas` sobe a cada falha em `catalogo.lock.json` (ou `corpus.lock`) e zera automaticamente quando uma coleta volta a funcionar.

1. Leia o campo `erro` no relatório do `inventario` ou no lock correspondente.
2. **HTTP 404 / 410 ou URL movida**: localize a nova URL oficial do órgão, atualize `services/rag/fontes.yaml` e reexecute só o alvo (`uv run pandora-rag coletar-catalogo --alvo <id>` ou `uv run pandora-rag coletar --fonte <id>`).
3. **`bloqueada_robots` ou `AntiRobo`**: não contorne verificações anti-robô nem ignore o `robots.txt`. Se a fonte passou a exigir interação humana, converta o alvo para `manual` em `fontes.yaml` com o motivo.
4. **HTTP 429 / 5xx ou timeout**: aguarde alguns minutos e reexecute apenas o alvo afetado. Enquanto a coleta falha, o último arquivo bruto válido continua preservado no disco e no índice.

### `[layout_ou_tamanho]` — tamanho variou mais de 50% em relação à última coleta

Disparado quando o arquivo baixado cresce ou encolhe além de 50% em bytes em comparação ao último `bytes` salvo (com ou sem mudança no texto extraído).

1. Confira o arquivo bruto em `services/rag/data/raw/` e, para fontes do corpus, o texto extraído em `services/rag/data/text/<id>.jsonl`.
2. **HTML mudou só de layout (`sem mudança` / `só layout`)**: verifique se `recorte_inicio` e `recorte_fim` em `fontes.yaml` continuam delimitando o conteúdo útil sem cortar artigos nem incluir menus.
3. **Arquivo truncado, vazio ou página de aviso com HTTP 200**: não promova nem reindexe. Corrija a URL ou a validação do coletor antes de rodar `uv run pandora-rag reindexar`.
4. **Atualização legítima (ex.: norma ampliada ou nova edição de cartilha)**: rode `uv run pandora-rag extrair` e `uv run pandora-rag reindexar` para validar o impacto no golden set com a trava antes de trocar o índice em produção.
