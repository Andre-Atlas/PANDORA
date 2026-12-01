import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APOSTAS, comSessao, CONFERENCIA, json, simularApi, TRAVA } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import type { CompraEmEspera } from "@/lib/api/tipos";
import { Guardiao, ROTA_VERIFICACAO } from "./Guardiao";
import { Verificacao } from "./Verificacao";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/guardiao", useRouter: () => navegacao }));

beforeEach(() => {
  navegacao.push.mockClear();
  localStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

describe("Guardião", () => {
  const api = (extras: Parameters<typeof simularApi>[0] = {}) =>
    simularApi({
      "GET /apostas": () => json(APOSTAS),
      "GET /atipicos": () => json([]),
      "GET /travas": () => json([]),
      ...extras,
    });

  async function abrirApostas() {
    await renderizar(<Guardiao />);
    await userEvent.click(screen.getByRole("radio", { name: "Apostas" }));
  }

  it("abre a verificação de documentos pela aba Golpes", async () => {
    await renderizar(<Guardiao />);
    await userEvent.click(screen.getByRole("button", { name: /Verificar boleto, Pix ou print/ }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_VERIFICACAO);
  });

  it("mostra os números das apostas calculados pela API, com o guia e o apoio", async () => {
    api();
    await abrirApostas();
    expect(await screen.findByText(/^R\$\s350,00$/)).toBeInTheDocument();
    expect(screen.getByText(/^3 \(R\$\s300,00\)$/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Autoexclusão das apostas/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Precisa de apoio agora/ })).toBeInTheDocument();
  });

  it("sem apostas, não inventa um retrato", async () => {
    api({ "GET /apostas": () => json({ ...APOSTAS, quantidade: 0 }) });
    await abrirApostas();
    expect(await screen.findByRole("heading", { name: "Nenhuma aposta encontrada" })).toBeInTheDocument();
  });

  it("mostra o dia da semana que mais pesa e o que saiu depois da proibição", async () => {
    api({
      "GET /apostas": () => json({ ...APOSTAS, depois_da_proibicao: 2, depois_da_proibicao_centavos: 15000 }),
    });
    await abrirApostas();
    expect(await screen.findByText(/O dia em que mais saiu/)).toHaveTextContent("quarta");
    expect(screen.getByText(/Desde a proibição/)).toHaveTextContent(/2 envios, R\$\s150,00/);
  });

  const SOBRA = {
    folga_centavos: 100000,
    parcelas_centavos: 20000,
    metas_centavos: 0,
    livre_centavos: 80000,
  };
  const COMPRA: CompraEmEspera = {
    id: "c-1",
    descricao: "Fone de ouvido",
    valor_centavos: 30000,
    criada_em: "2026-11-08T22:00:00-03:00",
    libera_em: "2026-11-10T22:00:00-03:00",
    situacao: "liberada",
    decidida_em: null,
    cabe_no_mes: true,
    tipo: "compra",
    parcela_centavos: null,
    meses: null,
    quita: [],
    impacto: null,
  };
  const OFERTA: CompraEmEspera = {
    ...COMPRA,
    id: "c-2",
    descricao: "Empréstimo no aplicativo",
    valor_centavos: 300000,
    cabe_no_mes: false,
    tipo: "credito",
    parcela_centavos: 95000,
    meses: 4,
    impacto: {
      divida_hoje_centavos: 400000,
      divida_depois_centavos: 700000,
      parcelas_hoje_centavos: 20000,
      parcelas_depois_centavos: 115000,
      total_a_pagar_centavos: 380000,
      custo_centavos: 80000,
      juros_mensal_percentual: "10.12",
      livre_no_mes_centavos: -15000,
      quitado_centavos: 0,
    },
  };

  it("anota uma compra, mostra a que já esperou 48 horas e registra a desistência", async () => {
    let itens = [COMPRA];
    const simulada = api({
      "GET /impulso": () =>
        json({
          semana: { desde: "2026-11-05", ate: "2026-11-11", total_centavos: 12000, media_semanal_centavos: 9000 },
          noite: {
            meses: ["2026-10"],
            quantidade: 2,
            total_centavos: 94000,
            media_mensal_centavos: 94000,
            dias_da_semana: [{ dia: 3, quantidade: 2, valor_centavos: 94000, percentual: "100.0" }],
            com_horario: 10,
            sem_horario: 0,
          },
          calculo: { fonte: "motor_deterministico", entradas: [] },
        }),
      "GET /compras-em-espera": () =>
        json({ itens, sobra: SOBRA, calculo: { fonte: "motor_deterministico", entradas: [] } }),
      "POST /compras-em-espera": () => json(COMPRA, 201),
      "PATCH /compras-em-espera/c-1": () => {
        itens = [{ ...COMPRA, situacao: "desistida", decidida_em: "2026-11-11T10:00:00-03:00" }];
        return json(itens[0]);
      },
    });
    await renderizar(<Guardiao />);
    await userEvent.click(screen.getByRole("radio", { name: "Compras" }));

    expect(await screen.findByText(/o valor cabe no mês/)).toBeInTheDocument();
    expect(await screen.findByText(/A noite que mais pesa/)).toHaveTextContent(/R\$\s940,00.*quinta/);

    await userEvent.type(screen.getByLabelText("O que você quer comprar"), "Tênis");
    await userEvent.type(screen.getByLabelText("Preço (R$)"), "250");
    await userEvent.click(screen.getByRole("button", { name: "Esperar 48 horas" }));
    await waitFor(() =>
      expect(simulada.chamadas.find((c) => c.rota === "POST /compras-em-espera")?.corpo).toEqual({
        descricao: "Tênis",
        valor_centavos: 25000,
      }),
    );

    await userEvent.click(await screen.findByRole("button", { name: "Desisti" }));
    expect(await screen.findByText(/você desistiu/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Comprei" })).not.toBeInTheDocument();
  });

  it("mostra como a dívida ficaria antes do crédito novo e anota outra oferta", async () => {
    const divida = { id: "d-1", credor: "Banco A", saldo_centavos: 100000 };
    const simulada = api({
      "GET /impulso": () => json({ semana: null, noite: null, calculo: { fonte: "motor_deterministico", entradas: [] } }),
      "GET /compras-em-espera": () =>
        json({ itens: [OFERTA], sobra: SOBRA, calculo: { fonte: "motor_deterministico", entradas: [] } }),
      "GET /dividas": () => json([divida]),
      "POST /compras-em-espera": () => json(OFERTA, 201),
    });
    await renderizar(<Guardiao />);
    await userEvent.click(screen.getByRole("radio", { name: "Compras" }));

    const tabela = await screen.findByRole("table", { name: "Como fica com este crédito" });
    const linha = (nome: RegExp) => within(tabela).getByRole("row", { name: nome }).textContent?.replace(/\u00a0/g, " ");
    expect(linha(/Dívida total/)).toContain("R$ 4.000,00R$ 7.000,00");
    expect(linha(/Parcelas por mês/)).toContain("R$ 200,00R$ 1.150,00");
    expect(screen.getByText(/paga R\$\s3\.800,00 em 4 meses/)).toHaveTextContent(/R\$\s800,00 a mais/);
    expect(screen.getByRole("note", { name: "Parcela acima do que sobra" })).toHaveTextContent(/R\$\s150,00/);
    expect(screen.getByText(/o mês não comporta a parcela/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aceitei" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Comprei" })).not.toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Quem ofereceu ou para quê"), "Cartão da loja");
    await userEvent.type(screen.getByLabelText("Quanto você receberia (R$)"), "1.500");
    await userEvent.type(screen.getByLabelText("Valor da parcela (R$)"), "180");
    await userEvent.type(screen.getByLabelText("Número de parcelas (meses)"), "10");
    await userEvent.click(screen.getByRole("checkbox", { name: /Banco A/ }));
    await userEvent.click(screen.getByRole("button", { name: "Esperar 24 horas" }));
    await waitFor(() =>
      expect(simulada.chamadas.find((c) => c.rota === "POST /compras-em-espera")?.corpo).toEqual({
        descricao: "Cartão da loja",
        tipo: "credito",
        valor_centavos: 150000,
        parcela_centavos: 18000,
        meses: 10,
        quita: ["d-1"],
      }),
    );
  });

  it("liga a trava na API e mostra a espera para desligar", async () => {
    let travas: (typeof TRAVA)[] = [];
    const simulada = api({
      "GET /travas": () => json(travas),
      "POST /travas": () => {
        travas = [TRAVA];
        return json(TRAVA, 201);
      },
      "POST /travas/tr-1/desligamento": () => {
        travas = [{ ...TRAVA, situacao: "desligando", desliga_em: "2026-12-03T10:00:00-03:00" }];
        return json(travas[0]);
      },
    });
    await abrirApostas();
    const pausa = await screen.findByRole("switch", { name: /Pausa noturna/ });
    expect(pausa).toHaveAttribute("aria-checked", "false");

    await userEvent.click(pausa);
    await waitFor(() => expect(pausa).toHaveAttribute("aria-checked", "true"));
    expect(simulada.chamadas.find((c) => c.rota === "POST /travas")?.corpo).toEqual({
      tipo: "pausa_noturna",
      resfriamento_horas: 48,
      inicio: "23:00",
      fim: "03:00",
    });

    await userEvent.click(pausa);
    expect(await screen.findByText(/Desliga em/)).toBeInTheDocument();
    expect(pausa).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("button", { name: "Manter ligada" })).toBeInTheDocument();
  });
});

describe("Verificação", () => {
  it("pede ao menos um documento", async () => {
    const api = simularApi({});
    await renderizar(<Verificacao />);
    await userEvent.click(screen.getByRole("button", { name: /Conferir/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("Envie um arquivo");
    expect(api.chamadas).toEqual([]);
  });

  it("envia a linha digitável e mostra o veredito, o roteiro do MED e leva o foco a ele", async () => {
    const api = simularApi({ "POST /verificacoes": () => json(CONFERENCIA) });
    await renderizar(<Verificacao />);
    await userEvent.type(screen.getByLabelText("Linha digitável do boleto"), "34191790010104351004791020150008291070026000");
    await userEvent.click(screen.getByRole("button", { name: /Conferir/ }));

    expect(await screen.findByRole("heading", { name: "PARE!" })).toHaveFocus();
    expect(screen.getByText("O boleto aponta para outro banco.")).toBeInTheDocument();
    expect(screen.getByText(/Os dígitos da linha não conferem/)).toBeInTheDocument();
    expect(screen.getByText("1. Acione o MED no seu banco.")).toBeInTheDocument();
    const corpo = api.chamadas[0].corpo as FormData;
    expect([...corpo.keys()]).toEqual(["linha_digitavel"]);
  });

  it("sem indícios nunca soa como aval", async () => {
    simularApi({
      "POST /verificacoes": () =>
        json({ ...CONFERENCIA, veredito: "sem_indicios", motivos: [], sinais: [], roteiro_med: [], boleto: null }),
    });
    await renderizar(<Verificacao />);
    await userEvent.type(screen.getByLabelText("Pix copia e cola"), "000201");
    await userEvent.click(screen.getByRole("button", { name: /Conferir/ }));
    expect(await screen.findByRole("heading", { name: "Não achei sinais de golpe" })).toBeInTheDocument();
    expect(screen.getByText(/Isso não é um aval/)).toBeInTheDocument();
    expect(screen.queryByText("PARE!")).not.toBeInTheDocument();
  });
});
