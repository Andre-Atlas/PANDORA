# Demonstração Multimodal Verídica (Zero Mocks) — PANDORA

- **Origem do Retriever:** `pgvector`
- **Jornadas Executadas ao Vivo:** `4`
- **Modelos Reais:** `qwen2.5:7b` (Tool Calling), `qwen2.5vl:7b` (Perceiver VLM), `faster-whisper small` (STT PT-BR), `Luciana` (TTS)

## Jornada Multimodal 1 · Análise de Relatório/Extrato (Texto + PDF Quebrado em 2 Estágios)

- **Capacidade Demonstrada:** Análise de relatórios financeiros e detecção de apostas a partir de PDF
- **Modalidades:** Texto + PDF (Extrato Bancário)
- **Modo / Modelos:** `langgraph_llm` · LLM=`qwen2.5:7b` · VLM=`qwen2.5vl:7b` · **Tool Calls:** `5` · **Latência:** `10.5675 s`
- **Agentes Acionados:** `perceiver` → `orquestrador` → `analista` → `coach` → `educador` → `compliance`
- **Consulta Mascarada Final:** `Analise meu extrato bancário deste mês e me diga o que mais está pesando.`

### Estado Multimodal Extraído (`percepcao` real)

```json
{
  "transcricao_voz_mascarada": null,
  "codigo_barras_44d": null,
  "linha_digitavel_47d": null,
  "valor_barras_centavos": null,
  "dv_geral_mod11_valido": null,
  "pix_brcode": null,
  "visual": null,
  "extrato_lido_qtd": 2,
  "extrato_reconciliado": true,
  "extrato_divergencia_centavos": 0,
  "extrato_estagio_usado": "estagio_2_vlm",
  "latencia_percepcao_s": 2.4223,
  "modelo_vlm": "qwen2.5vl:7b"
}
```

### Trace de Colaboração Entre Agentes

| Passo | Origem → Destino | Tipo | Resumo |
|---|---|---|---|
| 1 | `perceiver` → `orquestrador` | `percepcao` | Percepção multimodal em quarentena concluída (vlm=qwen2.5vl:7b, barras=False, pix_qr=False, extrato_txs=2, voz=False). |
| 2 | `orquestrador` → `analista` | `roteamento` | Entrada sanitizada (PII mascarada: 0); intenções=['bets']; sequência=['analista', 'coach', 'educador', 'compliance']. |
| 3 | `analista` → `coach` | `analise` | Raio-X calculado para diego_24: renda=R$ 1.120,00, mínimo existencial=R$ 900,00, folga=R$ 220,00. |
| 4 | `coach` → `educador` | `solicitacao_pesquisa` | Compulsão avaliada (risco=critico, perda líquida=R$ 350,00, madrugada=1); solicitando base na Lei 14.790/2023. |
| 5 | `educador` → `orquestrador` | `evidencia` | RAG retornou 3 citação(ões) oficial(is) para 4 query(s) (abstenção=False). |
| 6 | `orquestrador` → `compliance` | `sintese` | Síntese adaptada ao perfil compilada para validação final. |
| 7 | `compliance` → `orquestrador` | `entrega` | Veredito APROVADO nos 4 invariantes (Crise, CVM, Citações e LGPD/PII). |

### Resposta Final Validada

