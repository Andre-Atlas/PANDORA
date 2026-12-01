import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PainelDoCasal as Painel } from "@/lib/api/tipos";
import { comSessao, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { PainelDoCasal } from "./PainelDoCasal";

vi.mock("next/navigation", () => ({ usePathname: () => "/inicio/metas", useRouter: () => ({ push: vi.fn() }) }));

beforeEach(() => {
  localStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

const BASE: Painel = {
  situacao: "sem_painel",
  consentimento_ativo: false,
  seu_nome: null,
  com: null,
  convite_expira_em: null,
  aparece: ["As metas que cada pessoa escolher mostrar."],
  nao_aparece: "Lançamentos, compras, dívidas, apostas e o diário de cada pessoa.",
  deducao: "Quem sabe o próprio saldo consegue calcular o da outra pessoa pela diferença.",
  minhas_metas: [],
  metas: [],
  saldo: null,
  sem_saldo: [],
  calculo: null,
};

const ATIVO: Painel = {
  ...BASE,
  situacao: "ativo",
  consentimento_ativo: true,
  seu_nome: "Rafael",
  com: "Camila",
  minhas_metas: [{ id: "m-1", nome: "Escola da filha", compartilhada: false }],
  metas: [
    {
      id: "m-2",
      minha: false,
      de: "Camila",
      nome: "Reforma",
      alvo_centavos: 600000,
      guardado_centavos: 100000,
      falta_centavos: 500000,
      prazo: "2027-10-01",
      aporte_mensal_centavos: 50000,
    },
  ],
  saldo: {
    hoje_centavos: 35000,
    menor_centavos: -14000,
    menor_em: "2026-12-22",
    fim_centavos: 90000,
    ate: "2026-12-31",
  },
  calculo: { fonte: "motor_deterministico", entradas: [{ nome: "Saldo hoje", valor: "somado" }] },
};

const texto = (e: HTMLElement) => e.textContent?.replace(/ /g, " ") ?? "";

describe("painel do casal", () => {
  it("autoriza, gera o código e mostra enquanto a outra pessoa não aceita", async () => {
    let painel = BASE;
    const api = simularApi({
      "GET /casal": () => json(painel),
      "POST /consentimentos": () => json({}, 201),
      "POST /casal/convite": () => {
        painel = { ...BASE, situacao: "convite_enviado", com: "Camila", convite_expira_em: "2026-12-08T10:00:00-03:00" };
        return json({ painel, codigo: "ABCD2345" }, 201);
      },
    });
    const usuario = userEvent.setup();
    await renderizar(<PainelDoCasal />);

    await usuario.type(await screen.findByLabelText("Seu nome no painel"), "Rafael");
    await usuario.type(screen.getByLabelText("Nome de quem você vai convidar"), "Camila");
    await usuario.click(screen.getByRole("button", { name: "Autorizar e gerar o código" }));

    expect(await screen.findByRole("group", { name: "Código do convite" })).toHaveTextContent("ABCD 2345");
    expect(screen.getByText(/Esperando Camila aceitar, até/)).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /consentimentos")?.corpo).toMatchObject({
      finalidade: "painel_do_casal",
    });
  });

  it("mostra o que o painel exibe antes de autorizar e entrar", async () => {
    const api = simularApi({
      "GET /casal": () => json(BASE),
      "POST /casal/convites/consulta": () =>
        json({ de: "Rafael", para: "Camila", aparece: BASE.aparece, nao_aparece: BASE.nao_aparece, deducao: BASE.deducao }),
      "POST /consentimentos": () => json({}, 201),
      "POST /casal/convites/aceite": () => json(ATIVO, 201),
    });
    const usuario = userEvent.setup();
    await renderizar(<PainelDoCasal />);

    await usuario.type(await screen.findByLabelText("Código do painel"), "ABCD2345");
    await usuario.click(screen.getByRole("button", { name: "Ver o convite" }));
    const previa = await screen.findByRole("group", { name: "Convite para o painel" });
    expect(previa).toHaveTextContent("Não aparece: Lançamentos");
    expect(api.chamadas.some((c) => c.rota === "POST /consentimentos")).toBe(false);

    await usuario.click(within(previa).getByRole("button", { name: "Autorizar e entrar no painel" }));
    await waitFor(() => expect(api.chamadas.some((c) => c.rota === "POST /casal/convites/aceite")).toBe(true));
  });

  it("ativo: saldo somado, metas escolhidas e a escolha das minhas", async () => {
    const api = simularApi({
      "GET /casal": () => json(ATIVO),
      "PUT /casal/metas": () => json(ATIVO),
    });
    const usuario = userEvent.setup();
    await renderizar(<PainelDoCasal />);

    const tabela = await screen.findByRole("table", { name: "Saldo de vocês, somado" });
    expect(texto(tabela)).toContain("R$ 350,00");
    expect(texto(screen.getByRole("note", { name: "Saldo junto no vermelho" }))).toContain(
      "R$ 140,00 negativo em 22/12/2026",
    );
    expect(texto(screen.getByText("Reforma").closest("li")!)).toContain("de Camila");

    await usuario.click(screen.getByRole("checkbox", { name: "Escola da filha" }));
    await waitFor(() =>
      expect(api.chamadas.find((c) => c.rota === "PUT /casal/metas")?.corpo).toEqual({ metas: ["m-1"] }),
    );
  });

  it("quando o pior dia é hoje, fala no presente", async () => {
    const hoje = { ...ATIVO.saldo!, hoje_centavos: -55000, menor_centavos: -55000, menor_em: "2026-12-01" };
    simularApi({ "GET /casal": () => json({ ...ATIVO, saldo: hoje }) });
    await renderizar(<PainelDoCasal />);

    expect(texto(await screen.findByRole("note", { name: "Saldo junto no vermelho" }))).toContain(
      "está R$ 550,00 negativo hoje",
    );
  });

  it("sem o saldo de uma pessoa diz de quem falta, sem somar", async () => {
    simularApi({ "GET /casal": () => json({ ...ATIVO, saldo: null, calculo: null, sem_saldo: ["Rafael"] }) });
    await renderizar(<PainelDoCasal />);

    expect(await screen.findByText(/falta Rafael informar o saldo/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Informar o meu saldo" })).toHaveAttribute("href", "/inicio/conta");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("sair apaga o painel e retira a autorização", async () => {
    const api = simularApi({
      "GET /casal": () => json(ATIVO),
      "DELETE /casal": () => new Response(null, { status: 204 }),
      "GET /consentimentos": () => json([{ id: "c-9", finalidade: "painel_do_casal", ativo: true }]),
      "POST /consentimentos/c-9/revogacao": () => json({}),
    });
    const usuario = userEvent.setup();
    await renderizar(<PainelDoCasal />);

    await usuario.click(await screen.findByRole("button", { name: "Sair do painel" }));
    await usuario.click(
      within(screen.getByRole("group", { name: /Sair\?/ })).getByRole("button", { name: "Sair do painel" }),
    );
    await waitFor(() => expect(api.chamadas.some((c) => c.rota === "POST /consentimentos/c-9/revogacao")).toBe(true));
  });
});
