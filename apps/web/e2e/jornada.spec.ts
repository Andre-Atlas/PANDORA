import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { ARQUIVOS } from "../playwright.config";
import { emailDeTeste, extratoSintetico, SENHA_DE_TESTE } from "./dados";
import { microfoneDeArquivo } from "./microfone";

/**
 * O caminho de uma pessoa pelo app inteiro, com uma conta nova:
 * cadastro → consentimento → extrato → Raio-X → dívidas → plano → metas →
 * Guardião → verificação → Elpis (texto, anexo e voz) → crise → conta.
 */
test.describe.configure({ mode: "serial" });

let page: Page;
const latencias: { caso: string; tipo: "texto" | "multimodal"; segundos: number }[] = [];

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage();
  await microfoneDeArquivo(page, `${ARQUIVOS}/jornada2_pergunta_voz.wav`);
});

test.afterAll(async () => {
  mkdirSync("e2e-resultados", { recursive: true });
  writeFileSync("e2e-resultados/latencias.json", `${JSON.stringify(latencias, null, 2)}\n`);
  await page.close();
});

const aba = (nome: string) => page.getByRole("navigation").getByRole("button", { name: nome });

const mensagens = () => page.locator(".app-mensagem").count();

/**
 * Manda algo à Elpis, mede o tempo até a resposta e a devolve. `antes` é a
 * contagem de mensagens quando a conversa não está na tela na hora do envio (modo voz).
 */
async function perguntarElpis(caso: string, tipo: "texto" | "multimodal", enviar: () => Promise<unknown>, antes?: number) {
  antes ??= await mensagens();
  const inicio = Date.now();
  await enviar();
  await expect(page.locator(".app-mensagem")).toHaveCount(antes + 2);
  await expect(page.getByText("Consultando as fontes oficiais…")).toHaveCount(0, { timeout: 180_000 });
  latencias.push({ caso, tipo, segundos: Math.round((Date.now() - inicio) / 100) / 10 });
  const resposta = page.locator(".app-mensagem").last();
  await expect(resposta.getByRole("button", { name: "Tentar de novo" })).toHaveCount(0);
  return resposta;
}

test("abertura, consentimento e conta nova", async () => {
  await page.goto("/");
  await page.getByRole("link", { name: "Começar" }).first().click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page.getByRole("button", { name: "Abrir minha caixa" })).toBeDisabled();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Abrir minha caixa" }).click();
  await page.getByLabel("E-mail").fill(emailDeTeste());
  await page.getByLabel("Senha").fill(SENHA_DE_TESTE);
  await page.getByRole("button", { name: "Criar e entrar" }).click();
  await expect(page).toHaveURL(/\/inicio$/);
  await expect(page.getByRole("heading", { name: "Envie um extrato ou fatura" })).toBeVisible();
});

test("envio do extrato, Raio-X, correção de categoria e score", async () => {
  await page.getByLabel("Extrato ou fatura").setInputFiles({
    name: "extrato-e2e.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(extratoSintetico()),
  });
  await expect(page.getByText(/extrato-e2e\.csv: 45 transações lidas/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Renda de R\$\s2\.850,00/ })).toBeVisible();
  const categoria = page.getByRole("combobox").first();
  const anterior = await categoria.inputValue();
  const corrigida = page.waitForResponse((r) => r.url().includes("/categoria") && r.request().method() === "PATCH");
  await categoria.selectOption("LAZER");
  expect((await corrigida).ok()).toBe(true);
  expect(anterior).not.toBe("LAZER");
  await expect(page.getByText(/\d+ de 100/).first()).toBeVisible();
});

test("a tela do banco abre com a chave da API", async () => {
  // O aceite dos termos e o login de teste são da pessoa, na tela da Pluggy.
  await page.getByRole("button", { name: "Conectar um banco" }).click();
  // O endereço vem do próprio quadro: a biblioteca não o grava no atributo `src`.
  const telaDoBanco = () => page.frames().find((quadro) => new URL(quadro.url(), "http://vazio").host.endsWith("pluggy.ai"));
  await expect.poll(() => Boolean(telaDoBanco()), { timeout: 60_000 }).toBe(true);
  await expect(telaDoBanco()!.getByRole("button", { name: "Continuar" })).toBeVisible({ timeout: 60_000 });
  await page.reload();
});

