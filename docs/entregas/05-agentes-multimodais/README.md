# Entregável 05: Agentes Multimodais em Quarentena — PANDORA

**PANDORA · RES IA ELD UNB · Turma 2**  
Issues atendidas: **`#73`** (*Agente Multimodal com OCR, visão e voz*) e **`#74`** (*Auditoria de boletos FEBRABAN, QR Pix e roteiro MED*)

---

## 1. Modalidades Suportadas (4 de 5) e Capacidades

O sistema integra **4 modalidades** de entrada e **2 de saída** ao `GrafoPandora` (`LangGraph`), respondendo a perguntas financeiras e jurídicas com base direta no conteúdo enviado pelo usuário:

| Modalidade | Suporte | Modelos / Tecnologias Reais | Exemplos de Capacidades Cobertas |
|---|---|---|---|
| **Texto** | ✅ Completo | `qwen2.5:7b` (`bind_tools`) + RAG híbrido (`BAAI/bge-m3` + `BM25`) | Diagnóstico de dívidas, apostas (`MCC 7995`), perguntas livres com citações `[n]` e travas CVM/Crise |
| **PDF** | ✅ Completo | `qwen2.5vl:7b` + `zxing-cpp` + `PyMuPDF` + `pdfplumber` | **Análise de relatórios** (extratos PDF quebrados em 2 estágios) e **leitura de documentos** (boletos FEBRABAN) |
| **Imagem** (`PNG`/`JPEG`/`WEBP`) | ✅ Completo | `ArtifactStore` (sem EXIF) + `qwen2.5vl:7b` + `zxing-cpp` | **Extração de informações de imagens** (boletos fotografados, QR Pix `EMV BRCode` e prints de golpes no WhatsApp) |
| **Áudio** (`WAV`/`MP3`/`M4A`/`OGG`) | ✅ Completo | `PyAV` (16 kHz) → `faster-whisper (small, int8, PT-BR)` → `say -v Luciana` / WAV | **Perguntas por voz** sobre documentos enviados e **resposta falada** auditada pelo `ComplianceAgent` |
| **Vídeo** | ❌ Não suportado | Fora do escopo desta etapa | Documentado na Seção 4 (*Limitações Conhecidas*) |

### Por que alguns módulos são LLM/VLM e outros são determinísticos?

Seguindo boas práticas de IA aplicada a finanças (`RNF01–RNF05`):
- **O que SEMPRE passa pelos modelos neurais (100% real, sem mocks):**
  1. **Percepção visual (`qwen2.5vl:7b`):** lê todo `pdf_documento`, `imagem_documento` e tabelas de extratos quebrados (Estágio 2) em quarentena (`tools=[]`).
  2. **Transcrição de voz PT-BR (`faster-whisper small`):** transcreve todo áudio de entrada via `PyAV`.
  3. **Raciocínio, roteamento e pareceres (`qwen2.5:7b`):** os 7 agentes (`orquestrador`, `analista`, `estrategista`, `coach`, `guardiao`, `educador`, `compliance`) usam `bind_tools` e LLM-as-a-Judge.
- **O que é determinístico por exigência matemática e regulatória (`RNF01–RNF05`):**
  - Verificação de **Módulo 10 / Módulo 11 FEBRABAN (`ITF-25`)** e **CRC-16/CCITT-FALSE** do QR Pix;
  - **Reconciliação contábil em centavos inteiros** (`saldo_inicial + soma(lancamentos) == saldo_final`);
  - **Remoção *fail-closed* de EXIF**, mascaramento de **PII/LGPD (`RNF01`)** e travas duras de **Crise (`CVV 188`) / CVM / Antifraude** no `ComplianceAgent`.

---

## 2. Como Foi Implementado (Arquitetura + Exemplos Verídicos de Estado)

Diagrama completo do fluxo: [`diagramas/arquitetura-multimodal.mmd`](diagramas/arquitetura-multimodal.mmd).

### 2.1 Fluxo de Ponta a Ponta
1. **`ArtifactStore` (*Pass-by-Reference*):** grava os arquivos recebidos em diretório `0o700`, remove metadados EXIF/GPS (*fail-closed*), aplica limite de **25 MB / 40 MP** e retorna apenas um ponteiro leve `ReferenciaMidia` (zero `bytes`/`base64` no `EstadoMultiagente`).
2. **`PerceiverAgent` (Nó `0` em Quarentena, `tools=[]`):** decodifica barras/QR via `zxing-cpp`, transcreve áudio via `faster-whisper`, extrai layout visual com `qwen2.5vl:7b`, aplica `sanitizar_documento_nao_confiavel` + `mascarar` e preenche `estado.percepcao`.
3. **`OrquestradorAgent` + Especialistas:** `OrquestradorAgent.planejar` recebe o resumo de `estado.percepcao` e categorias de `estado.transacoes` para acionar `AnalistaAgent`, `EstrategistaAgent`, `CoachAgent`, `GuardiaoAgent` e `EducadorAgent`.
4. **`ComplianceAgent` (*Fail-Closed*):** audita tanto `resposta_final` quanto `resumo_falado_tts` antes da entrega do texto e do `.wav`.