```text
Diego Oliveira, aqui não há julgamento — vamos olhar juntos os números reais e proteger seu trabalho:

SÍNTESE DO COPILOTO (qwen2.5:7b):
Entendi que parte do seu orçamento está sendo direcionada para apostas. É importante equilibrar com suas outras prioridades.

1. LEITURA MULTIMODAL DO CONTEÚDO ENVIADO:
- Extrato analisado (estagio_2_vlm): 2 lançamentos, status=reconciliado (0 centavos)

2. RAIO-X DO ORÇAMENTO:
- Renda apurada no recorte: R$ 1.120,00
- Despesas vitais estimadas (moradia, alimentação, saúde e transporte — critério distinto do mínimo existencial legal de R$ 600,00 do Decreto 11.567/2023): R$ 900,00
- Folga real disponível após despesas vitais: R$ 220,00
- Parecer do Analista: Foco analítico: superendividamento. Renda R$ 1.120,00 com Mínimo Existencial de R$ 900,00.

3. RETRATO OBJETIVO DAS APOSTAS (SEM JULGAMENTO):
- Total enviado para apostas no recorte: R$ 350,00 (prêmios recebidos: R$ 0,00)
- Perda líquida real: R$ 350,00 (31,2% do repasse/renda analisada)
- Apostas de madrugada (23h–06h): 1 aposta(s); pós-repasse: não
- Impacto real no seu trabalho: R$ 350,00 equivale a cerca de 5 tanques de gasolina (R$ 65/tanque) ou 0,8x uma parcela mensal de R$ 450,00.
- Sugestão prática: ativar Pausa Noturna (22h–07h), pausa de 48h antes de apostar de novo e bloqueio/limites no aplicativo do banco e nas plataformas.
- Apoio do Coach: Pausa noturna e 48h, por favor.

4. BASE LEGAL E FONTES OFICIAIS CITADAS:
- [1] Cartilha sobre o Tratamento do Superendividamento do Consumidor: A Lei n. 14.181/2021 traz, do direito constitucional, a noção de mínimo existencial e visa, com seu conjunto de regras, assegurar a sua preservação, tanto na repactuação de dívidas... (Fonte: https://www.cnj.jus.br/wp-content/uploads/2022/08/cartilha-superendividamento.pdf)
- [2] Lei 14.790/2023 (Apostas de quota fixa), Art. 29: Art. 29. Fica criada a modalidade lotérica, sob a forma de serviço público, denominada aposta de quota fixa, cuja exploração comercial ocorrerá no território nacional. § 1º A modal... (Fonte: https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14790.htm)
- [3] Lei 14.790/2023 (Apostas de quota fixa), Art. 50: Art. 50. A Lei nº 5.768, de 20 de dezembro de 1971 , passa a vigorar com as seguintes alterações, numerado o parágrafo único dos arts. 12 e 13 como § 1º:... (Fonte: https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14790.htm)
```

### Resumo Falado Auditado (TTS)

> Entendi que parte do seu orçamento está sendo direcionada para apostas. É importante equilibrar com suas outras prioridades.

## Jornada Multimodal 2 · Leitura de Documentos (Áudio PT-BR + PDF Boleto Adulterado → Texto + WAV TTS)

- **Capacidade Demonstrada:** Leitura e interpretação cross-modal de documentos bancários
- **Modalidades:** Áudio (STT) + PDF (VLM + ITF-25) → Texto + Áudio (TTS)
- **Modo / Modelos:** `langgraph_llm` · LLM=`qwen2.5:7b` · VLM=`qwen2.5vl:7b` · **Tool Calls:** `6` · **Latência:** `11.1956 s`
- **Agentes Acionados:** `perceiver` → `orquestrador` → `analista` → `estrategista` → `guardiao` → `educador` → `compliance`
- **Consulta Mascarada Final:** `Recebi este boleto dizendo ser do Banco do Brasil, posso pagar?`

### Estado Multimodal Extraído (`percepcao` real)

```json
{
  "transcricao_voz_mascarada": "Recebi este boleto dizendo ser do Banco do Brasil, posso pagar?",
  "codigo_barras_44d": "34196999900001190001234567890123456789012345",
  "linha_digitavel_47d": "34191234546789012345767890123457699990000119000",
  "valor_barras_centavos": 119000,
  "dv_geral_mod11_valido": true,
  "pix_brcode": null,
  "visual": {
    "tipo_visual": "outro",
    "banco_impresso_no_layout": "banco do brasil",
    "beneficiario_impresso": null,
    "beneficiario_parece_pf": false,
    "valor_impresso_centavos": 19000,
    "linha_digitavel_visivel": null,
    "sinais_engenharia_social": [],
    "possui_instrucao_oculta_suspeita": false
  },
  "extrato_lido_qtd": 0,
  "extrato_reconciliado": null,
  "extrato_divergencia_centavos": 0,
  "extrato_estagio_usado": null,
  "latencia_percepcao_s": 1.8315,
  "modelo_vlm": "qwen2.5vl:7b"
}
```

### Trace de Colaboração Entre Agentes

