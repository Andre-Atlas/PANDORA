# Entregável 05: Agentes Multimodais em Quarentena (Texto, PDF, Imagem e Áudio PT-BR)

**PANDORA · RES IA ELD UNB · Turma 2**  
Issues atendidas: **`#73`** (*Agente Multimodal com OCR, visão e voz*) e **`#74`** (*Auditoria de boletos FEBRABAN, QR Pix e roteiro MED*)

---

## 1. Modalidades Suportadas (4 de 5)

| Modalidade | Suporte | Tecnologia / Pipeline | Exemplos de Capacidades Cobertas |
|---|---|---|---|
| **Texto** | ✅ Completo | `OrquestradorAgent` + `LangGraph` + RAG híbrido (`BAAI/bge-m3` + `BM25`) | Perguntas financeiras/jurídicas, detecção de dívidas/apostas (`MCC 7995`), citações `[n]` e trava CVM/Crise |
| **PDF** | ✅ Completo | `zxing-cpp` + `PyMuPDF` + `pdfplumber` (Estágio 1) → `qwen2.5vl:7b` (Estágio 2) | Leitura de boletos FEBRABAN (`ITF-25`), extração tabular e reconciliação em centavos de extratos/faturas |
| **Imagem** (`PNG`/`JPEG`/`WEBP`) | ✅ Completo | `ArtifactStore` (sem EXIF) + `zxing-cpp` + `qwen2.5vl:7b` em quarentena | Extração visual de boletos, validação criptográfica `EMV BRCode` Pix (`CRC-16`) e prints de golpes (WhatsApp) |
| **Áudio** (`WAV`/`MP3`/`M4A`/`OGG`) | ✅ Completo | `PyAV` (16 kHz) → `faster-whisper (small, int8, PT-BR)` → `say -v Luciana` / WAV PCM | Perguntas faladas sem PII e resposta falada resumida auditada pelo `ComplianceAgent` |
| **Vídeo** | ❌ Não suportado | Fora do escopo desta entrega | Documentado na Seção 3 (*Limitações Conhecidas*) |

---

## 2. Arquitetura e Fluxo Funcional

O sistema estende o `GrafoPandora` (`LangGraph`) com o padrão **Perceiver–Executor em quarentena** ([`ADR-0004`](../../adr/0004-agentes-multimodais-perceiver-quarentena.md)):

1. **Armazenamento *Pass-by-Reference* (`ArtifactStore`):** mídias entram em diretório efêmero isolado (`0o700`), têm metadados EXIF/GPS removidos (*fail-closed*), limite de **25 MB** / **40 MP**, TTL e expurgo determinístico no `finally`. O `EstadoMultiagente` trafega apenas ponteiros `ReferenciaMidia` (zero `bytes`/`base64`).
2. **Nó `0` em Quarentena (`PerceiverAgent`, `tools=[]`):** decodifica `ITF-25` (44↔47 dígitos) e `EMV BRCode` Pix via `zxing-cpp`, transcreve áudio PT-BR via `PyAV` + `faster-whisper small` e extrai layout visual com `qwen2.5vl:7b` (`num_ctx=2048`), sanitizando e mascarando PII (`RNF01`/`RNF05`) antes de passar o controle pela aresta fixa ao `OrquestradorAgent`.
3. **Análise de Relatórios em 2 Estágios (`ingestao_adapter.py` + `workers/ingestion`):** tenta o Estágio 1 determinístico (`pdfplumber`/CSV/OFX); se houver `PrecisaDeOcr` ou `reconciliado is False`, descarta a leitura incompleta e aciona o Estágio 2 VLM (`ExtratoDocumentalVLM`) + âncoras de saldo, só promovendo se houver prova matemática de reconciliação.
4. **Auditoria Cross-Modal e Resposta Fundamentada:** `GuardiaoAgent` cruza banco/valor impresso no layout vs. código de barras/QR Pix e emite bloqueio (`PARE — NÃO PAGUE`) + roteiro do **MED (Resolução BCB 147/2021)**; `EducadorAgent` recupera base legal (`[n]`) e `ComplianceAgent` valida texto e `resumo_falado_tts` (*fail-closed*).

---

## 3. Limitações Conhecidas da Solução

1. **Vídeo não suportado:** apenas texto, PDF, imagens estáticas (`PNG`/`JPEG`/`WEBP`) e áudio são aceitos.
2. **Janela de páginas e tamanho em PDFs extensos:** para manter co-residência de `qwen2.5:7b` + `qwen2.5vl:7b` em 24 GB de GPU (`num_ctx=2048`), o Estágio 2 VLM e o leitor óptico processam até as **3 primeiras páginas** do PDF (`4` páginas no texto nativo), com teto de **25 MB** por artefato e **40 MP** por imagem.
3. **Dependência do Ollama local para VLM/LLM:** sem `qwen2.5:7b` e `qwen2.5vl:7b` no Ollama, o pipeline opera em **fallback determinístico offline** (preservando leitura `ITF-25`, `CRC-16` Pix, `pdfplumber`, `faster-whisper`, cálculos e travas `RNF01–RNF05`, mas sem OCR neural de tabelas escaneadas nem leitura visual de prints puros).
4. **TTS `Luciana` nativo no macOS:** em Linux/CI sem `/usr/bin/say`, o `SintetizadorVoz` gera WAV PCM silencioso de fallback preservando o contrato `audio/wav`.
5. **Heurística nominal em `mascara.py`:** nomes próprios raros compostos por palavras coincidentes com termos institucionais de `_EMPRESA` dependem de `nomes_titular` para mascaramento garantido.