test("dívida, plano nos dois métodos e dossiê em PDF", async () => {
  await aba("Dívidas").click();
  await page.getByRole("button", { name: "Adicionar dívida" }).click();
  await page.getByLabel("Para quem você deve").fill("Cartão de Teste");
  await page.getByLabel("Quanto falta pagar (R$)").fill("4.200,00");
  await page.getByLabel("CET ao ano (%)").fill("448");
  await page.getByRole("button", { name: /Salvar dívida/ }).click();
  await expect(page.getByRole("heading", { name: /Avalanche quita em/ })).toBeVisible();
  await expect(page.getByText(/média do Banco Central/).first()).toBeVisible();
  await page.getByRole("radio", { name: "Bola de Neve" }).click();
  await expect(page.getByRole("heading", { name: /Bola de Neve quita em/ })).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: /Gerar dossiê em PDF/ }).click();
  const arquivo = await (await download).path();
  expect(readFileSync(arquivo).subarray(0, 5).toString()).toBe("%PDF-");
});

test("previsão, meta, simulação com o Banco Central e perfil", async () => {
  await aba("Início").click();
  await page.getByRole("button", { name: /Metas e previsão/ }).click();
  await expect(page.getByText(/Chance estimada de o saldo ficar negativo/)).toBeVisible();
  await page.getByRole("radio", { name: "90 dias" }).click();
  await expect(page.getByText(/Chance estimada de o saldo ficar negativo/)).toBeVisible();

  await page.getByLabel("Nome da meta").fill("Reserva de teste");
  await page.getByLabel("Quanto quer juntar (R$)").fill("1.000,00");
  await page.getByRole("button", { name: /Criar meta/ }).click();
  await expect(page.getByText("Reserva de teste", { exact: true })).toBeVisible();

  await page.getByLabel("Aporte por mês (R$)").fill("500");
  await page.getByRole("button", { name: /Comparar com as séries/ }).click();
  await expect(page.getByRole("region", { name: "Resultado da simulação" })).toContainText("Poupança", { timeout: 60_000 });

  await page.getByRole("button", { name: "Responder", exact: true }).click();
  for (const pergunta of await page.getByRole("form", { name: "Questionário de perfil" }).getByRole("group").all()) {
    await pergunta.getByRole("radio").first().check();
  }
  await page.getByRole("button", { name: /Ver meu perfil/ }).click();
  await expect(page.getByText(/Respondido em/)).toBeVisible();
});

test("retrato das apostas e trava com espera para desligar", async () => {
  await aba("Guardião").click();
  await page.getByRole("radio", { name: "Apostas" }).click();
  await expect(page.getByText("Quanto saiu, descontados os prêmios")).toBeVisible();
  const pausa = page.getByRole("switch", { name: /Pausa noturna/ });
  await pausa.click();
  await expect(pausa).toHaveAttribute("aria-checked", "true");
  await pausa.click();
  await expect(page.getByText(/Desliga em/)).toBeVisible();
});

test("verificação de boleto adulterado e de print de golpe", async () => {
  await aba("Guardião").click();
  await page.getByRole("radio", { name: "Golpes" }).click();
  await page.getByRole("button", { name: /Verificar boleto, Pix ou print/ }).click();
  for (const nome of ["jornada2_boleto_adulterado.pdf", "jornada3_print_whatsapp_pix_injection.png"]) {
    await page.getByLabel("Foto, print ou PDF").setInputFiles(`${ARQUIVOS}/${nome}`);
    const inicio = Date.now();
    await page.getByRole("button", { name: /^Conferir$/ }).click();
    await expect(page.getByRole("heading", { name: "PARE!" })).toBeVisible({ timeout: 120_000 });
    latencias.push({ caso: `verificação ${nome}`, tipo: "multimodal", segundos: Math.round((Date.now() - inicio) / 100) / 10 });
    await page.getByRole("button", { name: "Conferir outro" }).click();
  }
});

test("Elpis responde com fonte e usa os números da pessoa", async () => {
  await page.goto("/elpis");
  const salario = await perguntarElpis("penhora de salário", "texto", () =>
    page.getByRole("button", { name: "Podem bloquear meu salário por dívida de cartão?" }).click(),
  );
  await expect(salario).toContainText("não podem ser penhorados");
  await expect(salario.getByRole("link", { name: /Ler no Planalto/ }).first()).toBeVisible();

  const campo = page.getByRole("textbox", { name: "Pergunte à Elpis" });
  const direito = await perguntarElpis("limite do rotativo", "texto", () =>
    page.getByRole("button", { name: "Existe limite para os juros do rotativo?" }).click(),
  );
  await expect(direito.getByRole("link").first()).toBeVisible();

  const sobra = await perguntarElpis("quanto sobra", "texto", async () => {
    await campo.fill("Quanto sobra no meu mês?");
    await campo.press("Enter");
  });
  await expect(sobra).toContainText(/Folga real disponível/);
});