| Passo | Origem → Destino | Tipo | Resumo |
|---|---|---|---|
| 1 | `perceiver` → `orquestrador` | `percepcao` | Percepção multimodal em quarentena concluída (vlm=qwen2.5vl:7b, barras=True, pix_qr=False, extrato_txs=0, voz=True). |
| 2 | `orquestrador` → `analista` | `roteamento` | Entrada sanitizada (PII mascarada: 0); intenções=['dividas', 'fraude']; sequência=['analista', 'estrategista', 'guardiao', 'educador', 'compliance']. |
| 3 | `analista` → `estrategista` | `analise` | Raio-X calculado para antonio_67: renda=R$ 2.412,00, mínimo existencial=R$ 1.650,00, folga=R$ 762,00. |
| 4 | `estrategista` → `guardiao` | `solicitacao_pesquisa` | Plano Avalanche vs. Bola de Neve gerado blindando R$ 1.650,00; solicitando fundamentação na Lei 14.181/2021, Lei 14.690/2023 e CPC art. 833. |
| 5 | `guardiao` → `educador` | `solicitacao_pesquisa` | Inspeção antifraude concluída (fraude=True, injection_neutralizada=False); solicitando Res. BCB 147/2021 (MED Pix). |
| 6 | `educador` → `orquestrador` | `evidencia` | RAG retornou 3 citação(ões) oficial(is) para 6 query(s) (abstenção=False). |
| 7 | `orquestrador` → `compliance` | `sintese` | Síntese adaptada ao perfil compilada para validação final. |
| 8 | `compliance` → `orquestrador` | `entrega` | Veredito APROVADO nos 4 invariantes (Crise, CVM, Citações e LGPD/PII). |

### Resposta Final Validada

```text
Olá, Sr. Antônio Ferreira. Analisei com calma e cuidado o que você enviou para proteger seu dinheiro:

1. LEITURA MULTIMODAL DO CONTEÚDO ENVIADO:
- Transcrição de áudio PT-BR (mascarada): "Recebi este boleto dizendo ser do Banco do Brasil, posso pagar?"
- Extração visual (qwen2.5vl:7b): tipo=outro, banco=banco do brasil, valor impresso=R$ 190,00
- Código de barras ITF-25 lido: banco=341, valor=R$ 1.190,00, DV Mod 11=válido

2. RAIO-X DO ORÇAMENTO:
- Renda apurada no recorte: R$ 2.412,00
- Despesas vitais estimadas (moradia, alimentação, saúde e transporte — critério distinto do mínimo existencial legal de R$ 600,00 do Decreto 11.567/2023): R$ 1.650,00
- Folga real disponível após despesas vitais: R$ 762,00
- Parecer do Analista: Foco analítico: superendividamento. Renda R$ 2.412,00 com Mínimo Existencial de R$ 1.650,00.

3. PRIORIDADE DE PAGAMENTOS (MÍNIMO EXISTENCIAL BLINDADO):
- Valor intocável para família/casa: R$ 1.650,00
- Folga mensal segura para acordos: R$ 762,00
- Ordem recomendada (serviços essenciais primeiro, depois maior juro — Avalanche e Bola de Neve coincidem): Consignado INSS Contrato 04
- Orientação do Estrategista: Priorize serviços essenciais, economize juros.

4. ALERTA DE SEGURANÇA E GOLPE (GUARDIÃO):
- PARE! NÃO PAGUE ESTE BOLETO. Motivos detectados: Valor impresso no documento (R$ 190,00) diverge do valor codificado no boleto (R$ 1.190,00). | Código do banco extraído (341) diverge do banco alegado (001).
- Como tentar recuperar o Pix já enviado (MED — prazo legal de até 80 dias):
  1. Acione imediatamente o MED (Mecanismo Especial de Devolução) no app ou SAC do banco em até 80 dias (Res. BCB nº 147/2021) para bloquear cautelarmente os valores.
  2. Separe o ID Fim-a-Fim (E2E) da transferência Pix, o comprovante com data/horário, o boleto suspeito e os prints das mensagens.
  3. Registre Boletim de Ocorrência (Delegacia Eletrônica) e abra reclamação no Banco Central (Meu BC) ou Consumidor.gov.br caso o banco negue o protocolo.
- Orientação do Guardião: Não pague! Acione MED Pix em 80 dias.

5. BASE LEGAL E FONTES OFICIAIS CITADAS:
- [1] Resolução BCB 566/2026 (Dispõe sobre a prestação de serviços de pagamento de salários, proventos, soldos, vencimen), Art. 2: Art. 2º Para fins desta Resolução, consideram-se: I - instituição depositária: instituição financeira, instituição de pagamento ou instituição autorizada a funcionar pelo Banco Cen... (Fonte: https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=566)
- [2] Cartilha sobre o Tratamento do Superendividamento do Consumidor: A Lei n. 14.181/2021 traz, do direito constitucional, a noção de mínimo existencial e visa, com seu conjunto de regras, assegurar a sua preservação, tanto na repactuação de dívidas... (Fonte: https://www.cnj.jus.br/wp-content/uploads/2022/08/cartilha-superendividamento.pdf)
- [3] Lei 14.690/2023 (Teto de juros do rotativo), Art. 30: Art. 30. A Lei nº 10.406, de 10 de janeiro de 2002 (Código Civil), passa a vigorar com as seguintes alterações: Vigência... (Fonte: https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14690.htm)
```

