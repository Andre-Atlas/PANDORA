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
