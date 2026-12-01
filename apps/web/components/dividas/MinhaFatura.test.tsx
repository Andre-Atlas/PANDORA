import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PagamentoMinimo, PrimeiraFatura } from "@/lib/api/tipos";
import { comSessao, json, SEM_DADOS, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { MinhaFatura } from "./MinhaFatura";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dividas/fatura",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

const CALCULO = { fonte: "motor_deterministico" as const, entradas: [{ nome: "Fatura", valor: "R$ 480,00" }] };

const FATURA: PrimeiraFatura = {
  renda_centavos: 140000,
  assinaturas: [
    { descricao: "CLUBE XIS", valor_centavos: 2990, meses_vistos: 3, ultima: "2026-11-08" },
    { descricao: "SPOTIFY", valor_centavos: 2190, meses_vistos: 1, ultima: "2026-11-02" },
  ],
  linha: [
    { mes: "2026-12", total_centavos: 15900, quantas: 1, percentual_da_renda: "11.4", terminam: [] },
    { mes: "2027-01", total_centavos: 15900, quantas: 1, percentual_da_renda: "11.4", terminam: ["SMARTPHONE"] },
  ],
  divisao: {
    renda_centavos: 140000,
    essencial_centavos: 70000,
    desejos_centavos: 42000,
    guardar_centavos: 28000,
    essencial_medido_centavos: 90000,
  },
  calculo: CALCULO,
};

const MINIMO: PagamentoMinimo = {
  fatura_centavos: 48000,
  minimo_centavos: 7200,
  minimo_informado: false,
  taxa_anual_pct: "445.99",
  referencia: "2026-10-01",
  no_rotativo_centavos: 40800,
  juros_do_mes_centavos: 6207,
  proxima_centavos: 47007,
  teto_dos_juros_centavos: 40800,
  maximo_total_centavos: 88800,
  meses_ate_o_teto: 5,
  calculo: CALCULO,
};

const texto = (t: string) => t.replace(/\u00a0/g, " ");

describe("MinhaFatura", () => {
  beforeEach(() => comSessao());
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("mostra as assinaturas, as parcelas mês a mês e a divisão da renda", async () => {
    simularApi({ "GET /orcamento/fatura": () => json(FATURA) });
    await renderizar(<MinhaFatura />);

    const parcelas = within(await screen.findByRole("list", { name: "Parcelas mês a mês" })).getAllByRole("listitem");
    expect(parcelas).toHaveLength(2);
    expect(texto(parcelas[0].textContent ?? "")).toContain("dezembro de 2026");
    expect(parcelas[0]).toHaveTextContent("11,4% da renda");
    expect(parcelas[1]).toHaveTextContent("termina: SMARTPHONE");
    const divisao = within(screen.getByRole("list", { name: "Divisão da renda" })).getAllByRole("listitem");
    expect(texto(divisao[2].textContent ?? "")).toContain("R$ 280,00");
  });

  it("soma só o que a pessoa marca como sem uso, sem cancelar nada", async () => {
    const api = simularApi({ "GET /orcamento/fatura": () => json(FATURA) });
    await renderizar(<MinhaFatura />);

    await userEvent.click(await screen.findByRole("checkbox", { name: /CLUBE XIS/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /SPOTIFY/ }));
    expect(texto(document.body.textContent ?? "")).toContain("Sem uso: R$ 51,80 por mês, R$ 621,60 em um ano.");
    await userEvent.click(screen.getByRole("checkbox", { name: /SPOTIFY/ }));
    expect(texto(document.body.textContent ?? "")).toContain("Sem uso: R$ 29,90 por mês");
    expect(api.chamadas.every((c) => c.rota === "GET /orcamento/fatura")).toBe(true);
  });

  it("simula o mínimo mesmo sem extrato, com o teto da lei", async () => {
    const api = simularApi({
      "GET /orcamento/fatura": SEM_DADOS,
      "POST /cartao/minimo": () => json(MINIMO),
    });
    await renderizar(<MinhaFatura />);

    await userEvent.type(screen.getByLabelText("Valor da fatura (R$)"), "480");
    await userEvent.click(screen.getByRole("button", { name: "Calcular" }));

    expect(await screen.findByText(/iriam para o rotativo/)).toBeInTheDocument();
    expect(api.chamadas.at(-1)).toEqual({ rota: "POST /cartao/minimo", corpo: { fatura_centavos: 48000 } });
    const tela = texto(document.body.textContent ?? "");
    expect(tela).toContain("ela viraria R$ 470,07");
    expect(tela).toContain("no máximo, a R$ 816,00");
    expect(tela).toContain("cerca de 5 meses");
    expect(screen.getByText("Lei 14.690/2023, art. 28, § 1º")).toBeInTheDocument();
  });

  it("recusa mínimo maior que a fatura sem chamar a API", async () => {
    const api = simularApi({ "GET /orcamento/fatura": SEM_DADOS });
    await renderizar(<MinhaFatura />);

    await userEvent.type(screen.getByLabelText("Valor da fatura (R$)"), "100");
    await userEvent.type(screen.getByLabelText("Pagamento mínimo (R$)"), "150");
    await userEvent.click(screen.getByRole("button", { name: "Calcular" }));

    expect(screen.getByText("O mínimo precisa ser maior que zero e menor que a fatura.")).toBeInTheDocument();
    expect(api.chamadas.some((c) => c.rota === "POST /cartao/minimo")).toBe(false);
  });
});