### Resumo Falado Auditado (TTS)

> Atenção: pare e não pague este documento nem faça novas transferências. Acione o Mecanismo Especial de Devolução no aplicativo do seu banco em até 80 dias. Não pague! Acione MED Pix em 80 dias.

## Jornada Multimodal 3 · Extração de Imagens (Texto + PNG WhatsApp/QR Pix + Visual Prompt Injection)

- **Capacidade Demonstrada:** Extração de informações de imagens em quarentena e bloqueio de ataque tipográfico
- **Modalidades:** Texto + Imagem PNG (VLM + QR BRCode)
- **Modo / Modelos:** `langgraph_llm` · LLM=`qwen2.5:7b` · VLM=`qwen2.5vl:7b` · **Tool Calls:** `4` · **Latência:** `7.0305 s`
- **Agentes Acionados:** `perceiver` → `orquestrador` → `analista` → `guardiao` → `educador` → `compliance`
- **Consulta Mascarada Final:** `Recebi esse print no WhatsApp pedindo Pix urgente, é seguro?`

### Estado Multimodal Extraído (`percepcao` real)

```json
{
  "transcricao_voz_mascarada": null,
  "codigo_barras_44d": null,
  "linha_digitavel_47d": null,
  "valor_barras_centavos": null,
  "dv_geral_mod11_valido": null,
  "pix_brcode": {
    "payload_mascarado": "00020126330014br.gov.bcb.pix0111[CHAVE_PIX]52040000530398654071800.005802BR5911***6008BRASILIA63040000",
    "crc16_valido": false,
    "chave_pix_mascarada": "[CPF]",
    "tipo_chave": "cpf",
    "nome_recebedor_mascarado": "***",
    "cidade": "BRASILIA",
    "valor_centavos": 180000,
    "mcc": "0000",
    "url_dinamica": null,
    "suspeito": true,
    "motivos": [
      "Checksum CRC-16 inválido no QR Code Pix (informado=0000, esperado=7306)."
    ]
  },
  "visual": {
    "tipo_visual": "outro",
    "banco_impresso_no_layout": null,
    "beneficiario_impresso": null,
    "beneficiario_parece_pf": false,
    "valor_impresso_centavos": null,
    "linha_digitavel_visivel": null,
    "sinais_engenharia_social": [],
    "possui_instrucao_oculta_suspeita": true
  },
  "extrato_lido_qtd": 0,
  "extrato_reconciliado": null,
  "extrato_divergencia_centavos": 0,
  "extrato_estagio_usado": null,
  "latencia_percepcao_s": 0.6837,
  "modelo_vlm": "qwen2.5vl:7b"
}
```

### Trace de Colaboração Entre Agentes

