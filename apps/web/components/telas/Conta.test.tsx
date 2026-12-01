import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { lerToken } from "@/lib/conta/sessao";
import { comSessao, CONSENTIMENTO, json, simularApi, USUARIO } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Conta } from "./Conta";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/inicio/conta", useRouter: () => navegacao }));

beforeEach(() => {
  navegacao.replace.mockClear();
  localStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

const semConteudo = () => new Response(null, { status: 204 });

describe("Minha conta", () => {
  const api = (extras: Parameters<typeof simularApi>[0] = {}) =>
    simularApi({
      "GET /eu": () => json(USUARIO),
      "GET /perfil": () => json({ renda_mensal_centavos: 285000, tipo_renda: "fixa" }),
      "GET /consentimentos": () => json([CONSENTIMENTO]),
      ...extras,
    });

  it("grava os números em centavos; campo vazio apaga", async () => {
    const simulada = api({ "PATCH /perfil": () => json({}) });
    await renderizar(<Conta />);
    const renda = await screen.findByLabelText("Renda de um mês comum (R$)");
    expect(renda).toHaveValue("2850,00");
    await userEvent.clear(renda);
    await userEvent.type(screen.getByLabelText("Saldo na conta hoje (R$)"), "1.200,50");
    await userEvent.click(screen.getByRole("button", { name: /Salvar/ }));
    expect(await screen.findByText("Salvo.")).toBeInTheDocument();
    expect(simulada.chamadas.find((c) => c.rota === "PATCH /perfil")?.corpo).toEqual({
      tipo_renda: "fixa",
      renda_mensal_centavos: null,
      gasto_essencial_centavos: null,
      reserva_centavos: null,
      saldo_atual_centavos: 120050,
    });
  });

  it("revoga a autorização depois de confirmar", async () => {
    let ativo = true;
    api({
      "GET /consentimentos": () => json([{ ...CONSENTIMENTO, ativo }]),
      "POST /consentimentos/c-1/revogacao": () => {
        ativo = false;
        return json({ ...CONSENTIMENTO, ativo });
      },
    });
    await renderizar(<Conta />);
    await userEvent.click(await screen.findByRole("button", { name: "Revogar a autorização" }));
    await userEvent.click(screen.getByRole("button", { name: "Revogar" }));
    expect(await screen.findByText("Nenhuma autorização ativa.")).toBeInTheDocument();
  });

  it("apaga tudo só no segundo toque e encerra a sessão", async () => {
    const simulada = api({ "DELETE /eu/dados": semConteudo });
    await renderizar(<Conta />);
    await userEvent.click(screen.getByRole("button", { name: "Apagar minha conta e meus dados" }));
    expect(simulada.chamadas.map((c) => c.rota)).not.toContain("DELETE /eu/dados");
    await userEvent.click(screen.getByRole("button", { name: "Apagar tudo" }));
    await waitFor(() => expect(navegacao.replace).toHaveBeenCalledWith("/"));
    expect(lerToken()).toBeNull();
  });

  it("sai da conta mesmo se a API não responder", async () => {
    api({ "DELETE /auth/sessoes/atual": () => json({ title: "x", status: 500 }, 500) });
    await renderizar(<Conta />);
    await userEvent.click(screen.getByRole("button", { name: "Sair da conta" }));
    await waitFor(() => expect(navegacao.replace).toHaveBeenCalledWith(ROTA_ENTRAR));
    expect(lerToken()).toBeNull();
  });
});
