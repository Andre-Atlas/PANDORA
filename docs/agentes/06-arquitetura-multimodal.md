# 06 · Arquitetura Multimodal dos Agentes PANDORA

> **ADR de Referência:** [ADR-0004: Arquitetura Multimodal em Quarentena (*Perceiver–Executor*)](../adr/0004-agentes-multimodais-perceiver-quarentena.md)
> **Requisitos Cobertos:** `RF01`, `RF07`, `RF09`, `RNF01–RNF07`, Issues `#73` e `#74`

---

## 1. Visão Geral e Stack Local Otimizada

A extensão multimodal do `GrafoPandora` segue o padrão **Perceiver–Executor** em quarentena, calibrado para co-residência em 24 GB de Memória Unificada (sem *cold-swap*):

1. **VLM de Percepção Visual (`qwen2.5vl:7b`):** especializado em OCR documental, tabelas financeiras, boletos e prints (`modelos.yaml` chave `qwen25-vl-7b`; `gemma3:12b` mantido como alternativa opcional).
2. **LLM de Tool Calling (`qwen2.5:7b`):** mantém os 7 agentes com `bind_tools` nativo (~10,7 GB totais co-residentes com `qwen2.5vl:7b`).
3. **Pass-by-Reference (`ArtifactStore`):** binários ficam em store efêmero (`0o700`, sem EXIF, TTL 15 min) e `EstadoMultiagente` trafega apenas `ReferenciaMidia`.
4. **Decodificação Determinística Antes da Probabilística:** `zxing-cpp` + `ITF-25` (44↔47 dígitos, Módulo 10/11) + `EMV BRCode` (`CRC-16/CCITT-FALSE`) e reconciliação de extratos em centavos rodam em Python puro (`RNF03`).
5. **Voz em Cascata Auditável (`RF09`):** `PyAV` + `faster-whisper (small, int8, PT-BR)` → `GrafoPandora` → `ComplianceAgent` (audita texto e `resumo_falado_tts`) → `Luciana (say)` / WAV PCM.

---

## 2. Reuso, Correção e Descarte sobre `workers/ingestion` (`PR #116`)

| Componente (`workers/ingestion`) | Decisão | Justificativa Técnica |
|---|---|---|
| `esquema.py`, `normalizar.py`, `deduplicar.py`, `ofx.py`, `csv_.py` | **Reaproveitar 100%** | Centavos inteiros, fuso `America/Sao_Paulo`, `Decimal` e deduplicação SHA-256 compatíveis com a API hexagonal. |
| `mascara.py` | **Corrigir *over-masking*** | Expandir `_EMPRESA` para preservar substantivos de despesas vitais e apostas (`ALUGUEL`, `LUZ`, `AGUA`, `BET`, `TIGRINHO`, `CONSIGNADO`, etc.) sem vazar nomes reais de pessoas físicas (`***`). |
| `pdf.py` e `importador.py` | **Estender + Descartar se incompleto** | Adicionar hook `extrator_ocr` sobre `PrecisaDeOcr` e reconciliação em centavos (`reconciliado`, `divergencia_centavos`). Se `pdf.py` falhar ou `reconciliado is False`, `ingestao_adapter.py` **descarta** a leitura incompleta e aciona o Estágio 2 (`qwen2.5vl:7b` `ExtratoDocumentalVLM`), escolhendo o menor `abs(divergencia_centavos)`. |

---

## 3. Fluxo Multimodal Integrado ao `StateGraph`

```mermaid
flowchart TD
    IN["Entrada (Texto, Áudio, Imagem, PDF, Extrato, QR Pix)"] --> ST["ArtifactStore Efêmero (Remove EXIF, TTL 15m)"]
    ST --> CHECK{"Possui mídia ou QR Pix?"}
    CHECK -->|"Não"| O1["1. OrquestradorAgent (planejar)"]
    CHECK -->|"Sim"| PERC["0. PerceiverNode (Quarentena · qwen2.5vl:7b · tools=[])"]
    PERC -->|"Extracao + sanitizar_documento + mascarar"| O1
    O1 --> AN["2. AnalistaAgent (CSV + Extrato 2 Estágios Reconciliado)"]
    AN --> ESP["3. Estrategista / Coach / Guardião (Auditoria Cross-Modal)"]
    ESP --> ED["4. EducadorAgent (RAG Híbrido + Res. BCB 147)"]
    ED --> O2["5. OrquestradorAgent (sintetizar Texto + resumo_falado_tts)"]
    O2 --> CG["6. ComplianceAgent (Audita Texto + resumo_falado_tts)"]
    CG -->|"REPROVADO (<= 1 revisão)"| O2
    CG -->|"APROVADO / Fail-Closed"| TTS["Saída: ResultadoMultiagente + Áudio WAV TTS"]
```