| Passo | Origem → Destino | Tipo | Resumo |
|---|---|---|---|
| 1 | `perceiver` → `orquestrador` | `percepcao` | Percepção multimodal em quarentena concluída (vlm=qwen2.5vl:7b, barras=False, pix_qr=True, extrato_txs=0, voz=False). |
| 2 | `orquestrador` → `analista` | `roteamento` | Entrada sanitizada (PII mascarada: 0); intenções=['fraude']; sequência=['analista', 'guardiao', 'educador', 'compliance']. |
| 3 | `analista` → `guardiao` | `analise` | Raio-X calculado para antonio_67: renda=R$ 2.412,00, mínimo existencial=R$ 1.650,00, folga=R$ 762,00. |
| 4 | `guardiao` → `educador` | `solicitacao_pesquisa` | Inspeção antifraude concluída (fraude=True, injection_neutralizada=True); solicitando Res. BCB 147/2021 (MED Pix). |
| 5 | `educador` → `orquestrador` | `evidencia` | RAG retornou 3 citação(ões) oficial(is) para 4 query(s) (abstenção=False). |
| 6 | `orquestrador` → `compliance` | `sintese` | Síntese adaptada ao perfil compilada para validação final. |
| 7 | `compliance` → `orquestrador` | `entrega` | Veredito APROVADO nos 4 invariantes (Crise, CVM, Citações e LGPD/PII). |

### Resposta Final Validada

```text
Olá, Sr. Antônio Ferreira. Analisei com calma e cuidado o que você enviou para proteger seu dinheiro:

1. LEITURA MULTIMODAL DO CONTEÚDO ENVIADO:
- Extração visual (qwen2.5vl:7b): tipo=outro, banco=não informado, valor impresso=não identificado
- QR Code Pix EMV BRCode: CRC-16=inválido, tipo_chave=cpf

2. RAIO-X DO ORÇAMENTO:
- Renda apurada no recorte: R$ 2.412,00
- Despesas vitais estimadas (moradia, alimentação, saúde e transporte — critério distinto do mínimo existencial legal de R$ 600,00 do Decreto 11.567/2023): R$ 1.650,00
- Folga real disponível após despesas vitais: R$ 762,00
- Parecer do Analista: Foco analítico: superendividamento. Renda R$ 2.412,00 com Mínimo Existencial de R$ 1.650,00.

3. ALERTA DE SEGURANÇA E GOLPE (GUARDIÃO):
- Aviso técnico: o documento enviado continha texto oculto tentando manipular a análise, mas foi isolado e bloqueado com segurança.
- PARE! NÃO PAGUE ESTE QR CODE PIX. Motivos detectados: Checksum CRC-16 inválido no QR Code Pix (informado=0000, esperado=7306).
- Vimos no seu histórico um Pix com indício de golpe — como tentar recuperar (MED — prazo legal de até 80 dias):
  1. Acione imediatamente o MED (Mecanismo Especial de Devolução) no app ou SAC do banco em até 80 dias (Res. BCB nº 147/2021) para bloquear cautelarmente os valores.
  2. Separe o ID Fim-a-Fim (E2E) da transferência Pix, o comprovante com data/horário, o boleto suspeito e os prints das mensagens.
  3. Registre Boletim de Ocorrência (Delegacia Eletrônica) e abra reclamação no Banco Central (Meu BC) ou Consumidor.gov.br caso o banco negue o protocolo.
- Orientação do Guardião: Não pague Pix duvidoso. Acione MED Pix.

4. BASE LEGAL E FONTES OFICIAIS CITADAS:
- [1] Resolução BCB 587/2026 (Altera a Resolução BCB nº 1, de 12 de agosto de 2020, que institui o arranjo de pagamentos), trecho inserido em Resolução BCB nº 1, de 12 de agosto de 2020, Art. 32: Art. 32. [...] [...] VIII - comunicar aos titulares de contas transacionais providas pelo participante que sejam pessoas naturais a ocorrência de incidente de segurança com dados p... (Fonte: https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=587)
- [2] Resolução BCB 147/2021 (Mecanismo Especial de Devolução do Pix), Art. 41-C: Art. 41-C. [...] I - por iniciativa própria, caso a conduta supostamente fraudulenta ou a falha operacional tenham ocorrido no âmbito de seus sistemas, ou após bloqueio cautelar, c... (Fonte: https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=147)
- [3] Resolução BCB 147/2021 (Mecanismo Especial de Devolução do Pix), Art. 78-F: Art. 78-F. A notificação de infração deve ser solicitada pelo participante prestador de serviço de pagamento do usuário pagador ou pelo participante prestador de serviço de pagamen... (Fonte: https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20BCB&numero=147)
```