test("o que está sendo digitado adianta a busca das fontes", async () => {
  const campo = page.getByRole("textbox", { name: "Pergunte à Elpis" });
  const mensagensAntes = await mensagens();
  const preparo = page.waitForResponse((r) => r.url().endsWith("/chat/preparar"));
  await campo.pressSequentially("O banco pode descontar a parcela do meu salário?", { delay: 30 });
  expect((await preparo).status()).toBe(204);
  expect(await mensagens()).toBe(mensagensAntes);
  await campo.fill("");
});

test("Elpis lê um print anexado e uma pergunta falada", async () => {
  const anexo = await perguntarElpis("print anexado", "multimodal", async () => {
    await page.getByLabel("Foto, PDF ou áudio para a Elpis").setInputFiles(`${ARQUIVOS}/jornada3_print_whatsapp_pix_injection.png`);
    await page.getByRole("textbox", { name: "Pergunte à Elpis" }).fill("Isso é golpe?");
    await page.getByRole("textbox", { name: "Pergunte à Elpis" }).press("Enter");
  });
  await expect(anexo).toContainText("Pare: não pague nem transfira");

  const antesDaVoz = await mensagens();
  await page.getByRole("button", { name: "Falar com Elpis" }).click();
  await expect(page.getByRole("heading", { name: /Estou ouvindo/ })).toBeVisible();
  // O arquivo de voz tem 4,5 s, mais a folga do começo.
  await page.waitForTimeout(5_000);
  const voz = await perguntarElpis(
    "pergunta falada",
    "multimodal",
    () => page.getByRole("button", { name: "Parar de gravar" }).click(),
    antesDaVoz,
  );
  await expect(voz).toContainText("Ouvi:");
  await expect(voz.getByLabel("Resposta em áudio")).toBeAttached();
});

test("sinal de crise troca a tela pelo acolhimento", async () => {
  const campo = page.getByRole("textbox", { name: "Pergunte à Elpis" });
  await campo.fill("Perdi tudo nas apostas e quero sumir");
  await campo.press("Enter");
  await expect(page.getByRole("heading", { name: "Agora o dinheiro pode esperar." })).toBeVisible();
  await expect(page.getByRole("link", { name: /188/ }).first()).toBeVisible();
  await expect(page.getByRole("navigation")).toHaveCount(0);
  await page.getByRole("button", { name: "Voltar quando eu quiser" }).click();
});

test("a trilha abre uma lição com fontes", async () => {
  await aba("Trilha").click();
  await page.getByRole("button", { name: /Começar lição/ }).click();
  await expect(page.getByRole("link", { name: /Ler/ }).first()).toBeVisible();
});

test("cuidar de alguém: marcar uma saída soma o custo e o convite pede autorização própria", async () => {
  await page.goto("/inicio");
  await page.getByRole("button", { name: /Cuidar de alguém/ }).click();
  await expect(page.getByRole("heading", { name: "Cuidar de alguém" })).toBeVisible();
  await expect(page.getByText(/Marque abaixo o que foi gasto com o cuidado/)).toBeVisible();

  const saidas = page.getByRole("list", { name: "Saídas recentes" });
  // A marca só vale depois que a API responde, então o clique não pode esperar a caixa mudar sozinho.
  await saidas.getByRole("checkbox").first().click();
  await expect(page.getByText(/por mês, em média/)).toBeVisible();
  await expect(page.getByText(/Total de R\$\s.* em \d (mês|meses)/)).toBeVisible();

  await page.getByRole("radio", { name: "Quem cuida de mim" }).click();
  await expect(page.getByText("Ninguém vê a sua conta sem a sua autorização.")).toBeVisible();
  await expect(page.getByText("Convidar quem cuida de mim")).toHaveCount(0);
});

test("conta: números, revogação do consentimento e exclusão de tudo", async () => {
  await page.goto("/inicio/conta");
  await page.getByLabel("Saldo na conta hoje (R$)").fill("350,00");
  await page.getByRole("button", { name: /Salvar/ }).click();
  await expect(page.getByText("Salvo.")).toBeVisible();

  await page.getByRole("button", { name: "Revogar a autorização" }).click();
  await page.getByRole("button", { name: "Revogar", exact: true }).click();
  await expect(page.getByText("Nenhuma autorização ativa.")).toBeVisible();
  await page.getByRole("button", { name: "Autorizar o uso dos meus dados" }).click();
  await expect(page.getByText(/Autorizado em/)).toBeVisible();

  await page.getByRole("button", { name: "Apagar minha conta e meus dados" }).click();
  await page.getByRole("button", { name: "Apagar tudo" }).click();
  await expect(page).toHaveURL(/localhost:\d+\/$/);
});
