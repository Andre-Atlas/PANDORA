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

const SERVIDOR = { configurada: true, origem: "servidor", client_id_dica: null, atualizada_em: null };

describe("CartaoOpenFinance: atualizar", () => {
  it("avisa antes de conectar que a busca é automática e o documento não é guardado", async () => {
    simularApi({
      "GET /open-finance/conexoes": () => json([]),
      "GET /open-finance/credenciais": () => json(SERVIDOR),
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    expect(screen.getByText(/busca lançamentos novos sozinho, em geral a cada 6 horas/)).toBeInTheDocument();
    expect(screen.getByText(/CPF ou CNPJ .* não é guardado/)).toBeInTheDocument();
  });

  it("pede a busca nova direto à API, sem abrir a tela da Pluggy", async () => {
    const api = simularApi({
      "GET /open-finance/conexoes": () => json([CONEXAO]),
      "GET /open-finance/credenciais": () => json(SERVIDOR),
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
      "GET /open-finance/credenciais": () => json(SERVIDOR),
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
      "GET /open-finance/credenciais": () => json(SERVIDOR),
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
      "GET /open-finance/credenciais": () => json(SERVIDOR),
      "POST /open-finance/conexoes/c-1/atualizacao": () => json({ title: "Fora do ar" }, 503),
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Atualizar" }));
    expect(await screen.findByText(/Tente de novo em instantes/)).toBeInTheDocument();
    expect(tela.abrir).not.toHaveBeenCalled();
  });
});

describe("CartaoOpenFinance: credenciais pessoais", () => {
  it("permite salvar (enviando payload limpo), remover e limpar campos ao fechar", async () => {
    let pessoal = false;
    const api = simularApi({
      "GET /open-finance/conexoes": () => json([]),
      "GET /open-finance/credenciais": () =>
        json(
          pessoal
            ? { configurada: true, origem: "pessoal", client_id_dica: "1234…7890", atualizada_em: "2026-12-03T12:00:00Z" }
            : SERVIDOR,
        ),
      "PUT /open-finance/credenciais": () => {
        pessoal = true;
        return json({
          configurada: true,
          origem: "pessoal",
          client_id_dica: "1234…7890",
          atualizada_em: "2026-12-03T12:00:00Z",
        });
      },
      "DELETE /open-finance/credenciais": () => {
        pessoal = false;
        return new Response(null, { status: 204 });
      },
    });

    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    expect(await screen.findByText(/Usando a conta Pluggy do servidor/)).toBeInTheDocument();

    const botaoConfig = screen.getByRole("button", { name: "Usar minha conta Pluggy pessoal" });
    expect(botaoConfig).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(botaoConfig);
    expect(screen.getByRole("button", { name: "Fechar chaves Pluggy" })).toHaveAttribute("aria-expanded", "true");

    await userEvent.type(screen.getByLabelText("Client ID da Pluggy"), "  1234567890123  ");
    await userEvent.type(screen.getByLabelText("Client Secret da Pluggy"), "  segredo-teste{Enter}");

    expect(await screen.findByText(/Usando sua conta Pluggy pessoal \(1234…7890\)/)).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "PUT /open-finance/credenciais")?.corpo).toEqual({
      client_id: "1234567890123",
      client_secret: "segredo-teste",
    });

    await userEvent.click(screen.getByRole("button", { name: "Usar minha conta Pluggy pessoal" }));
    await userEvent.click(screen.getByRole("button", { name: "Remover chaves pessoais" }));
    expect(await screen.findByText(/Usando a conta Pluggy do servidor/)).toBeInTheDocument();
    expect(api.chamadas.map((c) => c.rota)).toContain("DELETE /open-finance/credenciais");

    // Fechar limpa segredo digitado
    await userEvent.type(screen.getByLabelText("Client Secret da Pluggy"), "rascunho");
    await userEvent.click(screen.getByRole("button", { name: "Fechar chaves Pluggy" }));
    await userEvent.click(screen.getByRole("button", { name: "Usar minha conta Pluggy pessoal" }));
    expect(screen.getByLabelText("Client Secret da Pluggy")).toHaveValue("");
  });

  it("valida campos vazios e exibe erro da API dentro do formulário", async () => {
    simularApi({
      "GET /open-finance/conexoes": () => json([]),
      "GET /open-finance/credenciais": () =>
        json({ configurada: false, origem: "nenhuma", client_id_dica: null, atualizada_em: null }),
      "PUT /open-finance/credenciais": () => json({ title: "Chaves inválidas" }, 422),
    });

    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    expect(await screen.findByText(/Configure sua conta Pluggy pessoal abaixo/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Usar minha conta Pluggy pessoal" }));
    await userEvent.click(screen.getByRole("button", { name: "Salvar chaves pessoais" }));
    expect(await screen.findByText(/Informe o Client ID e o Client Secret da Pluggy/)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Client ID da Pluggy"), "cid-invalido-123");
    await userEvent.type(screen.getByLabelText("Client Secret da Pluggy"), "segredo");
    await userEvent.click(screen.getByRole("button", { name: "Salvar chaves pessoais" }));
    expect(await screen.findByText(/Chaves inválidas/)).toBeInTheDocument();
  });

  it("sem chave nenhuma, conectar abre o formulário de chaves em vez de pedir o token", async () => {
    const api = simularApi({
      "GET /open-finance/conexoes": () => json([]),
      "GET /open-finance/credenciais": () =>
        json({ configurada: false, origem: "nenhuma", client_id_dica: null, atualizada_em: null }),
    });
    await renderizar(<CartaoOpenFinance onMudanca={() => undefined} />);
    await screen.findByText(/Configure sua conta Pluggy pessoal abaixo/);

    await userEvent.click(screen.getByRole("button", { name: "Conectar um banco" }));

    expect(await screen.findByText(/salve primeiro o Client ID e o Client Secret/)).toBeInTheDocument();
    expect(screen.getByLabelText("Client ID da Pluggy")).toBeInTheDocument();
    expect(api.chamadas.map((c) => c.rota)).not.toContain("POST /open-finance/token");
    expect(tela.abrir).not.toHaveBeenCalled();
  });
});
