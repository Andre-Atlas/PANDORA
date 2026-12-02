import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { comSessao, json, PREVISAO, RESERVA, SEM_DADOS, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Metas } from "./Metas";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/inicio/metas", useRouter: () => navegacao }));

beforeEach(() => {
  localStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

const PERGUNTA = {
  id: "objetivo",
  dimensao: "objetivos",
  enunciado: "Para que é este dinheiro?",
  opcoes: [{ id: "emergencia", texto: "Para imprevistos" }],
};

const api = (extras: Parameters<typeof simularApi>[0] = {}) =>
  simularApi({
    "GET /reserva": () => json(RESERVA),
    "GET /previsao": () => json(PREVISAO),
    "GET /orcamento/piso": SEM_DADOS,
    "GET /metas": () => json([]),
    "GET /cartoes": () => json({ cartoes: [], contas_para_cadastrar: [] }),
    "GET /casal": () =>
      json({
        situacao: "sem_painel",
        consentimento_ativo: false,
        seu_nome: null,
        com: null,
        convite_expira_em: null,
        aparece: [],
        nao_aparece: "",
        deducao: "",
        minhas_metas: [],
        metas: [],
        saldo: null,
        sem_saldo: [],
        calculo: null,
      }),
    "GET /suitability/perguntas": () => json([PERGUNTA]),
    "GET /suitability": () => json({ title: "x", status: 404 }, 404),
    ...extras,
  });

describe("Metas e previsão", () => {
  it("mostra a reserva e a previsão da API, e o que falta para o piso", async () => {
    api();
    await renderizar(<Metas />);
    expect(await screen.findByText(/^R\$\s500,00$/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "1 mês: 53% cheia" })).toBeInTheDocument();
    expect(await screen.findByText("Sem furo de caixa previsto")).toBeInTheDocument();
    expect(screen.getByText(/ficar negativo: 8%/)).toBeInTheDocument();
    expect(await screen.findByText(/informe sua renda no perfil/)).toBeInTheDocument();
  });

  it("diz o dia, o valor e a causa do furo, as parcelas do mês que vem e os dias protegidos", async () => {
    const simulada = api({
      "GET /previsao": () =>
        json({
          ...PREVISAO,
          saldo_informado: true,
          dia_do_furo: "2026-12-10",
          alerta_furo: "O saldo pode ficar negativo.",
          furo: {
            data: "2026-12-10",
            falta_centavos: 62000,
            dias_de_antecedencia: 9,
            causas: [{ descricao: "PAGTO FATURA CARTAO", valor_centavos: 130000, data: "2026-12-10" }],
          },
        }),
      "GET /orcamento/piso": () =>
        json({
          meses: ["2026-10", "2026-11"],
          piso_centavos: 200000,
          tipica_centavos: 250000,
          essencial_centavos: 150000,
          disponivel_no_piso_centavos: 50000,
          sobra_dos_meses_bons_centavos: 50000,
          calculo: RESERVA.calculo,
        }),
      "GET /orcamento/parcelas": () =>
        json({
          mes: "2027-01",
          total_centavos: 136000,
          piso_centavos: 200000,
          percentual_do_piso: "68.0",
          itens: [{ descricao: "LOJA", valor_centavos: 136000, parcela: 6, total: 10, origem: "extrato" }],
          calculo: RESERVA.calculo,
        }),
      "POST /metas": () => json({}, 201),
    });
    await renderizar(<Metas />);
    expect(await screen.findByText(/Falta cerca de/)).toHaveTextContent(/R\$\s620,00 em .*daqui a 9 dias/);
    expect(screen.getByText("PAGTO FATURA CARTAO")).toBeInTheDocument();
    expect(await screen.findByText(/já estão comprometidos/)).toHaveTextContent(/68% da renda de um mês fraco/);
    expect(screen.getByText(/de gastos essenciais protegidos/)).toHaveTextContent("15 dias");
    await userEvent.click(screen.getByRole("button", { name: /Separar R\$\s620,00/ }));
    expect(await screen.findByText(/Anotado em Metas/)).toBeInTheDocument();
    expect(simulada.chamadas.find((c) => c.rota === "POST /metas")?.corpo).toMatchObject({ alvo_centavos: 62000 });
  });

  it("lista as faturas previstas e cadastra o fechamento de um cartão", async () => {
    const simulada = api({
      "GET /previsao": () =>
        json({
          ...PREVISAO,
          faturas: [
            {
              cartao_id: "c1",
              apelido: "Nubank",
              fechamento: "2026-12-05",
              vencimento: "2026-12-12",
              lancado_centavos: 40000,
              estimado_centavos: 20000,
              valor_centavos: 60000,
            },
          ],
        }),
      "GET /cartoes": () =>
        json({
          cartoes: [
            {
              id: "c1",
              apelido: "Nubank",
              conta_id: "cartao-1",
              dia_fechamento: 5,
              dia_vencimento: 12,
              criado_em: "2026-11-01T10:00:00Z",
            },
          ],
          contas_para_cadastrar: [{ conta_id: "cartao-2", lancamentos: 7 }],
        }),
      "POST /cartoes": () => json({}, 201),
    });
    await renderizar(<Metas />);
    expect(await screen.findByText(/Faturas de cartão na previsão \(1\)/)).toBeInTheDocument();
    expect(await screen.findByText(/Fecha no dia 5 e vence no dia 12/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Nome do cartão"), "Itaú");
    await userEvent.type(screen.getByLabelText("Dia em que a fatura fecha"), "20");
    await userEvent.type(screen.getByLabelText("Dia em que a fatura vence"), "28");
    await userEvent.click(screen.getByRole("button", { name: "Salvar cartão" }));
    await vi.waitFor(() =>
      expect(simulada.chamadas.find((c) => c.rota === "POST /cartoes")?.corpo).toEqual({
        apelido: "Itaú",
        conta_id: "cartao-2",
        dia_fechamento: 20,
        dia_vencimento: 28,
      }),
    );
  });

  it("não envia um cartão com dia fora do mês", async () => {
    const simulada = api({
      "GET /cartoes": () => json({ cartoes: [], contas_para_cadastrar: [{ conta_id: "cartao-2", lancamentos: 7 }] }),
    });
    await renderizar(<Metas />);
    await userEvent.type(await screen.findByLabelText("Nome do cartão"), "Itaú");
    await userEvent.type(screen.getByLabelText("Dia em que a fatura fecha"), "40");
    await userEvent.type(screen.getByLabelText("Dia em que a fatura vence"), "28");
    await userEvent.click(screen.getByRole("button", { name: "Salvar cartão" }));
    expect(await screen.findByText(/dias entre 1 e 31/)).toBeInTheDocument();
    expect(simulada.chamadas.some((c) => c.rota === "POST /cartoes")).toBe(false);
  });

  it("pede outro horizonte à API", async () => {
    const simulada = api();
    await renderizar(<Metas />);
    await screen.findByText("Sem furo de caixa previsto");
    await userEvent.click(screen.getByRole("radio", { name: "90 dias" }));
    await screen.findByText("Sem furo de caixa previsto");
    expect(simulada.pedidos.filter((p) => p.rota === "GET /previsao").at(-1)?.busca).toBe("?horizonte=90");
  });

  it("simula com as taxas do Banco Central e mostra o aviso educativo", async () => {
    const simulada = api({
      "POST /reserva/simulacao": () =>
        json({
          meses: 12,
          aportado_centavos: 600000,
          classes: [
            {
              classe: "poupanca",
              nome: "Poupança",
              garantia: "Cobertura do FGC",
              taxa_mensal_percentual: "0.5",
              bruto_centavos: 620000,
              imposto_centavos: 0,
              liquido_centavos: 620000,
              poder_de_compra_centavos: null,
            },
          ],
          inflacao_anual_percentual: null,
          avisos: ["Taxas passadas não garantem as futuras."],
          calculo: RESERVA.calculo,
        }),
    });
    await renderizar(<Metas />);
    const formulario = screen.getByRole("form", { name: "Simular a reserva" });
    await userEvent.type(within(formulario).getByLabelText("Aporte por mês (R$)"), "500");
    await userEvent.click(within(formulario).getByRole("button", { name: /Comparar/ }));
    const resultado = await screen.findByRole("region", { name: "Resultado da simulação" });
    expect(resultado).toHaveTextContent("Poupança");
    expect(resultado).toHaveTextContent(/6\.200,00/);
    expect(simulada.chamadas.find((c) => c.rota === "POST /reserva/simulacao")?.corpo).toEqual({
      aporte_mensal_centavos: 50000,
      meses: 12,
    });
  });

  it("envia as respostas do questionário", async () => {
    const resultado = {
      perfil: "conservador",
      explicacao: "Prioridade para segurança.",
      motivos: [],
      aviso: "Conteúdo educativo.",
      versao: "2026-11",
      respondido_em: "2026-12-01T10:00:00Z",
    };
    let respondido = false;
    const simulada = api({
      "GET /suitability": () => (respondido ? json(resultado) : json({ title: "x", status: 404 }, 404)),
      "POST /suitability": () => {
        respondido = true;
        return json(resultado);
      },
    });
    await renderizar(<Metas />);
    await userEvent.click(await screen.findByRole("button", { name: "Responder" }));
    await userEvent.click(screen.getByRole("radio", { name: "Para imprevistos" }));
    await userEvent.click(screen.getByRole("button", { name: /Ver meu perfil/ }));
    expect(await screen.findByText("Conservador")).toBeInTheDocument();
    expect(simulada.chamadas.find((c) => c.rota === "POST /suitability")?.corpo).toEqual({
      respostas: { objetivo: "emergencia" },
    });
  });
});
