import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ChequeEspecial } from "@/lib/api/tipos";
import { comSessao, json, SEM_DADOS, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { RaioXDoChequeEspecial } from "./RaioXDoChequeEspecial";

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

const conta = (conta_id: string, nome: string, cobrancas_do_cheque = 0) => ({
  conta_id,
  nome,
  lancamentos: 40,
  ultimo: "2026-10-31",
  cobrancas_do_cheque,
});

const OUTUBRO = {
  mes: "2026-10",
  dias: 31,
  dias_no_vermelho: 23,
  pior_saldo_centavos: -260_000,
  juros_centavos: 15_600,
  completo: true,
};

const SEM_SALDO: ChequeEspecial = {
  contas: [conta("principal", "Extratos enviados", 3), conta("ofx-1a2b", "Arquivo OFX 1a2b")],
  conta_id: "principal",
  saldo_do_perfil: false,
  analise: null,
};

const PRONTO: ChequeEspecial = {
  ...SEM_SALDO,
  analise: {
    desde: "2026-10-01",
    ate: "2026-10-03",
    dias: [
      { data: "2026-10-01", saldo_centavos: -260_000 },
      { data: "2026-10-02", saldo_centavos: 100_000 },
      { data: "2026-10-03", saldo_centavos: -5_000 },
    ],
    meses: [OUTUBRO],
    mes_de_referencia: OUTUBRO,
    dias_no_vermelho: 23,
    taxa: { mensal_percentual: "7.90", origem: "sua_divida", referencia: null },
    media_bcb: { mensal_percentual: "7.42", origem: "media_bcb", referencia: "2026-10-01" },
    custo: {
      no_periodo_centavos: 15_600,
      por_mes_centavos: 20_500,
      por_ano_centavos: 246_000,
      por_dia_no_vermelho_centavos: 680,
      iof_no_periodo_centavos: 1_200,
      iof_por_ano_centavos: 9_600,
    },
    custo_na_media_por_ano_centavos: 231_000,
    teto_mensal_percentual: "8",
    acima_do_teto: false,
    cobrado_no_extrato_centavos: 20_540,
    volta_ao_azul_dia: 10,
    volta_ao_vermelho_dia: 18,
    observacoes: ["Os juros são uma estimativa."],
    calculo: { fonte: "motor_deterministico", entradas: [{ nome: "Taxa usada", valor: "7,90% ao mês" }] },
  },
};

const montar = (temDivida = false) => renderizar(<RaioXDoChequeEspecial temDivida={temDivida} versao={0} />);

describe("Raio-x do cheque especial", () => {
  it("pede o saldo, manda negativo quando está no vermelho e mostra a conta da API", async () => {
    const api = simularApi({
      "POST /cheque-especial": (corpo) =>
        json((corpo as { saldo_centavos?: number }).saldo_centavos === undefined ? SEM_SALDO : PRONTO),
    });
    await montar();

    await userEvent.type(await screen.findByLabelText("Quanto do limite está usado (R$)"), "50,00");
    await userEvent.click(screen.getByRole("button", { name: /Ver o saldo dia a dia/ }));

    expect(await screen.findByText(/23 de 31 dias no vermelho/)).toBeInTheDocument();
    expect(screen.getByText(/cerca de R\$\s2\.460,00 por ano, R\$\s205,00 por mês/)).toBeInTheDocument();
    expect(screen.getByText(/R\$\s205,40 de juros, IOF e tarifas/)).toBeInTheDocument();
    expect(screen.getByText(/voltar ao azul no dia 10 e ficar negativa de novo no dia 18/)).toBeInTheDocument();
    expect(screen.getByText(/SGS 25463, 10\/2026\): 7,42% ao mês/)).toBeInTheDocument();
    expect(api.chamadas.at(-1)?.corpo).toEqual({ meses: 12, conta_id: "principal", saldo_centavos: -5000 });
    const linha = within(screen.getByRole("table", { hidden: true })).getByRole("row", { name: /10\/2026/, hidden: true });
    expect(linha).toHaveTextContent(/23 de 31\s*-R\$\s2\.600,00\s*R\$\s156,00/);
  });

  it("começa no pior dia e anda pelo gráfico com as setas", async () => {
    simularApi({ "POST /cheque-especial": () => json(PRONTO) });
    await montar();

    const grafico = await screen.findByRole("slider", { name: /Saldo dia a dia/ });
    expect(grafico.getAttribute("aria-valuetext")).toMatch(/^01\/10\/2026: -R\$\s2\.600,00$/);
    fireEvent.keyDown(grafico, { key: "ArrowRight" });
    expect(grafico.getAttribute("aria-valuetext")).toMatch(/^02\/10\/2026: R\$\s1\.000,00$/);
    fireEvent.keyDown(grafico, { key: "End" });
    expect(grafico).toHaveAttribute("aria-valuenow", "2");
  });

  it("ao trocar de conta, não reaproveita o saldo informado", async () => {
    const api = simularApi({
      "POST /cheque-especial": (corpo) =>
        json({ ...SEM_SALDO, conta_id: (corpo as { conta_id?: string }).conta_id ?? "principal" }),
    });
    await montar();

    await userEvent.selectOptions(await screen.findByLabelText("Conta"), "ofx-1a2b");

    await vi.waitFor(() => expect(api.chamadas.at(-1)?.corpo).toEqual({ meses: 12, conta_id: "ofx-1a2b" }));
  });

  it("não aparece para quem não tem a dívida nem cobrança no extrato", async () => {
    const api = simularApi({
      "POST /cheque-especial": () => json({ ...PRONTO, contas: [conta("principal", "Extratos enviados")] }),
    });
    await montar();

    await vi.waitFor(() => expect(api.chamadas.length).toBeGreaterThan(0));
    expect(screen.queryByText("Raio-x do cheque especial")).not.toBeInTheDocument();
  });

  it("sem extrato, só avisa quem tem a dívida", async () => {
    simularApi({ "POST /cheque-especial": SEM_DADOS });
    await montar(true);

    expect(await screen.findByText("Não consegui fazer o raio-x do cheque especial")).toBeInTheDocument();
  });
});
