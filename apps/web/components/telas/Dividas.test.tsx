import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTA_CONTA } from "@/lib/navegacao";
import { comSessao, DIVIDA, json, PLANO, SEM_DADOS, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Dividas } from "./Dividas";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/dividas", useRouter: () => navegacao }));

beforeEach(() => {
  navegacao.push.mockClear();
  localStorage.clear();
  comSessao();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** A API calcula o plano do método pedido. */
const plano = (corpo: unknown) => json({ ...PLANO, metodo: (corpo as { metodo: string }).metodo });

describe("Dívidas", () => {
  it("mostra o total e a ordem calculados pela API, com o mínimo existencial protegido", async () => {
    simularApi({ "GET /dividas": () => json([DIVIDA]), "POST /plano": plano });
    await renderizar(<Dividas />);
    expect(await screen.findByRole("heading", { name: /Avalanche quita em 3 meses, com R\$\s510,00 de juros/ })).toBeInTheDocument();
    expect(screen.getByText("Mínimo existencial")).toBeInTheDocument();
    expect(screen.getByText("Cartão Banco A")).toBeInTheDocument();
    expect(screen.getByText(/CET 448% ao ano · média do Banco Central 435,9% em 01\/10\/2026/)).toBeInTheDocument();
    expect(screen.getByText("Conferir teto do rotativo")).toBeInTheDocument();
  });

  it("pede o plano de novo ao trocar o método", async () => {
    const api = simularApi({ "GET /dividas": () => json([DIVIDA]), "POST /plano": plano });
    await renderizar(<Dividas />);
    await screen.findByRole("heading", { name: /Avalanche quita/ });
    await userEvent.click(screen.getByRole("radio", { name: "Bola de Neve" }));
    expect(await screen.findByRole("heading", { name: /Bola de Neve quita/ })).toBeInTheDocument();
    expect(api.chamadas.filter((c) => c.rota === "POST /plano").at(-1)?.corpo).toEqual({ metodo: "bola_de_neve" });
  });

  it("sem renda conhecida, repete o que falta e leva à conta", async () => {
    simularApi({ "GET /dividas": () => json([DIVIDA]), "POST /plano": SEM_DADOS });
    await renderizar(<Dividas />);
    expect(await screen.findByText(/informe sua renda no perfil/)).toBeInTheDocument();
    expect(screen.getByText("Cartão Banco A")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Informar meus números" }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_CONTA);
  });

  it("cadastra uma dívida com os valores em centavos e o que ficou em branco como nulo", async () => {
    let dividas: (typeof DIVIDA)[] = [];
    const api = simularApi({
      "GET /dividas": () => json(dividas),
      "POST /plano": SEM_DADOS,
      "POST /dividas": () => {
        dividas = [DIVIDA];
        return json(DIVIDA, 201);
      },
    });
    await renderizar(<Dividas />);
    await userEvent.click(await screen.findByRole("button", { name: "Adicionar dívida" }));
    const formulario = screen.getByRole("form", { name: "Nova dívida" });
    await userEvent.click(within(formulario).getByRole("button", { name: /Salvar dívida/ }));
    expect(within(formulario).getByRole("alert")).toHaveTextContent("Informe para quem você deve.");

    await userEvent.type(within(formulario).getByLabelText("Para quem você deve"), "Cartão Banco A");
    await userEvent.type(within(formulario).getByLabelText("Quanto falta pagar (R$)"), "4.200,00");
    await userEvent.type(within(formulario).getByLabelText("CET ao ano (%)"), "448");
    await userEvent.click(within(formulario).getByRole("button", { name: /Salvar dívida/ }));

    expect(await screen.findByText("Cartão Banco A")).toBeInTheDocument();
    const enviado = api.chamadas.find((c) => c.rota === "POST /dividas")?.corpo;
    expect(enviado).toEqual({
      credor: "Cartão Banco A",
      modalidade: "rotativo_cartao",
      saldo_centavos: 420000,
      saldo_original_centavos: null,
      cet_anual: "448",
      parcela_mensal_centavos: null,
      parcelas_restantes: null,
      dias_atraso: 0,
    });
  });

  it("numa dívida do banco, só envia o que a pessoa pode completar", async () => {
    const doBanco = { ...DIVIDA, origem: "open_finance" as const };
    const api = simularApi({
      "GET /dividas": () => json([doBanco]),
      "POST /plano": plano,
      "PATCH /dividas/d-1": () => json(doBanco),
    });
    await renderizar(<Dividas />);
    await userEvent.click(await screen.findByRole("button", { name: "Editar Cartão Banco A" }));
    expect(screen.queryByLabelText("Para quem você deve")).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Parcela do mês (R$)"), "150");
    await userEvent.click(screen.getByRole("button", { name: /Salvar dívida/ }));
    await waitFor(() => expect(api.chamadas.map((c) => c.rota)).toContain("PATCH /dividas/d-1"));
    const enviado = api.chamadas.find((c) => c.rota === "PATCH /dividas/d-1")?.corpo as Record<string, unknown>;
    expect(enviado.parcela_mensal_centavos).toBe(15000);
    expect(Object.keys(enviado)).not.toEqual(expect.arrayContaining(["credor"]));
    expect(enviado).not.toHaveProperty("saldo_centavos");
    expect(enviado).not.toHaveProperty("saldo_original_centavos");
    expect(enviado).not.toHaveProperty("modalidade");
  });

  it("simula a renovação com troco e mostra o custo em reais", async () => {
    const consignado = {
      ...DIVIDA,
      credor: "Banco do Consignado",
      modalidade: "consignado_inss" as const,
      parcela_mensal_centavos: 32_000,
      parcelas_restantes: 60,
    };
    const api = simularApi({
      "GET /dividas": () => json([consignado]),
      "POST /plano": plano,
      [`POST /dividas/${consignado.id}/renovacao`]: () =>
        json({
          parcelas_atuais: 60,
          parcela_atual_centavos: 32_000,
          falta_pagar_centavos: 1_920_000,
          pagaria_centavos: 2_688_000,
          a_mais_centavos: 768_000,
          custo_alem_do_troco_centavos: 568_000,
          meses_a_mais: 24,
          cet_do_troco_anual: "23.50",
          media_bcb_cet_anual: "23.43",
          serie_sgs: "25467",
          calculo: { fonte: "motor_deterministico", entradas: [] },
        }),
    });
    await renderizar(<Dividas />);
    await userEvent.click(await screen.findByText("Simular renovação com troco: Banco do Consignado"));
    const formulario = screen.getByRole("form", { name: "Renovação de Banco do Consignado" });
    await userEvent.type(within(formulario).getByLabelText("Troco oferecido (R$)"), "2.000,00");
    await userEvent.type(within(formulario).getByLabelText("Parcelas da proposta"), "84");
    await userEvent.click(within(formulario).getByRole("button", { name: "Ver quanto custa" }));

    expect(await screen.findByText(/você pagaria R\$\s7\.680,00 a mais/)).toBeInTheDocument();
    expect(screen.getByText(/são R\$\s5\.680,00 de juros e encargos/)).toBeInTheDocument();
    expect(screen.getByText(/terminaria 24 meses depois/)).toBeInTheDocument();
    expect(api.chamadas.at(-1)?.corpo).toEqual({ troco_centavos: 200_000, parcelas: 84, parcela_mensal_centavos: 32_000 });
  });

  it("escreve a mensagem ao credor, deixa completar e copia", async () => {
    const api = simularApi({
      "GET /dividas": () => json([DIVIDA]),
      "POST /plano": plano,
      "GET /dividas/d-1/contraproposta": () =>
        json({
          divida_id: "d-1",
          credor: "Cartão Banco A",
          parcela_centavos: 75_000,
          meses: 6,
          comeca_em: null,
          taxa_proposta_anual: "445.99",
          texto: "À Cartão Banco A,\n\nMeu nome é [seu nome completo].",
          observacoes: ["Confira os dados antes de enviar. O PANDORA não envia a mensagem."],
          calculo: { fonte: "motor_deterministico", entradas: [] },
        }),
    });
    const usuario = userEvent.setup();
    await renderizar(<Dividas />);
    expect(api.chamadas.map((c) => c.rota)).not.toContain("GET /dividas/d-1/contraproposta");

    await usuario.click(await screen.findByText("Escrever mensagem para Cartão Banco A"));
    const campo = await screen.findByRole("textbox", { name: "Mensagem para Cartão Banco A" });
    expect(campo).toHaveValue("À Cartão Banco A,\n\nMeu nome é [seu nome completo].");
    await usuario.type(campo, " Obrigada.");
    await usuario.click(screen.getByRole("button", { name: "Copiar mensagem" }));

    expect(await screen.findByText("Copiado.")).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toMatch(/\[seu nome completo\]\. Obrigada\.$/);
    expect(screen.getByRole("link", { name: "Abrir o consumidor.gov.br" })).toHaveAttribute(
      "href",
      "https://www.consumidor.gov.br/",
    );
  });

  it("baixa o dossiê em PDF que a API gerou", async () => {
    const clique = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    URL.createObjectURL = vi.fn(() => "blob:dossie");
    URL.revokeObjectURL = vi.fn();
    simularApi({
      "GET /dividas": () => json([DIVIDA]),
      "POST /plano": plano,
      "POST /dossie": () => new Response("%PDF-1.4", { headers: { "Content-Type": "application/pdf" } }),
    });
    await renderizar(<Dividas />);
    await userEvent.click(await screen.findByRole("button", { name: /Gerar dossiê em PDF/ }));
    expect(await screen.findByText(/Dossiê gerado/)).toBeInTheDocument();
    expect(clique).toHaveBeenCalled();
    expect(URL.createObjectURL).toHaveBeenCalled();
  });
});