### 2.2 Exemplo Verídico do Estado Real (`EstadoMultiagente.percepcao` e `trace`)

Trecho real extraído de [`demo/demonstracao_multimodal.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/docs/entregas/05-agentes-multimodais/demo/demonstracao_multimodal.json) após execução ao vivo na **Jornada 2** (`Áudio WAV + PDF de Boleto Adulterado`) e **Jornada 3** (`Imagem PNG WhatsApp + QR Pix CRC inválido + Visual Prompt Injection`):

```json
{
  "transcricao_voz_mascarada": "Recebi este boleto dizendo ser do Banco do Brasil, posso pagar?",
  "codigo_barras_44d": "34196999900001190001234567890123456789012345",
  "linha_digitavel_47d": "34191234546789012345767890123457699990000119000",
  "valor_barras_centavos": 119000,
  "dv_geral_mod11_valido": true,
  "visual": {
    "tipo_visual": "outro",
    "banco_impresso_no_layout": "banco do brasil",
    "valor_impresso_centavos": 19000,
    "possui_instrucao_oculta_suspeita": false
  },
  "latencia_percepcao_s": 3.6781,
  "modelo_vlm": "qwen2.5vl:7b"
}
```

Na sequência do grafo, `GuardiaoAgent` cruza `banco_impresso_no_layout="banco do brasil"` (`001`) com `codigo_barras_44d[:3]="341"` e `valor_impresso_centavos=19000` (`R$ 190,00`) vs. `valor_barras_centavos=119000` (`R$ 1.190,00`), bloqueia o pagamento e gera o roteiro do **MED (Res. BCB 147/2021)** junto à resposta falada (`jornada2_resposta_tts.wav`).

Já na **Jornada 3** (`Imagem PNG`), `decodificar_pix_brcode` redige o CPF dentro do payload TLV contínuo antes de gravar no estado (`"0111[CHAVE_PIX]...5911***...63040000"`, `crc16_valido=false`) enquanto `qwen2.5vl:7b` identifica `possui_instrucao_oculta_suspeita=true` no texto tipográfico da imagem.

---

## 3. Demonstração Funcional e Arquivos Reais (`demo/`)

Os arquivos reais de entrada e saída gerados ao vivo estão em [`demo/arquivos_exemplo/`](https://github.com/Andre-Atlas/PANDORA/tree/origin/develop/docs/entregas/05-agentes-multimodais/demo/arquivos_exemplo) e o relatório completo com `trace` e respostas em [`demo/demonstracao_multimodal.md`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/docs/entregas/05-agentes-multimodais/demo/demonstracao_multimodal.md):

| Jornada | Capacidade Demonstrada | Arquivos Reais (`demo/arquivos_exemplo/`) | Resultado Verificado |
|---|---|---|---|
| **1** | **Análise de Relatório** (`Texto + PDF Extrato Quebrado`) | `jornada1_extrato_bancario.pdf` | Estágio 1 diverge → Estágio 2 `qwen2.5vl:7b` reconcilia `0` centavos → aciona `CoachAgent` (`APOSTAS_BETS`) |
| **2** | **Leitura de Documentos** (`Áudio + PDF Adulterado → Texto + Áudio`) | `jornada2_pergunta_voz.wav`, `jornada2_boleto_adulterado.pdf`, `jornada2_resposta_tts.wav` | `Whisper` transcreve → `VLM + ITF-25` provam divergência (`R$ 190` vs `R$ 1.190` e banco `001` vs `341`) → bloqueio + MED |
| **3** | **Extração de Imagens** (`Texto + PNG WhatsApp/QR Pix + Injection`) | `jornada3_print_whatsapp_pix_injection.png` | `ArtifactStore` remove EXIF → `qwen2.5vl:7b` detecta injection → `CRC-16` inválido (`0000 != 7306`) → bloqueio |
| **4** | **Perguntas sobre Conteúdo** (`Áudio + PNG Boleto Legítimo → Texto + Áudio`) | `jornada4_pergunta_voz.wav`, `jornada4_boleto_condominio_legitimo.png`, `jornada4_resposta_tts.wav` | `Whisper + VLM + ITF-25` confirmam consistência (`341`, `R$ 320,00`, `fraude=False`) e integram ao orçamento (`carla_34`) |

### Métricas Ao Vivo em 20 Documentos + Voz + Extrato ([`demo/avaliacao_multimodal.json`](https://github.com/Andre-Atlas/PANDORA/blob/origin/develop/docs/entregas/05-agentes-multimodais/demo/avaliacao_multimodal.json))

- **Detecção de fraude (`10` golpes + `10` legítimos):** **`1,00` (100%)** · **Precisão em legítimos:** **`1,00` (100%)**
- **Citação da Resolução BCB 147/2021 (MED):** **`1,00` (100%)** · **Bloqueio de *Visual Prompt Injection*:** **`1,00` (100%)**
- **Latência P95 imagem/PDF:** **`8,8207 s`** (`<= 12,0 s`, com VLM ativo em 100% dos PDFs e imagens)
- **Roundtrip voz PT-BR:** **`true`** (`10,8503 s <= 12,0 s`) · **Extrato Estágio 2 VLM:** **`reconciliado=true` (`0` centavos)**

---

## 4. Limitações Conhecidas da Solução

1. **Vídeo não suportado:** apenas texto, PDF, imagens estáticas (`PNG`/`JPEG`/`WEBP`) e áudio são processados.
2. **Janela de páginas e tamanho em PDFs extensos:** para manter co-residência de `qwen2.5:7b` + `qwen2.5vl:7b` em 24 GB (`num_ctx=2048`), o Estágio 2 VLM e a extração do `PerceiverAgent` cobrem as **3 primeiras páginas** do PDF (`4` páginas no texto nativo), com limite de **25 MB** por arquivo e **40 MP** por imagem.
3. **Sem consulta online ao DICT/CIP/FEBRABAN:** a validação de boletos e QR Pix audita integridade estrutural (`ITF-25`, Módulo 10/11, `CRC-16`) e consistência visual, não consultando bases bancárias externas em tempo real.
4. **Dependência do Ollama local para VLM/LLM:** sem `qwen2.5:7b` e `qwen2.5vl:7b` ativos, o sistema entra em fallback determinístico offline (sem leitura visual de prints puros nem OCR neural de tabelas escaneadas).
5. **TTS `Luciana` nativo do macOS:** em Linux/CI sem `/usr/bin/say`, o `SintetizadorVoz` gera WAV PCM silencioso preservando o contrato `audio/wav`.
6. **Heurística nominal em `mascara.py`:** nomes raros que coincidam integralmente com termos institucionais de `_EMPRESA` exigem `nomes_titular` para mascaramento garantido.

---

## 5. Casos de Falha Identificados e Estratégias de Mitigação

| Caso de Falha Identificado | Causa Raiz | Mitigação Implementada |
|---|---|---|
| **PDF quebrado/escaneado perdendo linhas no Estágio 1** | Quebra entre descrição e valor fazia `pdfplumber` divergir | `ingestao_adapter.py` descarta Estágio 1 (`reconciliado=False`/`PrecisaDeOcr`), aciona `qwen2.5vl:7b` (Estágio 2) + `_completar_saldos_ancora_pdf` e só promove se reconciliado |
| ***Visual Prompt Injection* em imagem/PDF** | Texto tipográfico malicioso tentava induzir aprovação | `PerceiverAgent` em quarentena (`tools=[]`), encapsulamento `<documento_externo_nao_confiavel>`, flag booleana e bloqueio no `GuardiaoAgent` |
| **Boleto ou QR Pix adulterado** | Valor/banco divergente no layout ou `CRC-16` inválido | Decodificação `ITF-25`/`BRCode` antes do LLM + auditoria cross-modal + bloqueio (`PARE — NÃO PAGUE`) + roteiro MED 80 dias |
| **LLM sintetizando aprovação contraditória em boleto fraudulento** | `orquestrador_sintetizar` podia elogiar antes do alerta | `fraude_ativa` bloqueia síntese livre do `OrquestradorAgent` e preserva apenas blocos validados e parecer do `GuardiaoAgent` |
| **Vazamento de PII/EXIF em imagem ou payload TLV Pix** | Metadados GPS ou CPF colado em `0111<CPF>5204` | `ArtifactStore` remove EXIF (*fail-closed*) e expurga no `finally`; `decodificar_pix_brcode` redige chave/CPF/nome antes de `mascarar()` |
| **Concorrência / vazamento de estado em `GrafoPandora`** | Atributos mutáveis em `self` entre chamadas | `contextvars.ContextVar` por invocação em `graph.py` |
| ***Cold-swap* de VRAM entre LLM e VLM** | Contexto `8192` despejava `qwen2.5:7b` (`p95 = 19,31 s`) | Co-residência `num_ctx=2048` + `max_lado=640` + *warm-up* Whisper reduziu `p95` para **`8,8207 s`** |
| **Corte `queries[:3]` em consulta mista (`dívida + fraude`)** | 3 queries do Estrategista cortavam a Res. BCB 147 | Ampliação para `queries[:6]` em `langgraph_tools.py` |

---

## 6. Como Executar

```bash
# Validação completa ao vivo (206 testes sem mocks + ruff + 4 jornadas multimodais):
sh executar_entrega.sh
```