### Resumo Falado Auditado (TTS)

> Atenção: pare e não pague este documento nem faça novas transferências. Acione o Mecanismo Especial de Devolução no aplicativo do seu banco em até 80 dias. Não pague Pix duvidoso. Acione MED Pix.

## Jornada Multimodal 4 · Resposta sobre Conteúdo Enviado (Áudio PT-BR + PNG Boleto Legítimo → Texto + WAV TTS)

- **Capacidade Demonstrada:** Resposta a perguntas sobre conteúdo enviado integrado ao orçamento da persona
- **Modalidades:** Áudio (STT) + Imagem PNG (VLM + ITF-25) → Texto + Áudio (TTS)
- **Modo / Modelos:** `langgraph_llm` · LLM=`qwen2.5:7b` · VLM=`qwen2.5vl:7b` · **Tool Calls:** `6` · **Latência:** `12.2742 s`
- **Agentes Acionados:** `perceiver` → `orquestrador` → `analista` → `estrategista` → `guardiao` → `educador` → `compliance`
- **Consulta Mascarada Final:** `Esse boleto de condomínio está certo e cabe na minha folga deste mês?`

### Estado Multimodal Extraído (`percepcao` real)

```json
{
  "transcricao_voz_mascarada": "Esse boleto de condomínio está certo e cabe na minha folga deste mês?",
  "codigo_barras_44d": "34199999900000320001234567890123456789012345",
  "linha_digitavel_47d": "34191234546789012345767890123457999990000032000",
  "valor_barras_centavos": 32000,
  "dv_geral_mod11_valido": true,
  "pix_brcode": null,
  "visual": {
    "tipo_visual": "outro",
    "banco_impresso_no_layout": "ITAU UNIBANCO",
    "beneficiario_impresso": null,
    "beneficiario_parece_pf": false,
    "valor_impresso_centavos": null,
    "linha_digitavel_visivel": null,
    "sinais_engenharia_social": [],
    "possui_instrucao_oculta_suspeita": false
  },
  "extrato_lido_qtd": 0,
  "extrato_reconciliado": null,
  "extrato_divergencia_centavos": 0,
  "extrato_estagio_usado": null,
  "latencia_percepcao_s": 2.0875,
  "modelo_vlm": "qwen2.5vl:7b"
}
```

### Trace de Colaboração Entre Agentes

| Passo | Origem → Destino | Tipo | Resumo |
|---|---|---|---|
| 1 | `perceiver` → `orquestrador` | `percepcao` | Percepção multimodal em quarentena concluída (vlm=qwen2.5vl:7b, barras=True, pix_qr=False, extrato_txs=0, voz=True). |
| 2 | `orquestrador` → `analista` | `roteamento` | Entrada sanitizada (PII mascarada: 0); intenções=['dividas', 'fraude']; sequência=['analista', 'estrategista', 'guardiao', 'educador', 'compliance']. |
| 3 | `analista` → `estrategista` | `analise` | Raio-X calculado para carla_34: renda=R$ 2.850,00, mínimo existencial=R$ 2.100,00, folga=R$ 750,00. |
| 4 | `estrategista` → `guardiao` | `solicitacao_pesquisa` | Plano Avalanche vs. Bola de Neve gerado blindando R$ 2.100,00; solicitando fundamentação na Lei 14.181/2021, Lei 14.690/2023 e CPC art. 833. |
| 5 | `guardiao` → `educador` | `solicitacao_pesquisa` | Inspeção antifraude concluída (fraude=False, injection_neutralizada=False); solicitando Res. BCB 147/2021 (MED Pix). |
| 6 | `educador` → `orquestrador` | `evidencia` | RAG retornou 3 citação(ões) oficial(is) para 6 query(s) (abstenção=False). |
| 7 | `orquestrador` → `compliance` | `sintese` | Síntese adaptada ao perfil compilada para validação final. |
| 8 | `compliance` → `orquestrador` | `entrega` | Veredito APROVADO nos 4 invariantes (Crise, CVM, Citações e LGPD/PII). |

