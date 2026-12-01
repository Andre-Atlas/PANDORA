import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { comSessao, DIVIDA, ENVELOPES, json, PLANO, SEM_DADOS, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Dividas } from "../telas/Dividas";
import { ResumoDaSemana } from "../ResumoDaSemana";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dividas",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

beforeEach(() => {
  localStorage.clear();
  comSessao();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const AGIOTA = {
  ...DIVIDA,
  id: "d-ze",
  credor: "Seu Zé",
  modalidade: "informal" as const,
  saldo_centavos: 80_000,
  parcela_mensal_centavos: 16_000,
  saldo_original_centavos: 80_000,
  cet_anual: "791.61",
  media_bcb_cet_anual: null,
  alertas: [{ tipo: "credito_informal" as const, mensagem: "Procure a Defensoria Pública." }],
};

describe("Envelopes do mês", () => {
  it("separa o que é para viver, mostra a primeira dívida e deixa o informal fora", async () => {
    simularApi({ "GET /dividas": () => json([]), "POST /plano": SEM_DADOS, "GET /orcamento/envelopes": () => json(ENVELOPES) });
    await renderizar(<Dividas />);
    const cartao = (await screen.findByRole("heading", { name: "Envelopes do mês" })).closest("section")!;
    expect(cartao).toHaveTextContent(/Comida\s*R\$\s600,00/);
    expect(cartao).toHaveTextContent(/Escola\s*sem lançamento/);
    expect(cartao).toHaveTextContent(/Sobra para dívidas\s*R\$\s865,00/);
    expect(cartao).toHaveTextContent(/Embasa: R\$\s190,00 no primeiro mês/);
    expect(cartao).toHaveTextContent(/Seu Zé fica fora do plano; os R\$\s160,00 pagos por mês ficam separados/);
    expect(within(cartao).getByRole("link", { name: "Ligar 190" })).toHaveAttribute("href", "tel:190");
  });

  it("grava em centavos o que a pessoa informou e refaz a conta", async () => {
    const api = simularApi({
      "GET /dividas": () => json([]),
      "POST /plano": SEM_DADOS,
      "GET /orcamento/envelopes": () => json(ENVELOPES),
      "PATCH /perfil": () => json({}),
    });
    await renderizar(<Dividas />);
    await userEvent.click(await screen.findByText("Ajustar os valores"));
    const pedidos = () => api.chamadas.filter((c) => c.rota === "GET /orcamento/envelopes").length;
    const antes = pedidos();
    const formulario = screen.getByRole("form", { name: "Ajustar envelopes" });
    await userEvent.type(within(formulario).getByLabelText("Escola por mês (R$)"), "50,00");
    await userEvent.click(within(formulario).getByRole("button", { name: /Salvar envelopes/ }));
    await vi.waitFor(() => expect(pedidos()).toBeGreaterThan(antes));
    expect(api.chamadas.find((c) => c.rota === "PATCH /perfil")?.corpo).toEqual({
      envelopes: { agua_e_luz: 9500, escola: 5000 },
    });
  });

  it("sem renda, não mostra o cartão nem erro dele", async () => {
    simularApi({ "GET /dividas": () => json([]), "POST /plano": SEM_DADOS, "GET /orcamento/envelopes": SEM_DADOS });
    await renderizar(<Dividas />);
    await screen.findByText("Comece pelo que você lembra");
    expect(screen.queryByText("Envelopes do mês")).not.toBeInTheDocument();
    expect(screen.queryByText("Não consegui montar os envelopes")).not.toBeInTheDocument();
  });
});

describe("Empréstimo informal", () => {
  it("não oferece carta ao credor e mostra quanto foi só juros", async () => {
    const api = simularApi({
      "GET /dividas": () => json([AGIOTA]),
      "POST /plano": () => json({ ...PLANO, ordem: [] }),
      "GET /orcamento/envelopes": SEM_DADOS,
      "GET /dividas/d-ze/juros-pagos": () =>
        json({
          meses: 3,
          parcela_centavos: 16_000,
          emprestado_centavos: 80_000,
          saldo_centavos: 80_000,
          pago_centavos: 48_000,
          abatido_centavos: 0,
          juros_centavos: 48_000,
          percentual_do_emprestado: "60.0",
          calculo: { fonte: "motor_deterministico", entradas: [] },
        }),
    });
    await renderizar(<Dividas />);
    await userEvent.click(await screen.findByText("Quanto já paguei de juros"));
    expect(screen.queryByText(/Escrever mensagem para/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Em caso de ameaça, ligar 190" })).toHaveAttribute("href", "tel:190");
    await userEvent.type(screen.getByLabelText("Há quantos meses você paga"), "3");
    await userEvent.click(screen.getByRole("button", { name: /Calcular/ }));
    expect(
      await screen.findByText(/Em 3 meses você pagou R\$\s480,00\. Foram R\$\s480,00 só de juros, 60%/),
    ).toHaveTextContent("A dívida não diminuiu.");
    expect(api.chamadas.some((c) => c.rota === "GET /dividas/d-ze/juros-pagos")).toBe(true);
  });
});

describe("Resumo da semana", () => {
  it("só busca quando a pessoa abre", async () => {
    const api = simularApi({ "GET /resumo-semanal": () => json({ texto: "De 03/11 a 09/11: entraram R$ 700,00." }) });
    await renderizar(<ResumoDaSemana />);
    expect(api.chamadas).toHaveLength(0);
    await userEvent.click(screen.getByText("Ver o resumo da semana"));
    expect(await screen.findByText(/entraram R\$ 700,00/)).toBeInTheDocument();
  });
});
