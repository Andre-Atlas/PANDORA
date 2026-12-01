import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Calendario, SituacaoDoCalendario } from "@/lib/api/tipos";
import { comSessao, json, SEM_DADOS, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { PlanoDoVermelho } from "./PlanoDoVermelho";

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
  ultimo: "2026-11-30",
  cobrancas_do_cheque,
});

const CALENDARIO: Calendario = {
  dias: [
    { data: "2026-12-14", saldo_centavos: 14_000, movimentos: [] },
    { data: "2026-12-16", saldo_centavos: -121_000, movimentos: [{ descricao: "FATURA", valor_centavos: -180_000 }] },
    { data: "2026-12-23", saldo_centavos: -31_000, movimentos: [{ descricao: "PIX CAMILA", valor_centavos: 90_000 }] },
  ],
  saldo_inicial_centavos: 14_000,
  situacao: { dias_no_vermelho: 34, juros_centavos: 17_270 },
  pior_saldo_centavos: -219_000,
  volta_ao_azul: null,
  proximo_vermelho: {
    data: "2026-12-16",
    falta_centavos: 219_000,
    volta_ao_azul: "2027-01-10",
    em_dias: 2,
    avisar: true,
  },
  mudancas: [
    {
      tipo: "mudar_vencimento",
      descricao: "FATURA",
      valor_centavos: 180_000,
      de: "2026-12-16",
      para: "2026-12-23",
      entrada: "PIX CAMILA",
      economia_centavos: 3_162,
      dias_a_menos: 1,
    },
    {
      tipo: "adiar_compra",
      descricao: "SUPERMERCADO",
      valor_centavos: 60_000,
      de: "2026-12-17",
      para: "2026-12-23",
      entrada: "PIX CAMILA",
      economia_centavos: 948,
      dias_a_menos: 0,
    },
  ],
  com_as_mudancas: { dias_no_vermelho: 27, juros_centavos: 13_792 },
  antecipacao: { descricoes: ["ESCOLA", "INTERNET", "FATURA"], ate_dia: 15, juros_a_mais_centavos: 2_123, dias_a_mais: 1 },
  taxa: { mensal_percentual: "7.90", origem: "sua_divida", referencia: null },
  contas: ["Extratos enviados"],
  observacoes: ["O IOF não entra na conta."],
  calculo: { entradas: [{ nome: "Saldo informado hoje", valor: "R$ 140,00" }], fonte: "motor_deterministico" },
};

const SEM_SALDO: SituacaoDoCalendario = {
  contas: [conta("banco_a", "Banco A", 3), conta("banco_b", "Banco B")],
  saldo_do_perfil: false,
  calendario: null,
};

const semEspacoFixo = (texto: string | null) => (texto ?? "").replace(/ /g, " ");

describe("PlanoDoVermelho", () => {
  it("ativa o plano com o saldo e as contas, sem guardar nada", async () => {
    const pedidos: unknown[] = [];
    simularApi({
      "POST /cheque-especial/calendario": (corpo) => {
        pedidos.push(corpo);
        const pediu = (corpo as { saldo_centavos?: number }).saldo_centavos !== undefined;
        return json(pediu ? { ...SEM_SALDO, calendario: CALENDARIO } : SEM_SALDO);
      },
    });
    await renderizar(<PlanoDoVermelho temDivida versao={0} />);

    await userEvent.click(await screen.findByText("Ativar o plano"));
    await userEvent.click(screen.getByLabelText("Banco B"));
    await userEvent.type(screen.getByLabelText("Valor (R$)"), "2700,00");
    await userEvent.click(screen.getByRole("button", { name: "Ver o calendário" }));

    expect(await screen.findByText("O que diminui os juros")).toBeInTheDocument();
    expect(pedidos.at(-1)).toEqual({ saldo_centavos: -270_000, contas: ["banco_a"] });
  });

  it("mostra o aviso, as mudanças que ajudam e o custo de pagar mais cedo", async () => {
    simularApi({ "POST /cheque-especial/calendario": () => json({ ...SEM_SALDO, calendario: CALENDARIO }) });
    await renderizar(<PlanoDoVermelho temDivida versao={0} />);

    const status = await screen.findAllByRole("status");
    const texto = semEspacoFixo(status[0].textContent);
    expect(texto).toContain("Em 16/12/2026 o saldo deve ficar negativo, faltando até R$ 2.190,00.");
    expect(texto).toContain("caem de R$ 172,70 para R$ 137,92");
    expect(screen.getByText("Faltam 2 dias")).toBeInTheDocument();
    const pagina = semEspacoFixo(document.body.textContent);
    expect(pagina).toContain("Pedir que o vencimento de FATURA (R$ 1.800,00) passe do dia 16 para o dia 23");
    expect(pagina).toContain("Adiar a compra SUPERMERCADO (R$ 600,00) de 17/12/2026 para 23/12/2026");
    const nota = screen.getByRole("note", { name: "Logo depois do salário" });
    expect(semEspacoFixo(nota.textContent)).toContain(
      "Pagar ESCOLA, INTERNET e FATURA até o dia 15, logo depois do salário, custaria cerca de R$ 21,23 a mais",
    );
    expect(within(screen.getByRole("figure")).getByText(/Saldo previsto/)).toBeInTheDocument();
  });

  it("só guarda o saldo no perfil quando a pessoa pede o aviso", async () => {
    const guardado: unknown[] = [];
    simularApi({
      "POST /cheque-especial/calendario": () =>
        json({ ...SEM_SALDO, calendario: { ...CALENDARIO, contas: ["Banco A", "Banco B"] } }),
      "PATCH /perfil": (corpo) => {
        guardado.push(corpo);
        return json({});
      },
    });
    await renderizar(<PlanoDoVermelho temDivida versao={0} />);

    await userEvent.click(await screen.findByRole("button", { name: "Avisar no Início 5 dias antes" }));

    expect(await screen.findByText(/Aviso ligado/)).toBeInTheDocument();
    expect(guardado).toEqual([{ saldo_atual_centavos: 14_000 }]);
  });

  it("não aparece sem dívida nem cobrança de cheque especial", async () => {
    simularApi({
      "POST /cheque-especial/calendario": () => json({ ...SEM_SALDO, contas: [conta("a", "Banco A")] }),
    });
    await renderizar(<PlanoDoVermelho temDivida={false} versao={0} />);

    expect(screen.queryByText("Plano de saída do vermelho")).not.toBeInTheDocument();
  });

  it("sem extrato, não repete o erro que o raio-x já mostra", async () => {
    simularApi({ "POST /cheque-especial/calendario": SEM_DADOS });
    await renderizar(<PlanoDoVermelho temDivida versao={0} />);
    expect(screen.queryByText("Plano de saída do vermelho")).not.toBeInTheDocument();
  });
});
