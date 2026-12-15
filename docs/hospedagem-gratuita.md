# Hospedagem gratuita: Vercel + Render + Neon, com a Elpis no seu computador

```
navegador → Vercel (web) → Render (API) → Neon (Postgres)
                              └── Tailscale (userspace) → seu PC: RAG/Elpis na porta 8010, com token
```

A API usa token Bearer (não cookie), então o front e a API podem ficar em domínios diferentes: basta o CORS.

## Antes de tudo
- Comece com **dados de teste**. Colocar extratos reais num banco hospedado é uma decisão separada.
- Os limites dos planos gratuitos mudam: confira em render.com/docs/free e neon.com/docs/introduction/free-plan.

## 1. Banco (Neon)
1. Crie um projeto no Neon e copie a string de conexão (use `sslmode=require`).
2. Aponte `PANDORA_DB_URL` para ela. O banco dorme após 5 min parado: a primeira consulta depois disso é lenta.

## 2. Elpis no seu PC (Tailscale)
1. Tailscale instalado no PC e entrar na conta.
2. `scripts/rag-tailscale.sh subir` (cria `~/.pandora/rag-token` na primeira vez).
3. `scripts/rag-tailscale.sh token` mostra `PANDORA_RAG_URL` e `PANDORA_RAG_TOKEN` para o Render.
4. No painel do Tailscale, crie uma chave (Settings → Keys) **reutilizável, temporária e pré-autorizada** e restrinja, nas regras de acesso, o que esse dispositivo alcança à porta 8010 do PC.

## Sem o PC: modo de consulta
Com o PC desligado (ou o Tailscale/Ollama fora), a conversa não some: a API procura no acervo copiado para o
Neon e mostra os trechos oficiais, avisando que não há texto gerado. Foto, áudio e conferência de documento
continuam precisando do PC.

Copie o acervo (uma vez, e de novo quando o corpus mudar), com o banco do RAG local no ar:

```bash
cd apps/api && PANDORA_DB_URL='<string de conexão do Neon>' uv run python ../../scripts/exportar_acervo.py
```

## 3. API (Render)
O build do Render não treina o classificador: ele baixa o arquivo do release `modelo-classificador`, publicado pelo workflow **Modelo do classificador** (roda sozinho quando `services/ml` muda na develop, ou pela aba Actions). Rode o workflow uma vez antes do primeiro deploy.

1. New → Blueprint, apontando para este repositório (usa `render.yaml`) e a branch `develop`.
2. Preencha as variáveis marcadas no painel: `PANDORA_DB_URL`, `PANDORA_ORIGENS_CORS`, `PANDORA_RAG_URL`, `PANDORA_RAG_TOKEN`, `TS_AUTHKEY`, `PANDORA_CHAVE_CREDENCIAIS`.
3. O plano gratuito dorme após 15 min sem tráfego e tem 512 MB de memória (a API usa cerca de 280 MB). Um agendamento no GitHub Actions chamando `/saude` mantém a API acordada.
4. Se o Tailscale não conectar, a API sobe sem a Elpis e a conversa fica em modo de consulta.

## 4. Front (Vercel)
1. Importe o repositório, com **Root Directory** `apps/web`.
2. Variável `NEXT_PUBLIC_PANDORA_API_URL` com a URL pública do Render.
3. Coloque o endereço da Vercel em `PANDORA_ORIGENS_CORS` no Render.
4. O plano Hobby é só para uso pessoal e não comercial.

## Verificação
Login, importar um extrato de teste, Raio-X, conversa com a Elpis (em fluxo) e o aviso com o PC desligado.
