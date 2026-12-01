import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APOSTAS, comSessao, CONFERENCIA, json, simularApi, TRAVA } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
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
