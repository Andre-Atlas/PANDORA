import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Divida, Troca } from "@/lib/api/tipos";
import { comSessao, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { TrocaDeDivida } from "./TrocaDeDivida";

beforeEach(() => {
  localStorage.clear();
  comSessao();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const divida = (id: string, credor: string, modalidade: Divida["modalidade"], saldo: number, cet = "100") =>
  ({ id, credor, modalidade, saldo_centavos: saldo, cet_anual: cet }) as Divida;

const DIVIDAS = [
  divida("a", "Banco A cheque", "cheque_especial", 260_000),
  divida("b", "Banco A empréstimo", "credito_pessoal", 600_000),
  divida("c", "Banco B", "consignado", 1_800_000, "24.6"),
];

const TROCA: Troca = {
  dividas: [],
  mensal_hoje_centavos: 72_540,
  acaba_em_meses: null,
  no_prazo: { pago_centavos: 1_679_421, juros_centavos: 1_079_421, ainda_deve_centavos: 260_000 },
  novo: {
    valor_centavos: 860_000,
    juros_mensal_percentual: "1.85",
    taxa_informada: false,
    meses: 36,
    parcela_centavos: 32_933,
    juros_centavos: 325_582,
    total_centavos: 1_185_582,
  },
  diferenca_mensal_centavos: 39_607,
  cabe_na_margem: true,
  pagando_o_mesmo: { meses: 14, juros_centavos: 109_000 },
  portabilidades: [],
  se_o_limite_voltar: { limite_novo_centavos: 50_000, mensal_centavos: 53_473, divida_total_centavos: 1_120_000 },
  avisos: ["A conta usa só os juros."],
  calculo: { fonte: "motor_deterministico", entradas: [{ nome: "Diferença por mês", valor: "R$ 396,07" }] },
};

const texto = (e: HTMLElement) => e.textContent?.replace(/\u00a0/g, " ") ?? "";

describe("troca de dívida", () => {
  it("manda as dívidas caras marcadas e mostra a conta com a condição do limite", async () => {
    const api = simularApi({ "POST /dividas/troca": () => json(TROCA) });
    const usuario = userEvent.setup();
    await renderizar(<TrocaDeDivida dividas={DIVIDAS} />);

    expect(screen.queryByRole("checkbox", { name: /Banco B/ })).not.toBeInTheDocument();
    await usuario.type(screen.getByLabelText(/Margem consignável/), "450");
    await usuario.click(screen.getByRole("button", { name: "Ver a troca" }));

    const condicao = await screen.findByRole("note", { name: "Condição da troca" });
    expect(texto(condicao)).toContain("reduzir o limite do cheque especial para R$ 500,00");
    expect(texto(condicao)).toContain("a dívida a R$ 11.200,00");
    expect(texto(screen.getAllByRole("status")[0])).toContain("R$ 396,07 a menos por mês");
    const tabela = screen.getByRole("table");
    expect(texto(within(tabela).getByRole("row", { name: /Dívida no fim/ }))).toContain("R$ 2.600,00");
    expect(api.chamadas[0].corpo).toEqual({
      divida_ids: ["a", "b"],
      prazo_meses: 36,
      margem_livre_centavos: 45_000,
      limite_novo_centavos: 50_000,
    });
  });

  it("leva a oferta para a espera de 24 horas, com as dívidas que ela quitaria", async () => {
    const quitadas = DIVIDAS.slice(0, 2).map((d) => ({ divida_id: d.id }));
    const api = simularApi({
      "POST /dividas/troca": () => json({ ...TROCA, dividas: quitadas }),
      "POST /compras-em-espera": () => json({}, 201),
    });
    const usuario = userEvent.setup();
    await renderizar(<TrocaDeDivida dividas={DIVIDAS} />);

    await usuario.click(screen.getByRole("button", { name: "Ver a troca" }));
    await usuario.click(await screen.findByRole("button", { name: "Esperar 24 horas antes de assinar" }));

    expect(await screen.findByText(/Anotei a oferta/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir o Guardião" })).toHaveAttribute("href", "/guardiao");
    expect(api.chamadas.find((c) => c.rota === "POST /compras-em-espera")?.corpo).toEqual({
      descricao: "Empréstimo para trocar dívidas",
      tipo: "credito",
      valor_centavos: 860_000,
      parcela_centavos: 32_933,
      meses: 36,
      quita: ["a", "b"],
    });
  });

  it("sem consignado pede a taxa antes de chamar a API", async () => {
    const api = simularApi({});
    const usuario = userEvent.setup();
    await renderizar(<TrocaDeDivida dividas={DIVIDAS.slice(0, 2)} />);

    await usuario.click(screen.getByRole("button", { name: "Ver a troca" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Informe os juros ao mês");
    expect(api.chamadas).toHaveLength(0);
  });

  it("sem dívida cara não aparece", async () => {
    await renderizar(<TrocaDeDivida dividas={DIVIDAS.slice(2)} />);

    expect(screen.queryByText("Trocar dívida cara por barata")).not.toBeInTheDocument();
  });
});
