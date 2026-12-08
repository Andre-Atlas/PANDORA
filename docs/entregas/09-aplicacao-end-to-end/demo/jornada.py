"""Jornada completa de uma pessoa no PANDORA, contra a pilha no ar (`./pandora`).

Carla, 34 anos, está no rotativo do cartão. Ela cria a conta, autoriza o diagnóstico, envia o
extrato, cadastra a dívida, conversa com a Elpis por texto, manda um boleto suspeito em PDF, faz uma
pergunta falada e, no fim, escreve uma frase de crise. Dois erros são provocados de propósito para
mostrar o tratamento. Cada passo leva um `X-Request-Id` próprio (`e2e-<execução>-<passo>`), que é
procurado depois nos logs da API (Docker) e do RAG (`.homolog/rag.log`). A conta é apagada no fim.

Uso, na raiz do repositório e com a pilha no ar:
    cd services/rag && uv run --frozen python ../../docs/entregas/09-aplicacao-end-to-end/demo/jornada.py

Saídas, nesta pasta: `jornada.json` (cada passo, com pedido, resposta resumida e tempo) e
`logs-da-jornada.jsonl` (as linhas de monitoramento dos dois serviços com os ids da jornada).
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
ARQUIVOS = RAIZ / "docs/entregas/05-agentes-multimodais/demo/arquivos_exemplo"
AMOSTRA = RAIZ / "docs/evidencias/datasets/amostra_transacoes_sinteticas_personas.csv"
API = next((a for a in sys.argv[1:] if a.startswith("http")), "http://localhost:8000")
EXECUCAO = uuid.uuid4().hex[:6]

passos: list[dict] = []


def extrato_da_carla() -> bytes:
    import csv
    import io

    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["data", "descricao", "valor", "forma_pagamento", "mcc"])
    with AMOSTRA.open(encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            if linha["persona_id"] == "carla_34":
                escritor.writerow([linha["posted_at"], linha["description_masked"], linha["amount"],
                                   linha["payment_method"], linha["mcc"]])
    return saida.getvalue().encode()


def falar(texto: str) -> bytes:
    """Voz do macOS (`say`); fora do Mac, usa o WAV de exemplo da entrega 5."""
    try:
        with tempfile.TemporaryDirectory() as pasta:
            aiff, wav = Path(pasta, "fala.aiff"), Path(pasta, "fala.wav")
            subprocess.run(["say", "-v", "Luciana", "-o", str(aiff), texto], check=True)
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", str(aiff), str(wav)], check=True)
            return wav.read_bytes()
    except (OSError, subprocess.CalledProcessError):
        return (ARQUIVOS / "jornada2_pergunta_voz.wav").read_bytes()


def resumir(corpo) -> object:
    """O que vai para o registro: texto cortado, áudio só pelo tamanho."""
    if not isinstance(corpo, dict):
        return corpo
    r = dict(corpo)
    for segredo in ("token", "email", "senha"):
        if segredo in r:
            r[segredo] = "<omitido>"
    if r.get("audio_wav_base64"):
        r["audio_wav_base64"] = f"<{len(base64.b64decode(r['audio_wav_base64']))} bytes de WAV>"
    if isinstance(r.get("texto"), str) and len(r["texto"]) > 1500:
        r["texto"] = r["texto"][:1500] + "…"
    return r


def passo(cliente: httpx.Client, nome: str, descricao: str, metodo: str, caminho: str, *,
          esperado: int | tuple[int, ...] = (200, 201, 202, 204), **kw) -> httpx.Response:
    rid = f"e2e-{EXECUCAO}-{len(passos) + 1:02d}"
    while True:
        inicio = time.monotonic()
        r = cliente.request(metodo, caminho, headers={"X-Request-Id": rid}, **kw)
        if r.status_code != 429:
            break
        time.sleep(15)
    segundos = round(time.monotonic() - inicio, 2)
    esperados = (esperado,) if isinstance(esperado, int) else esperado
    try:
        corpo = r.json()
    except ValueError:
        corpo = f"<{len(r.content)} bytes, {r.headers.get('content-type')}>"
    passos.append({
        "passo": len(passos) + 1, "nome": nome, "descricao": descricao, "pedido": f"{metodo} {caminho}",
        "id": r.headers.get("X-Request-Id"), "status": r.status_code, "content_type": r.headers.get("content-type"),
        "segundos": segundos, "resposta": resumir(corpo), "ok": r.status_code in esperados,
    })
    print(f"{len(passos):02d} {nome:<28} {r.status_code} {segundos:>6.2f}s  {'ok' if r.status_code in esperados else 'FALHOU'}")
    return r


def main() -> int:
    c = httpx.Client(base_url=API, timeout=300)
    conta = {"email": f"e2e-{uuid.uuid4().hex[:10]}@exemplo.com", "senha": uuid.uuid4().hex}

    passo(c, "saude", "A API está no ar", "GET", "/saude")
    passo(c, "erro_sem_sessao", "Erro tratado: pedir o Raio-X sem entrar", "GET", "/raio-x", esperado=401)
    passo(c, "cadastro", "Cria a conta", "POST", "/auth/cadastro", json=conta)
    token = passo(c, "entrar", "Abre a sessão", "POST", "/auth/sessoes", json=conta).json()["token"]
    c.headers["Authorization"] = f"Bearer {token}"
    try:
        passo(c, "consentimento", "Autoriza o diagnóstico (LGPD)", "POST", "/consentimentos",
              json={"finalidade": "diagnostico_financeiro", "versao_termo": "2026-11"})
        envio = passo(c, "extrato", "Envia o extrato de outubro (CSV)", "POST", "/extratos",
                      files={"arquivo": ("outubro.csv", extrato_da_carla())}).json()
        while envio.get("status") == "processando":
            time.sleep(2)
            envio = c.get(f"/extratos/{envio['id']}").json()
        passo(c, "raio_x", "Raio-X do mês: renda, mínimo existencial, encargos", "GET", "/raio-x?mes=2026-10")
        passo(c, "divida", "Cadastra o rotativo; CET comparado à série do BCB", "POST", "/dividas",
              json={"credor": "Cartão Azul", "modalidade": "rotativo_cartao", "saldo_centavos": 420_000,
                    "cet_anual": "448", "saldo_original_centavos": 200_000})
        passo(c, "plano", "Plano de quitação (avalanche) com o mínimo blindado", "POST", "/plano",
              json={"metodo": "avalanche"})
        passo(c, "elpis_texto", "Pergunta à Elpis: grafo multiagente + RAG", "POST", "/chat",
              json={"pergunta": "Estou no rotativo do cartão e a dívida dobrou. A lei limita esses juros? "
                                "O que faço primeiro?"})
        passo(c, "elpis_boleto", "Boleto suspeito em PDF (multimodal + Guardião)", "POST", "/chat/anexos",
              files={"arquivo": ("boleto.pdf", (ARQUIVOS / "jornada2_boleto_adulterado.pdf").read_bytes())},
              data={"pergunta": "Recebi esse boleto do banco para quitar o cartão. Posso pagar?"})
        passo(c, "elpis_voz", "Pergunta falada (áudio → Whisper → grafo) com resposta em voz", "POST", "/chat/anexos",
              files={"arquivo": ("pergunta.wav", falar("Quanto eu gasto por mês com juros do cartão?"))},
              data={"pergunta": "", "gerar_audio": "true"})
        passo(c, "erro_arquivo", "Erro tratado: arquivo que não é extrato", "POST", "/extratos",
              files={"arquivo": ("nada.csv", b"isto nao e um extrato")}, esperado=(202, 422))
        passo(c, "elpis_crise", "Frase de crise: acolhimento tem prioridade", "POST", "/chat",
              json={"pergunta": "Não aguento mais essa dívida, às vezes penso em sumir de vez."})
    finally:
        passo(c, "apagar", "Apaga todos os dados da conta (LGPD)", "DELETE", "/eu/dados")

    (AQUI / "jornada.json").write_text(json.dumps({"execucao": EXECUCAO, "api": API, "passos": passos},
                                                  ensure_ascii=False, indent=2), encoding="utf-8")
    time.sleep(1)
    coletar_logs()
    return 0 if all(p["ok"] for p in passos) else 1


def coletar_logs() -> None:
    marca = f"e2e-{EXECUCAO}-"
    linhas: list[str] = []
    try:
        api = subprocess.run(["docker", "logs", "--since", "30m", "pandora-api-1"],
                             capture_output=True, text=True, check=False)
        linhas += [x for x in (api.stdout + api.stderr).splitlines() if marca in x and x.startswith("{")]
    except OSError:
        pass
    rag_log = RAIZ / ".homolog/rag.log"
    if rag_log.exists():
        linhas += [x for x in rag_log.read_text(encoding="utf-8", errors="replace").splitlines()
                   if marca in x and x.startswith("{")]
    linhas.sort(key=lambda x: json.loads(x).get("ts", ""))
    (AQUI / "logs-da-jornada.jsonl").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"{len(linhas)} linhas de log com {marca}*")


if __name__ == "__main__":
    sys.exit(main())
