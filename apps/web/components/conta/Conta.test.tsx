import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTA_COMECAR } from "@/components/abertura/Abertura";
import { ROTA_DEPOIS_DAS_PERGUNTAS } from "@/components/abertura/Perguntas";
import { CHAVE_CONSENTIMENTO_PENDENTE, lerToken } from "@/lib/conta/sessao";
import { CHAVE_COMPARTILHADO } from "@/lib/guardiao/compartilhado";
import { ROTA_CONFERIR_LOJA } from "@/lib/navegacao";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";
import { comSessao, CONSENTIMENTO, json, SESSAO, simularApi, USUARIO } from "@/test/apiFalsa";
import { Entrar } from "./Entrar";
import { PortaoConta, ROTA_ENTRAR } from "./PortaoConta";

const navegacao = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/entrar",
  useRouter: () => navegacao,
}));

beforeEach(() => {
  navegacao.replace.mockClear();
  navegacao.push.mockClear();
  localStorage.clear();
  sessionStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

describe("PortaoConta", () => {
  const tela = () =>
    render(
      <PortaoConta>
        <p>Tela do app</p>
      </PortaoConta>,
    );

  it("manda para /entrar quem não tem sessão", () => {
    tela();
    expect(navegacao.replace).toHaveBeenCalledWith(ROTA_ENTRAR);
    expect(screen.queryByText("Tela do app")).not.toBeInTheDocument();
  });

  it("com sessão, deixa passar", () => {
    comSessao();
    tela();
    expect(screen.getByText("Tela do app")).toBeInTheDocument();
    expect(navegacao.replace).not.toHaveBeenCalled();
  });
});

describe("Entrar", () => {
  async function renderizar() {
    render(
      <PandoraProvider>
        <Entrar />
      </PandoraProvider>,
    );
    await screen.findByRole("heading", { name: "Crie a sua conta" });
  }

  async function preencher(email: string, senha: string) {
    await userEvent.type(screen.getByLabelText("E-mail"), email);
    await userEvent.type(screen.getByLabelText("Senha"), senha);
  }

  it("mostra e oculta a senha digitada", async () => {
    await renderizar();
    const senha = screen.getByLabelText("Senha");
    await userEvent.type(senha, "senha-segura-1");
    expect(senha).toHaveAttribute("type", "password");

    await userEvent.click(screen.getByRole("button", { name: "Mostrar senha" }));
    expect(senha).toHaveAttribute("type", "text");
    expect(senha).toHaveValue("senha-segura-1");

    await userEvent.click(screen.getByRole("button", { name: "Ocultar senha" }));
    expect(senha).toHaveAttribute("type", "password");
  });

  it("cria a conta, entra e registra o aceite dado nas perguntas", async () => {
    sessionStorage.setItem(CHAVE_CONSENTIMENTO_PENDENTE, "1");
    const api = simularApi({
      "POST /auth/cadastro": () => json(USUARIO, 201),
      "POST /auth/sessoes": () => json(SESSAO, 201),
      "GET /consentimentos": () => json([]),
      "POST /consentimentos": () => json(CONSENTIMENTO, 201),
    });
    await renderizar();
    await preencher("carla@exemplo.com", "senha-segura-1");
    await userEvent.click(screen.getByRole("button", { name: /Criar e entrar/ }));

    await waitFor(() => expect(navegacao.replace).toHaveBeenCalledWith(ROTA_DEPOIS_DAS_PERGUNTAS));
    expect(api.chamadas.map((c) => c.rota)).toEqual([
      "POST /auth/cadastro",
      "POST /auth/sessoes",
      "GET /consentimentos",
      "POST /consentimentos",
    ]);
    expect(api.chamadas[0].corpo).toEqual({ email: "carla@exemplo.com", senha: "senha-segura-1" });
    expect(lerToken()).toBe(SESSAO.token);
    expect(sessionStorage.getItem(CHAVE_CONSENTIMENTO_PENDENTE)).toBeNull();
  });

  it("quem compartilhou um anúncio e precisou entrar volta para a conferência", async () => {
    sessionStorage.setItem(CHAVE_COMPARTILHADO, JSON.stringify({ link: "https://loja.exemplo", texto: "" }));
    simularApi({
      "POST /auth/sessoes": () => json(SESSAO, 201),
      "GET /consentimentos": () => json([CONSENTIMENTO]),
    });
    await renderizar();
    await userEvent.click(screen.getByRole("radio", { name: "Já tenho conta" }));
    await preencher("lucas@exemplo.com", "senha-segura-1");
    await userEvent.click(screen.getByRole("button", { name: /^Entrar/ }));

    await waitFor(() => expect(navegacao.replace).toHaveBeenCalledWith(ROTA_CONFERIR_LOJA));
  });

  it("quem já tem conta e consentimento vai ao Início sem registrar de novo", async () => {
    const api = simularApi({
      "POST /auth/sessoes": () => json(SESSAO, 201),
      "GET /consentimentos": () => json([CONSENTIMENTO]),
    });
    await renderizar();
    await userEvent.click(screen.getByRole("radio", { name: "Já tenho conta" }));
    await preencher("carla@exemplo.com", "senha-segura-1");
    await userEvent.click(screen.getByRole("button", { name: /^Entrar/ }));

    await waitFor(() => expect(navegacao.replace).toHaveBeenCalledWith(ROTA_DEPOIS_DAS_PERGUNTAS));
    expect(api.chamadas.map((c) => c.rota)).toEqual(["POST /auth/sessoes", "GET /consentimentos"]);
  });

  it("sem consentimento nenhum, volta às perguntas para pedir o aceite", async () => {
    simularApi({
      "POST /auth/sessoes": () => json(SESSAO, 201),
      "GET /consentimentos": () => json([{ ...CONSENTIMENTO, ativo: false }]),
    });
    await renderizar();
    await userEvent.click(screen.getByRole("radio", { name: "Já tenho conta" }));
    await preencher("carla@exemplo.com", "senha-segura-1");
    await userEvent.click(screen.getByRole("button", { name: /^Entrar/ }));
    await waitFor(() => expect(navegacao.replace).toHaveBeenCalledWith(ROTA_COMECAR));
  });

  it("mostra o erro do login sem sair da tela", async () => {
    simularApi({ "POST /auth/sessoes": () => json({ title: "x", status: 401 }, 401) });
    await renderizar();
    await userEvent.click(screen.getByRole("radio", { name: "Já tenho conta" }));
    await preencher("carla@exemplo.com", "errada");
    await userEvent.click(screen.getByRole("button", { name: /^Entrar/ }));

    expect(await screen.findByRole("alert")).toHaveTextContent("E-mail ou senha não conferem.");
    expect(navegacao.replace).not.toHaveBeenCalled();
    expect(lerToken()).toBeNull();
  });
});
