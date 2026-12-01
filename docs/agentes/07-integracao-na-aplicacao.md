# Os agentes dentro da aplicação

Desde a homologação, o grafo multiagente atende o app: `POST /chat`, `POST /chat/anexos` e `POST /verificacoes` da API chamam `POST /agente` no serviço do RAG (`:8010`).

```mermaid
sequenceDiagram
    participant W as Web
    participant A as API (:8000)
    participant S as Serviço RAG (:8010)
    participant M as Ollama (host)

    W->>A: pergunta (com anexo, se houver) + token
    A->>A: crise? responde na hora, sem chamar o modelo
    A->>A: contexto da pessoa (motores, só com consentimento)
    A->>S: POST /agente (mensagem, contexto, anexo)
    S->>M: visão (foto ou print), em quarentena
    S->>S: grafo: agentes repetem os números do contexto
    S->>M: resposta sobre as fontes, com citação
    S-->>A: texto, citações, veredito, transcrição
    A->>A: crise na transcrição? troca pelo acolhimento
    A-->>W: resposta
```

## Quem calcula o quê

| Parte da resposta | De onde vem |
|---|---|
| Renda, Mínimo Existencial, folga, plano, apostas | Motores da API (`apps/api`, `dominio/`). O grafo só repete (RNF03) |
| Taxas do Banco Central | SGS ao vivo, lido pela API e enviado com a data de cada série |
| Leis e regras, com `[n]` | Busca no acervo e um modelo local (o mesmo caminho de `POST /responder`, com a consulta monitorada quando ligada) |
| Boleto, Pix, CNPJ | Código determinístico no RAG |
| Foto ou print | Modelo de visão, sem ferramentas, só como dado |
| Áudio | faster-whisper local |

O serviço do RAG não consulta dados de ninguém: sem contexto, não há número na resposta, e ele diz o que falta. Os perfis sintéticos (`agents/sinteticos.py`) existem só para a linha de comando, a demonstração e as avaliações.

Os números da pessoa (Raio-X, plano e retrato das apostas) só entram quando ela pergunta sobre a própria situação, como "como pago minhas dívidas?" ou "quanto sobra no mês?", ou quando anexa um extrato. Pergunta sobre uma lei, conferência de documento, recusa de investimento e assunto fora do acervo respondem só ao que foi perguntado.

## Golpe em foto ou print

O modelo de visão transcreve o texto e identifica o tipo de documento; quem decide se há sinal de golpe são regras (`sinais_de_golpe`, em `agents/perceiver.py`) aplicadas à transcrição. Um sinal forte basta (número novo, pedido para não ligar, conta bloqueada, "conta segura", pedido de senha ou código, taxa para agir na hora). Pressa, pedido de dinheiro, link e "não posso atender" aparecem em conversa comum e só valem em dupla. A transcrição não é guardada nem segue para o modelo de texto.

## Contrato

Entrada de `POST /agente`: `mensagem`, `contexto` (opcional), `anexos` (até 2), `linha_digitavel`, `qrcode_pix`, `gerar_audio`, `k`. Ao menos um entre mensagem, anexo, linha ou código Pix.

Saída: `texto`, `abstencao`, `citacoes`, `modelo`, `latencia_s`, `origem_resposta`, `aviso`, `crise`, `bloqueio_cvm`, `agentes`, `transcricao`, `resumo_falado`, `audio_wav_base64` e `verificacao` (quando veio um documento).

O formato do contexto é o `ContextoPessoa` de `agents/models.py`. O arquivo `services/rag/tests/fixtures/contexto_api.json` é conferido por um teste de cada lado: se a API mudar o que envia, o teste dela acusa; se o RAG deixar de entender um campo, o dele acusa.

## Regras ou modelo nos agentes

Por padrão (`PANDORA_LLM_AGENTES` vazio), os agentes escolhem as ferramentas por regras e só a resposta sobre as fontes usa modelo de texto. Com `PANDORA_LLM_AGENTES=qwen25-7b`, cada agente passa a decidir por *tool calling*, como nas entregas 4 e 5, ao custo de várias chamadas por pergunta.