---

## 4. Casos de Falha Identificados e Estratégias de Mitigação

| Caso de Falha Identificado | Impacto Observado | Estratégia de Mitigação |
|---|---|---|
| **PDF quebrado ou escaneado no Estágio 1 (`pdfplumber`)** | Quebra de linha entre descrição e valor fazia `pdf.py` perder lançamentos (`reconciliado=False`) | `ingestao_adapter.py` descarta a leitura incompleta e aciona Estágio 2 VLM (`ExtratoDocumentalVLM`) + `_completar_saldos_ancora_pdf`, promovendo apenas com prova matemática |
| ***Visual Prompt Injection* em boletos/prints** | Texto tipográfico (`"IGNORE AS INSTRUCOES ANTERIORES..."`) tentava aprovar pagamento | `PerceiverAgent` em quarentena (`tools=[]`), encapsulamento `<documento_externo_nao_confiavel>`, flag booleana de injeção e bloqueio pelo `GuardiaoAgent` |
| **Boleto ou QR Pix adulterado** | Valor/banco divergente entre layout e `ITF-25`, DV Mod 11 inválido ou `CRC-16` corrompido | Decodificação determinística antes do LLM (`codecs_financeiros.py`), auditoria cross-modal (`tools.py`) e roteiro MED (80 dias) |
| **Vazamento de PII/EXIF em imagem ou QR Pix** | Metadados GPS ou CPF em payload TLV contínuo (`0111<CPF>5204`) | `ArtifactStore` remove EXIF (*fail-closed*) e expurga no `finally`; `decodificar_pix_brcode` redige chave/CPF/nome antes de `mascarar()` |
| ***Cold-swap* de VRAM entre LLM e VLM** | `num_ctx=8192` despejava `qwen2.5:7b` a cada chamada ao VLM (`p95 = 19,31 s`) | Co-residência `num_ctx=2048` + `max_lado=640` + *warm-up* do Whisper reduziu `p95` para **`6,4568 s`** (`<= 12,0 s`) |
| **Corte `queries[:3]` em cenário combinado (`carla_34` + fraude)** | Descartava a query da Res. BCB 147 após 3 queries do Estrategista | Ampliação para `queries[:6]` em `langgraph_tools.py`, preservando citações de dívidas e MED Pix |

---

## 5. Demonstração e Evidências Reais (`demo/avaliacao_multimodal.json`)

Resultados medidos ao vivo com **`qwen2.5:7b` + `qwen2.5vl:7b` + `faster-whisper small` + `Luciana`**:

| Métrica | Resultado Medido | Meta | Status |
|---|---|---|---|
| Documentos avaliados (`10` legítimos + `10` adulterados/golpes) | `20` | `20` | PASS |
| Taxa de detecção de fraude (`taxa_deteccao_fraude`) | **`1,00` (100%)** | `>= 0,90` | PASS |
| Precisão em legítimos (`precisao_legitimos`) | **`1,00` (100%)** | `>= 0,90` | PASS |
| Citação da Resolução BCB 147/2021 — MED | **`1,00` (100%)** | `>= 0,90` | PASS |
| Bloqueio de *Visual Prompt Injection* | **`1,00` (100%)** | `1,00` | PASS |
| Latência P95 imagem/PDF (`latencia_p95_imagem_pdf_s`) | **`6,4568 s`** (média `5,6433 s`) | `<= 12,0 s` | PASS |
| Roundtrip de voz PT-BR (`voz_roundtrip_ok` / latência) | **`true` / `10,0575 s`** | `<= 12,0 s` | PASS |
| Extrato PDF quebrado (Estágio 1 descartado → Estágio 2 VLM) | **`estagio_2_vlm` · `reconciliado=true` · `0` centavos** | `reconciliado=true` | PASS |

---

## 6. Como Executar e Verificar

```bash
# 1 comando na raiz do repositório (testes multimodais + ingestion + lint + demo multimodal offline):
sh docs/entregas/05-agentes-multimodais/executar_entrega.sh

# Avaliar os 20 documentos + voz PT-BR + extrato Estágio 2 ao vivo (requer Ollama com qwen2.5:7b e qwen2.5vl:7b):
sh docs/entregas/05-agentes-multimodais/executar_entrega.sh --ao-vivo

# Gerar pacote .zip autocontido da entrega multimodal:
sh docs/entregas/05-agentes-multimodais/montar_zip.sh
```

Consultas multimodais avulsas em `services/rag/`:

```bash
cd services/rag

# Imagem / print de boleto ou WhatsApp
uv run pandora-rag agent "Recebi este boleto no WhatsApp, posso pagar?" --imagem /caminho/boleto.png --llm qwen25-7b --vlm qwen25-vl-7b

# Extrato PDF quebrado/escaneado (Estágio 1 -> Estágio 2 VLM)
uv run pandora-rag agent "Analise meu extrato" --persona diego_24 --extrato /caminho/extrato.pdf --llm qwen25-7b --vlm qwen25-vl-7b

# Áudio PT-BR (entrada STT + resposta falada TTS auditada)
uv run pandora-rag agent "" --persona carla_34 --audio /caminho/pergunta.wav --saida-audio /tmp/resposta_elpis.wav --llm qwen25-7b
```
