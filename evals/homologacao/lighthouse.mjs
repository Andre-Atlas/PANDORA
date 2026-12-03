/**
 * Nota de acessibilidade do Lighthouse nas telas do app (meta: 90 ou mais), com uma conta
 * de teste conectada e um extrato sintético. A conta é apagada ao final.
 *
 * Uso, com o ambiente no ar, na raiz do repositório:
 *   npx -y -p node@24 -c 'node evals/homologacao/lighthouse.mjs'
 */
import { execFile } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { randomUUID } from "node:crypto";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const requerer = createRequire(path.join(AQUI, "../../apps/web/package.json"));
const { chromium } = requerer("@playwright/test");
const VERSAO = "13.6.0";
const WEB = process.env.PANDORA_WEB_URL ?? "http://localhost:3000";
const API = process.env.PANDORA_API_URL ?? "http://localhost:8000";
const PORTA = 9333;
const TELAS = [
  "/", "/comecar", "/entrar", "/inicio", "/inicio/metas", "/inicio/conta", "/dividas", "/elpis",
  "/trilha", "/guardiao", "/guardiao/autoexclusao", "/guardiao/verificacao",
];
const rodar = promisify(execFile);
// Sem isto, o `npx` de dentro herda o `-c` do `npx` de fora e não roda.
const AMBIENTE = Object.fromEntries(Object.entries(process.env).filter(([nome]) => !nome.startsWith("npm_config_")));

async function pedir(caminho, opcoes) {
  const r = await fetch(`${API}${caminho}`, opcoes);
  if (!r.ok) throw new Error(`${caminho}: ${r.status}`);
  return r.status === 204 ? null : r.json();
}

const json = (corpo, extra = {}) => ({
  method: "POST",
  headers: { "content-type": "application/json", ...extra },
  body: JSON.stringify(corpo),
});

const conta = { email: `lighthouse-${randomUUID().slice(0, 10)}@exemplo.com`, senha: randomUUID() };
await pedir("/auth/cadastro", json(conta));
const sessao = await pedir("/auth/sessoes", json(conta));
const auth = { authorization: `Bearer ${sessao.token}` };
const pasta = mkdtempSync(path.join(tmpdir(), "pandora-lighthouse-"));
let navegador;
const telas = [];
try {
  await pedir("/consentimentos", json({ finalidade: "diagnostico_financeiro", versao_termo: "2026-11" }, auth));
  const hoje = new Date();
  const linhas = ["data;descricao;valor;forma_pagamento"];
  for (let atras = 1; atras <= 3; atras++) {
    const mes = new Date(hoje.getFullYear(), hoje.getMonth() - atras, 1).toISOString().slice(0, 7);
    linhas.push(`${mes}-05;SALARIO EMPRESA;2850.00;PIX`, `${mes}-06;ALUGUEL;-900.00;PIX`);
    linhas.push(`${mes}-10;SUPERMERCADO;-493.60;DEBIT_CARD`, `${mes}-15;PIX ENVIADO BET.BR;-180.00;PIX`);
  }
  const envio = new FormData();
  envio.append("arquivo", new Blob([linhas.join("\n")]), "extrato.csv");
  await pedir("/extratos", { method: "POST", headers: auth, body: envio });
  await pedir("/dividas", json({ credor: "Cartão de Teste", modalidade: "rotativo_cartao", saldo_centavos: 420000, cet_anual: "448" }, auth));

  navegador = await chromium.launchPersistentContext(pasta, { args: [`--remote-debugging-port=${PORTA}`] });
  const dadosSessao = { token: sessao.token, expira_em: sessao.expira_em };
  const origemWeb = new URL(WEB).origin;
  await navegador.addInitScript(({ s, origem }) => {
    if (window.location.origin !== origem) return;
    localStorage.setItem("pandora-sessao", JSON.stringify(s));
    sessionStorage.setItem("pandora-abertura-vista", "1");
  }, { s: dadosSessao, origem: origemWeb });
  const pagina = await navegador.newPage();
  await pagina.goto(WEB);

  for (const tela of TELAS) {
    const saida = path.join(pasta, "relatorio.json");
    await rodar(
      "npx",
      ["-y", `lighthouse@${VERSAO}`, `${WEB}${tela}`, `--port=${PORTA}`, "--disable-storage-reset",
        "--only-categories=accessibility", "--output=json", `--output-path=${saida}`, "--quiet"],
      { timeout: 180_000, env: AMBIENTE },
    );
    const r = JSON.parse(readFileSync(saida, "utf8"));
    if (r.runtimeError) {
      throw new Error(`Lighthouse falhou em ${tela}: ${r.runtimeError.code ?? ""} ${r.runtimeError.message ?? ""}`.trim());
    }
    if (!r.finalDisplayedUrl || typeof r.categories?.accessibility?.score !== "number") {
      throw new Error(`Relatório inválido do Lighthouse em ${tela}.`);
    }
    const abertaEm = new URL(r.finalDisplayedUrl).pathname;
    if (abertaEm !== tela) {
      throw new Error(`Tela ${tela} redirecionou para ${abertaEm}; medição abortada.`);
    }
    const falhas = Object.values(r.audits)
      .filter((a) => a.score !== null && a.score < 1 && a.scoreDisplayMode !== "informative")
      .map((a) => ({ id: a.id, titulo: a.title, elementos: a.details?.items?.length ?? 0 }));
    const nota = Math.round(r.categories.accessibility.score * 100);
    telas.push({ tela, aberta_em: abertaEm, nota, falhas });
    console.log(tela, nota, falhas.map((f) => f.id).join(" "));
  }
} finally {
  try {
    await navegador?.close();
  } catch (erro) {
    console.error("Falha ao fechar navegador:", erro);
  }
  try {
    await pedir("/eu/dados", { method: "DELETE", headers: auth });
  } catch (erro) {
    console.error("Falha ao apagar conta de teste:", erro);
  }
  try {
    rmSync(pasta, { recursive: true, force: true });
  } catch (erro) {
    console.error("Falha ao remover pasta temporária:", erro);
  }
}
const resultado = {
  executado_em: new Date().toISOString(),
  lighthouse: VERSAO,
  meta: 90,
  menor_nota: Math.min(...telas.map((t) => t.nota)),
  telas,
};
writeFileSync(path.join(AQUI, "resultado_lighthouse.json"), `${JSON.stringify(resultado, null, 2)}\n`);
console.log("menor nota:", resultado.menor_nota);