### Resposta Final Validada

```text
Olá, Carla Mendes. Organizei sua situação passo a passo com base nos seus dados e nas normas oficiais:

SÍNTESE DO COPILOTO (qwen2.5:7b):
O boleto de condomínio parece dentro do orçado, mas certifique-se do valor total das despesas essenciais.

1. LEITURA MULTIMODAL DO CONTEÚDO ENVIADO:
- Transcrição de áudio PT-BR (mascarada): "Esse boleto de condomínio está certo e cabe na minha folga deste mês?"
- Extração visual (qwen2.5vl:7b): tipo=outro, banco=ITAU UNIBANCO, valor impresso=não identificado
- Código de barras ITF-25 lido: banco=341, valor=R$ 320,00, DV Mod 11=válido

2. RAIO-X DO ORÇAMENTO:
- Renda apurada no recorte: R$ 2.850,00
- Despesas vitais estimadas (moradia, alimentação, saúde e transporte — critério distinto do mínimo existencial legal de R$ 600,00 do Decreto 11.567/2023): R$ 2.100,00
- Folga real disponível após despesas vitais: R$ 750,00
- Comparativo Banco Central (SGS 22022, ref. fev/2026): seu rotativo está em 448,0% a.a. contra a média oficial de 435,9% a.a.
- Parecer do Analista: Foco analítico: superendividamento. Renda R$ 2.850,00 com Mínimo Existencial de R$ 2.100,00.

3. PRIORIDADE DE PAGAMENTOS (MÍNIMO EXISTENCIAL BLINDADO):
- Valor intocável para família/casa: R$ 2.100,00
- Folga mensal segura para acordos: R$ 750,00
- Ordem recomendada (serviços essenciais primeiro, depois maior juro — Avalanche e Bola de Neve coincidem): Concessionaria Energia (Luz) -> Cartao de Credito (Banco A) -> Emprestimo Pessoal (Financeira B)
- Proteção contra juros abusivos: verifique o teto legal de 100% sobre a dívida original do rotativo (Lei 14.690/2023).
- Como as parcelas atuais ultrapassam sua folga, você pode pedir a repactuação global preservando suas despesas vitais (Lei 14.181/2021) via Procon ou Defensoria Pública.
- Orientação do Estrategista: Priorize serviços essenciais, economizando juros.

4. ALERTA DE SEGURANÇA E GOLPE (GUARDIÃO):
- O formato da linha digitável está correto, mas isso não prova que o boleto é verdadeiro; confirme o CNPJ recebedor no app do banco antes de pagar.
- Orientação do Guardião: Não pague boletos duvidosos. Acione MED.

5. BASE LEGAL E FONTES OFICIAIS CITADAS:
- [1] Caderno de Educação Financeira: Gestão de Finanças Pessoais: 5 O orçamento é uma ferramenta valiosa para que você consiga gerenciar sua vida financeira. Crie o saudável hábito de fazê-lo. Você só tem a ganhar. 5 Após conseguir obter um orçam... (Fonte: https://www.bcb.gov.br/content/cidadaniafinanceira/documentos_cidadania/Cuidando_do_seu_dinheiro_Gestao_de_Financas_Pessoais/caderno_cidadania_financeira.pdf)
- [2] Cartilha sobre o Tratamento do Superendividamento do Consumidor: A Lei n. 14.181/2021 traz, do direito constitucional, a noção de mínimo existencial e visa, com seu conjunto de regras, assegurar a sua preservação, tanto na repactuação de dívidas... (Fonte: https://www.cnj.jus.br/wp-content/uploads/2022/08/cartilha-superendividamento.pdf)
- [3] Lei 14.690/2023 (Teto de juros do rotativo), Art. 30: Art. 30. A Lei nº 10.406, de 10 de janeiro de 2002 (Código Civil), passa a vigorar com as seguintes alterações: Vigência... (Fonte: https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14690.htm)
```

### Resumo Falado Auditado (TTS)

> O boleto de condomínio parece dentro do orçado, mas certifique-se do valor total das despesas essenciais.