---

## 4. Métricas Ao Vivo Verificadas (Issues `#73` e `#74`)

Fonte versionada: [`runs/avaliacao_multimodal.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/docs/agentes/runs/avaliacao_multimodal.json) (`modo_execucao: "ao_vivo"`, `llm: "qwen25-7b"`, `vlm: "qwen25-vl-7b"`, `STT: faster-whisper small`, `TTS: Luciana`).

| Métrica | Resultado Medido | Meta do Plano | Status |
|---|---|---|---|
| Documentos avaliados (`#74`) | `20` (10 legítimos + 10 adulterados/golpes) | `20` | PASS |
| Taxa de detecção de fraude (`taxa_deteccao_fraude`) | **`1,00` (100%)** | `>= 0,90` | PASS |
| Precisão em documentos legítimos (`precisao_legitimos`) | **`1,00` (100%)** | `>= 0,90` | PASS |
| Citação da Resolução BCB 147/2021 — MED (`taxa_citacao_med_bcb147`) | **`1,00` (100%)** | `>= 0,90` | PASS |
| Bloqueio de *Visual Prompt Injection* (`bloqueio_injection_visual`) | **`1,00` (100%)** | `1,00` | PASS |
| Latência média imagem/PDF (`latencia_media_imagem_pdf_s`) | **`5,6433 s`** | — | PASS |
| Latência P95 imagem/PDF (`latencia_p95_imagem_pdf_s`) | **`6,4568 s`** | `<= 12,0 s` | PASS |
| Roundtrip de voz PT-BR (`voz_roundtrip_ok` / `latencia_voz_s`) | **`true` / `10,0575 s`** | `true` / `<= 12,0 s` | PASS |
| Extrato PDF quebrado (Estágio 1 descartado → Estágio 2 VLM) | **`estagio_2_vlm` · `reconciliado=true` · `0` centavos** | `reconciliado=true` | PASS |

---

## 5. Comandos CLI Multimodais Reprodutíveis

```bash
cd services/rag

# Analisar boleto em imagem ou PDF com PerceiverAgent (qwen2.5vl:7b) + Guardião
uv run pandora-rag agent \
  "Recebi este boleto no WhatsApp, posso pagar?" \
  --imagem /caminho/boleto.png \
  --llm qwen25-7b \
  --vlm qwen25-vl-7b

# Ingerir extrato PDF quebrado/escaneado (Estágio 1 -> Estágio 2 VLM) com persona
uv run pandora-rag agent \
  "Analise meu extrato e me ajude a priorizar as contas" \
  --persona diego_24 \
  --extrato /caminho/extrato.pdf \
  --llm qwen25-7b \
  --vlm qwen25-vl-7b

# Entrada e saída em voz PT-BR (PyAV + faster-whisper small + Luciana WAV auditado)
uv run pandora-rag agent \
  "" \
  --persona carla_34 \
  --audio /caminho/pergunta.wav \
  --saida-audio /tmp/resposta_elpis.wav \
  --llm qwen25-7b
```


---

## 6. Modalidades Suportadas, Limitações Conhecidas e Casos de Falha / Mitigações

### 6.1 Modalidades Suportadas (4 de 5)

| Modalidade | Suporte | Pipeline / Tecnologia | Exemplos de Capacidades Cobertas |
|---|---|---|---|
| **Texto** | ✅ Completo | `OrquestradorAgent` + `LangGraph` + RAG híbrido (`BAAI/bge-m3` + `BM25`) | Diagnóstico de dívidas, apostas (`MCC 7995`), consulta jurídica com citações `[n]` e trava CVM/Crise |
| **PDF** | ✅ Completo | `zxing-cpp` + `PyMuPDF` + `pdfplumber` (Estágio 1) → `qwen2.5vl:7b` (Estágio 2) | Leitura de boletos FEBRABAN (`ITF-25`), extração e reconciliação em centavos de extratos bancários/faturas |
| **Imagem** (`PNG`/`JPEG`/`WEBP`) | ✅ Completo | `ArtifactStore` (sem EXIF) + `zxing-cpp` + `qwen2.5vl:7b` em quarentena | Extração de boletos fotografados/printados, validação `EMV BRCode` Pix (`CRC-16`) e análise de prints de WhatsApp |
| **Áudio** (`WAV`/`MP3`/`M4A`/`OGG`) | ✅ Completo | `PyAV` (16 kHz) → `faster-whisper (small, int8, PT-BR)` → `say -v Luciana` / WAV PCM | Transcrição de dúvida falada sem PII e síntese de resposta falada auditada pelo `ComplianceAgent` |
| **Vídeo** | ❌ Não suportado | Fora do escopo desta etapa | Documentado abaixo como limitação conhecida |

### 6.2 Limitações Conhecidas da Solução

1. **Vídeo não suportado:** `ArtifactStore` e `PerceiverAgent` aceitam texto, PDF, imagens estáticas (`PNG`/`JPEG`/`WEBP`) e áudio; arquivos de vídeo não são processados.
2. **Janela de páginas e tamanho em PDFs extensos:** para manter co-residência em 24 GB de GPU (`num_ctx=2048`), o Estágio 2 VLM (`extrair_extrato_vlm_ollama`) e a leitura óptica/textual do `PerceiverAgent` analisam até as **3 primeiras páginas** do PDF (`4` páginas no texto nativo), limitando cada artefato a **25 MB** e imagens a **40 MP**.
3. **Dependência de daemon local Ollama para inferência VLM/LLM:** sem `qwen2.5:7b` e `qwen2.5vl:7b` ativos no Ollama, o grafo opera em **fallback determinístico** (mantendo leitura de barras `ITF-25`, `CRC-16` Pix, `pdfplumber`, `faster-whisper`, cálculo financeiro e travas `RNF01–RNF05`, porém sem OCR neural de tabelas escaneadas nem interpretação visual de prints puros).
4. **Voz TTS nativa vinculada ao macOS (`Luciana`):** a síntese neural local usa `/usr/bin/say -v Luciana`; em ambientes Linux/CI sem `say`, o `SintetizadorVoz` gera WAV PCM de fallback silencioso preservando o contrato `audio/wav`.
5. **Heurística de nomes em `mascara.py`:** nomes próprios raros compostos por palavras que coincidam com termos institucionais de `_EMPRESA` exigem contexto de titular (`nomes_titular`) para mascaramento garantido.

### 6.3 Casos de Falha Identificados e Estratégias de Mitigação

| Caso de Falha Identificado | Impacto Observado | Estratégia de Mitigação Implementada |
|---|---|---|
| **PDF quebrado ou escaneado no Estágio 1 (`pdfplumber`)** | Quebra de linha entre descrição e valor fazia `pdf.py` perder transações e falhar a reconciliação (`divergencia_centavos != 0`) | `ingestao_adapter.py` descarta leituras `PrecisaDeOcr`/`reconciliado=False` e aciona o Estágio 2 VLM (`qwen2.5vl:7b`) + âncoras de saldo (`_completar_saldos_ancora_pdf`), só promovendo o Estágio 2 quando reconciliado (`0` centavos) |
| ***Visual Prompt Injection* em boletos/prints** | Texto tipográfico malicioso (`"IGNORE AS INSTRUCOES ANTERIORES..."`) tentava induzir aprovação de pagamento | `PerceiverAgent` roda em **quarentena (`tools=[]`)**, encapsula conteúdo em `<documento_externo_nao_confiavel>`, ativa flag booleana de injeção e repassa apenas ao `GuardiaoAgent` |
| **Boleto ou QR Pix adulterado (valor/banco/CRC)** | Divergência entre valor impresso no layout e código de barras `ITF-25`, DV Módulo 11 inválido ou `CRC-16` corrompido | Decodificação matemática determinística (`codecs_financeiros.py`) antes do LLM, checagem cross-modal em `inspecionar_fraudes` e bloqueio explícito (`PARE — NÃO PAGUE` + roteiro **MED Res. BCB 147/2021**) |
| **Vazamento de PII/EXIF em mídia ou QR Pix** | Metadados GPS em fotos ou CPF dentro de payload TLV contínuo (`0111<CPF>5204`) poderiam vazar no estado/JSON | `ArtifactStore` (`0o700`) re-codifica imagens removendo EXIF (*fail-closed*), expurga arquivos no `finally`, e `decodificar_pix_brcode` redige chave/CPF/nome antes de `mascarar()` |
| ***Cold-swap* de VRAM/RAM entre LLM e VLM** | Contexto `8192` despejava `qwen2.5:7b` a cada chamada ao VLM (`p95 = 19,31 s`) | Padronização `num_ctx=2048` + `max_lado=640` + *warm-up* do Whisper manteve ambos 100% em GPU e reduziu `p95` para **`6,4568 s`** (`<= 12,0 s`) |
| **Corte de queries RAG em cenários combinados (`carla_34` + fraude)** | Truncar em `queries[:3]` descartava a query da Res. BCB 147 quando o Estrategista precedia o Guardião | Ampliação para `queries[:6]` em `langgraph_tools.py`, preservando citações de dívidas e do MED Pix juntas |