`PANDORA_VLM` troca o modelo de visão (padrão `qwen2.5vl:7b`).

## Quando o modelo não é chamado

Crise, pedido de recomendação de investimento (recusa educativa, CVM) e análise de documento têm resposta determinística. Uma resposta do modelo sem citação válida não é entregue: vira abstenção.

Pergunta que a conta da própria pessoa responde sozinha ("quanto sobra no meu mês?", "quanto eu gastei?", "como estou?") recebe só os números calculados pela API, sem consultar o acervo. Se a pergunta também pedir uma regra ou um caminho ("como pago?", "o que diz a lei?"), o acervo volta a ser consultado.

Perguntas sobre bloqueio ou penhora de salário, aposentadoria ou da casa própria recebem um texto revisado (`generate/revisadas.py`), em `/agente` e em `/responder`. Na homologação, o modelo de 14B concluiu errado sobre o tema mesmo com o art. 833 do CPC entre as fontes. O texto do salário cita a regra, as duas exceções do § 2º e uma decisão julgada sob o código anterior; o da casa cita os arts. 1º e 3º da Lei 8.009/1990. Sem os trechos da lei no acervo, o serviço se abstém. Se a pergunta citar uma súmula, um tema ou um enunciado numerado, o texto fixo não responde: fora do acervo há recusa; no acervo, a pergunta segue para a busca.

Quando a pergunta é sobre renovar um empréstimo, a resposta aponta o simulador da tela Dívidas, que faz a conta em reais na API (`POST /dividas/{id}/renovacao`).

Pedido de garantia sobre o próprio caso ("vocês garantem que meu nome sai?") recebe um texto fixo. Pergunta que cita lei, resolução, súmula ou tema pelo número, ausente das fontes, recebe a recusa padrão (`generate/normas.py`).

## Repetição e preparo

A resposta com fonte do acervo fica em memória por até 6 horas e é repetida quando chega a mesma pergunta, com as mesmas palavras. Não entram recusa, consulta à web, pergunta com dado pessoal nem pergunta acompanhada de contexto. Reindexar ou reiniciar esvazia o cache.

`POST /preparar` recebe o que a pessoa digitou, busca os trechos e, se o modelo de texto já estiver na memória, deixa o começo do prompt processado. Se o serviço estiver respondendo alguém, o pedido é descartado.

## Crise, investimento e golpe contado por texto

A crise é reconhecida por expressões, primeiro na API (sem chamar o modelo) e de novo no RAG; o pedido de escolha de investimento, no RAG. Regras assim cobrem formulações conhecidas: na homologação, um conjunto de 20 frases novas teve só 9 reconhecidas antes de as regras serem ampliadas (ver o [relatório](../entregas/06-homologacao/README.md)). Desde a onda B, classificadores treinados em exemplos (`agents/exemplos.yaml`) somam às regras no RAG; em frases novas, a crise passou de 8 para 19 de 20 reconhecidas, com 6 alarmes falsos em 20 ([medições](../entregas/07-escopo-completo/README.md#onda-b-latência-e-classificadores)). Quem conta que já pagou um golpista recebe o roteiro do MED, com o prazo de 80 dias e o boletim de ocorrência.

## Privacidade

A API não envia transações, e-mail nem identificadores da conta. Anexos ficam num diretório temporário durante o pedido e são apagados ao final. O serviço não registra o conteúdo de pedidos; em caso de erro, o log tem só o tipo.

## Limites conhecidos

- Cada pergunta é independente: não há memória da conversa.
- Um relato de crise ou um pedido de recomendação escrito de um jeito que as regras não preveem passa sem o tratamento próprio; um classificador (#64) segue pendente.
- Pergunta longa, com vários assuntos na mesma frase, pode terminar em abstenção.
- A resposta falada depende do comando `say` (macOS) na máquina do RAG.
- Foto HEIC não é aceita.
- As regras de golpe cobrem as formulações conhecidas; uma mensagem redigida de outro jeito pode não ser apontada, e por isso o veredito sem indícios nunca é apresentado como aval.
- O serviço atende uma pergunta por vez; chamadas simultâneas esperam na fila.
