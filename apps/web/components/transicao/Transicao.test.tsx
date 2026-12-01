import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ConferenciaDaRescisao, Folego, MatrizDeDecisoes } from "@/lib/api/tipos";
import { comSessao, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { completar, meses, paraAApi, SITUACAO_VAZIA } from "./situacao";
import { Transicao } from "./Transicao";

vi.mock("next/navigation", () => ({
  usePathname: () => "/inicio/transicao",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

const CALCULO = { fonte: "motor_deterministico" as const, entradas: [{ nome: "Aviso prévio", valor: "66 dias" }] };

const DADOS = {
  caixa_centavos: null,
  essencial_centavos: 559000,
  seguro: { parcela_centavos: 250000, recebidas: 0, total: 5, restantes: 5, ultima: "2026-10-20" },
};

const CONFERENCIA: ConferenciaDaRescisao = {
  causa: "sem_justa_causa",
  salario_centavos: 480000,
  admissao: "2014-05-12",
  afastamento: "2026-09-14",
  anos_completos: 12,
  aviso_dias: 66,
  contrato_ate: "2026-11-19",
  itens: [
    {
      codigo: "aviso_previo",
      titulo: "Aviso prévio de 66 dias",
      situacao: "diferente",
      no_documento_centavos: 480000,
      esperado_centavos: 1056000,
      explicacao: "30 dias, mais 3 por ano completo.",
      base_legal: "Lei 12.506/2011, art. 1º",
      link: "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2011/lei/l12506.htm",
    },
  ],
  a_menor_centavos: 576000,
  recebe_centavos: 4250000,
  fgts: {
    saque_aniversario: true,
    saldo_centavos: 7240000,
    alienado_centavos: 1650000,
    livre_centavos: 5590000,
    multa_centavos: 2890000,
    volta_valeria_em: "2029-01-01",
    paragrafos: [{ texto: "Sai a multa, o saldo não.", base_legal: "Lei 8.036/1990, art. 20-A", link: "https://x.br" }],
  },
  avisos: ["O pagamento deve sair em até 10 dias."],
  calculo: CALCULO,
};

const FOLEGO: Folego = {
  meses: "9.8",
  meses_com_ajustes: "11.3",
  essencial_com_ajustes_centavos: 486000,
  passa_do_teto: false,
  reavaliar_no_mes: 6,
  sai_do_guardado_antes_centavos: 309000,
  sai_do_guardado_depois_centavos: 559000,
  linha: [{ numero: 1, entra_centavos: 250000, sai_centavos: 559000, sobra_no_fim_centavos: 3941000 }],
  calculo: CALCULO,
};

const MATRIZ: MatrizDeDecisoes = {
  meses_hoje: "9.8",
  linhas: [
    {
      tipo: "negocio",
      descricao: "Franquia",
      valor_centavos: 3500000,
      percentual_do_caixa: "82.4",
      liquidez: "Presa no negócio.",
      risco: "Dá para perder tudo.",
      meses_depois: "2.7",
      reducao_na_parcela_centavos: null,
      reducao_estimada: false,
      pede_espera: true,
      alertas: ["A oferta tem prazo curto."],
      perguntas: ["Já recebi a Circular de Oferta?"],
    },
  ],
  espera_ate: "2026-11-13",
  principio: "Primeiro, garantir dinheiro disponível.",
  sem_indicacao: "O PANDORA não indica produto.",
  criterios_para_guardar: "Compare resgate no mesmo dia.",
  calculo: CALCULO,
};

const texto = (t: string | null) => (t ?? "").replace(/ /g, " ");

describe("situação digitada", () => {
  it("preenche só o que está em branco e lê os valores em reais", () => {
    const s = completar({ ...SITUACAO_VAZIA, essencial: "4.860,00" }, DADOS);

    expect([s.essencial, s.seguro, s.parcelas, s.caixa]).toEqual(["4.860,00", "2.500,00", "5", ""]);
    expect(paraAApi(s)).toBe("Informe quanto você tem disponível hoje.");
    expect(paraAApi({ ...s, caixa: "42.500,00" })).toEqual({
      caixa_centavos: 4250000,
      essencial_centavos: 486000,
      parcela_do_seguro_centavos: 250000,
      parcelas_do_seguro: 5,
    });
    expect(paraAApi({ ...s, caixa: "1", seguro: "" })).toBe("Informe o valor da parcela do seguro-desemprego.");
    expect([meses("9.8"), meses("1.0"), meses("0.5")]).toEqual(["9,8 meses", "1 mês", "0,5 mês"]);
  });
});

describe("Transicao", () => {
  beforeEach(() => comSessao());
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("confere a rescisão enviada, mostra a diferença com a lei e leva o dinheiro para o fôlego", async () => {
    const api = simularApi({
      "GET /transicao/dados": () => json(DADOS),
      "POST /rescisao/conferencia": () => json(CONFERENCIA),
    });
    await renderizar(<Transicao />);

    await userEvent.upload(
      screen.getByLabelText("Termo de rescisão (PDF)"),
      new File(["%PDF-1.4"], "trct.pdf", { type: "application/pdf" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Conferir" }));

    expect(await screen.findByText("Diferente")).toBeInTheDocument();
    expect(texto(document.body.textContent)).toContain("R$ 5.760,00 aparecem a menos");
    expect(texto(document.body.textContent)).toContain("No documento: R$ 4.800,00 · Pela conta: R$ 10.560,00");
    expect(screen.getByRole("link", { name: "Lei 12.506/2011, art. 1º" })).toHaveAttribute("target", "_blank");
    const fgts = within(screen.getByRole("list", { name: "Valores do FGTS" })).getAllByRole("listitem");
    expect(texto(fgts[1].textContent)).toContain("R$ 16.500,00");
    const enviado = api.chamadas.find((c) => c.rota === "POST /rescisao/conferencia")!.corpo as FormData;
    expect([...enviado.keys()]).toEqual(["trct"]);

    await userEvent.click(screen.getByRole("button", { name: "Ver quanto o dinheiro dura" }));
    const fluxo = screen.getByRole("form", { name: "Calcular o fôlego" });
    expect(within(fluxo).getByLabelText("Dinheiro disponível hoje (R$)")).toHaveValue("42.500,00");
    expect(within(fluxo).getByLabelText("Parcelas do seguro que ainda vão entrar")).toHaveValue("5");
  });

  it("pede um documento ou os dados antes de enviar", async () => {
    const api = simularApi({ "GET /transicao/dados": () => json(DADOS) });
    await renderizar(<Transicao />);

    await userEvent.click(screen.getByRole("button", { name: "Conferir" }));

    expect(screen.getByRole("alert")).toHaveTextContent("Envie o termo de rescisão");
    expect(api.chamadas.every((c) => c.rota === "GET /transicao/dados")).toBe(true);
  });

  it("calcula o fôlego com os cortes informados", async () => {
    const api = simularApi({
      "GET /transicao/dados": () => json({ ...DADOS, caixa_centavos: 4250000 }),
      "POST /transicao/folego": () => json(FOLEGO),
    });
    await renderizar(<Transicao />);
    await userEvent.click(screen.getByRole("radio", { name: "Fôlego" }));
    const form = screen.getByRole("form", { name: "Calcular o fôlego" });
    await within(form).findByDisplayValue("42.500,00");

    await userEvent.type(within(form).getByLabelText("O que muda (1)"), "plano individual");
    await userEvent.type(within(form).getByLabelText("Economia por mês (1) (R$)"), "730");
    await userEvent.click(within(form).getByRole("button", { name: "Calcular o fôlego" }));

    expect(await screen.findByText("Fôlego: 11,3 meses")).toBeInTheDocument();
    expect(texto(document.body.textContent)).toContain("Reavalie no mês 6");
    expect(api.chamadas.at(-1)!.corpo).toEqual({
      caixa_centavos: 4250000,
      essencial_centavos: 559000,
      parcela_do_seguro_centavos: 250000,
      parcelas_do_seguro: 5,
      ajustes: [{ descricao: "plano individual", economia_centavos: 73000 }],
    });
  });

  it("compara opções com a mesma régua, sem apontar uma", async () => {
    const api = simularApi({
      "GET /transicao/dados": () => json({ ...DADOS, caixa_centavos: 4250000 }),
      "POST /transicao/decisoes": () => json(MATRIZ),
    });
    await renderizar(<Transicao />);
    await userEvent.click(screen.getByRole("radio", { name: "Decisões" }));
    const form = screen.getByRole("form", { name: "Comparar decisões" });
    await within(form).findByDisplayValue("42.500,00");

    await userEvent.selectOptions(within(form).getByLabelText("Tipo"), "com_carencia");
    await userEvent.type(within(form).getByLabelText("Valor (R$)"), "30.000");
    await userEvent.click(within(form).getByRole("button", { name: "Comparar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Na opção 1, informe a carência em meses.");

    await userEvent.type(within(form).getByLabelText("Carência em meses"), "24");
    await userEvent.click(within(form).getByRole("button", { name: "Comparar" }));

    const criterios = within(await screen.findByRole("list", { name: "Critérios de Franquia" }));
    expect(criterios.getByText("2,7 meses")).toBeInTheDocument();
    expect(screen.getByText("Espere antes de decidir")).toBeInTheDocument();
    expect(texto(document.body.textContent)).toContain("antes de 13/11/2026");
    expect(screen.getByText(MATRIZ.sem_indicacao)).toBeInTheDocument();
    expect(api.chamadas.at(-1)!.corpo).toMatchObject({
      opcoes: [{ tipo: "com_carencia", valor_centavos: 3000000, carencia_meses: 24 }],
    });
  });

  it("segue em branco quando não há autorização para ler os dados", async () => {
    simularApi({ "GET /transicao/dados": () => json({ title: "Falta consentimento" }, 403) });
    await renderizar(<Transicao />);
    await userEvent.click(screen.getByRole("radio", { name: "Fôlego" }));

    const form = screen.getByRole("form", { name: "Calcular o fôlego" });
    expect(within(form).getByLabelText("Despesas essenciais por mês (R$)")).toHaveValue("");
  });
});
