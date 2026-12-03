import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { comSessao, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { CartaoOpenFinance } from "./CartaoOpenFinance";

const tela = vi.hoisted(() => ({ abrir: vi.fn() }));
vi.mock("@/lib/openFinance/tela", async (importarOriginal) => ({
  ...(await importarOriginal<typeof import("@/lib/openFinance/tela")>()),
  abrirTelaDoBanco: tela.abrir,
}));

const CONEXAO = {
  id: "c-1",
  item_id: "i-1",
  instituicao: "MeuPluggy",
  ambiente_de_testes: false,
  status: "atualizada",
  criada_em: "2026-11-10T12:00:00Z",
  sincronizada_em: "2026-11-10T12:05:00Z",
  transacoes_importadas: 12,
  avisos: [],
};

const problema = (status: number) =>
  json({ type: "urn:pandora:erro:x", title: "O banco pede que você autorize de novo.", status }, status);

beforeEach(() => {
  comSessao();
  tela.abrir.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("CartaoOpenFinance: atualizar", () => {
  it("pede a busca nova direto à API, sem abrir a tela da Pluggy", async () => {
    const api = simularApi({
      "GET /open-finance/conexoes": () => json([CONEXAO]),
      "POST /open-finance/conexoes/c-1/atualizacao": () => json({ ...CONEXAO, status: "sincronizando" }, 202),
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Atualizar" }));

    await waitFor(() => expect(api.chamadas.map((c) => c.rota)).toContain("POST /open-finance/conexoes/c-1/atualizacao"));
    expect(tela.abrir).not.toHaveBeenCalled();
  });

  it("só abre a tela da Pluggy quando o banco pede que a pessoa autorize de novo", async () => {
    simularApi({
      "GET /open-finance/conexoes": () => json([CONEXAO]),
      "POST /open-finance/conexoes/c-1/atualizacao": () => problema(409),
      "POST /open-finance/token": () => json({ token: "t-1" }),
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Atualizar" }));

    await waitFor(() => expect(tela.abrir).toHaveBeenCalledTimes(1));
    expect(tela.abrir.mock.calls[0][0]).toMatchObject({ token: "t-1", itemId: "i-1" });
  });

  it("mostra o motivo que a tela da Pluggy devolve, em português", async () => {
    simularApi({
      "GET /open-finance/conexoes": () => json([]),
      "POST /open-finance/token": () => json({ token: "t-1" }),
    });
    tela.abrir.mockImplementation(async ({ aoFalhar }: { aoFalhar: (m: string) => void }) => {
      aoFalhar("O navegador bloqueou a janela do banco. Libere os pop-ups deste site e tente de novo.");
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Conectar um banco" }));
    expect(await screen.findByText(/bloqueou a janela do banco/)).toBeInTheDocument();
  });

  it("erro de outro tipo ao atualizar aparece na tela, sem abrir a Pluggy", async () => {
    simularApi({
      "GET /open-finance/conexoes": () => json([CONEXAO]),
      "POST /open-finance/conexoes/c-1/atualizacao": () => json({ title: "Fora do ar" }, 503),
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Atualizar" }));
    expect(await screen.findByText(/Tente de novo em instantes/)).toBeInTheDocument();
    expect(tela.abrir).not.toHaveBeenCalled();
  });
});
