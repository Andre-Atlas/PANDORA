import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CriseProvider } from "@/components/crise/CriseProvider";
import { aberturaVista, CHAVE_ABERTURA } from "@/lib/abertura/portao";
import { CHAVE_COMPARTILHADO } from "@/lib/guardiao/compartilhado";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";
import { Abertura } from "./Abertura";
import { PortaoAbertura } from "./PortaoAbertura";

const navegacao = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/dividas",
  useRouter: () => navegacao,
}));

describe("PortaoAbertura", () => {
  beforeEach(() => {
    navegacao.replace.mockClear();
    sessionStorage.clear();
  });

  it("manda para a abertura quem abre o site direto numa tela do app", () => {
    render(
      <PortaoAbertura>
        <p>Tela de dívidas</p>
      </PortaoAbertura>,
    );
    expect(navegacao.replace).toHaveBeenCalledWith("/");
    expect(screen.queryByText("Tela de dívidas")).not.toBeInTheDocument();
  });

  it("deixa passar depois que a abertura foi vista nesta sessão", () => {
    sessionStorage.setItem(CHAVE_ABERTURA, "1");
    render(
      <PortaoAbertura>
        <p>Tela de dívidas</p>
      </PortaoAbertura>,
    );
    expect(screen.getByText("Tela de dívidas")).toBeInTheDocument();
    expect(navegacao.replace).not.toHaveBeenCalled();
  });

  it("o portão que ficou guardado deixa passar quando a abertura é vista depois", () => {
    // O Next guarda o layout escondido e o mostra de novo; ele só recebe outra tela, sem montar de novo.
    const { rerender } = render(
      <PortaoAbertura>
        <p>Tela de dívidas</p>
      </PortaoAbertura>,
    );
    expect(navegacao.replace).toHaveBeenCalledWith("/");
    navegacao.replace.mockClear();
    sessionStorage.setItem(CHAVE_ABERTURA, "1");
    rerender(
      <PortaoAbertura>
        <p>Tela de início</p>
      </PortaoAbertura>,
    );
    expect(screen.getByText("Tela de início")).toBeInTheDocument();
    expect(navegacao.replace).not.toHaveBeenCalled();
  });

  it("deixa passar direto o anúncio compartilhado e guarda o conteúdo", () => {
    window.history.replaceState(null, "", "/guardiao/loja?link=https%3A%2F%2Floja.exemplo");
    render(
      <PortaoAbertura>
        <p>Conferir loja</p>
      </PortaoAbertura>,
    );
    expect(screen.getByText("Conferir loja")).toBeInTheDocument();
    expect(navegacao.replace).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(CHAVE_COMPARTILHADO)).toContain("https://loja.exemplo");
    window.history.replaceState(null, "", "/");
  });

  it("a abertura marca a sessão como vista", async () => {
    expect(aberturaVista()).toBe(false);
    render(
      <PandoraProvider>
        <CriseProvider>
          <Abertura />
        </CriseProvider>
      </PandoraProvider>,
    );
    await screen.findByRole("heading", { level: 1, name: "PANDORA" });
    // O efeito que marca a sessão roda depois da pintura; no CI ele pode vir após o título aparecer.
    await waitFor(() => expect(aberturaVista()).toBe(true));
  });
});
