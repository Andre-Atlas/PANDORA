import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CascaApp } from "@/components/CascaApp";
import { Abertura } from "@/components/abertura/Abertura";
import { LIMITE_INTRO_MS, PRAZO_PARA_TOCAR_MS, SAIDA_MS } from "@/components/intro/IntroPandora";
import { CHAVE_CRISE, CriseProvider } from "@/components/crise/CriseProvider";
import {
  CHAVE_INTRO,
  introVista,
  marcarIntroVista,
  prefereMovimentoReduzido,
} from "@/lib/intro/sessao";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }),
}));

async function renderizarAbertura(comStrictMode = false) {
  const arvore = (
    <PandoraProvider>
      <CriseProvider>
        <CascaApp variante="abertura">
          <Abertura />
        </CascaApp>
      </CriseProvider>
    </PandoraProvider>
  );

  const resultado = render(comStrictMode ? <StrictMode>{arvore}</StrictMode> : arvore);
  await screen.findByRole("main");
  return resultado;
}

describe("sessao da intro", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("retorna false antes de marcar e true depois de marcar", () => {
    expect(introVista()).toBe(false);
    marcarIntroVista();
    expect(introVista()).toBe(true);
    expect(sessionStorage.getItem(CHAVE_INTRO)).toBe("1");
  });

  it("retorna true com segurança quando sessionStorage falha", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("Blocked", "SecurityError");
    });
    expect(introVista()).toBe(true);
  });

  it("detecta prefers-reduced-motion: reduce", () => {
    expect(prefereMovimentoReduzido()).toBe(false);
    vi.mocked(window.matchMedia).mockImplementation(
      (query: string) =>
        ({
          matches: query.includes("prefers-reduced-motion"),
          media: query,
          onchange: null,
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
          addListener: vi.fn(),
          removeListener: vi.fn(),
          dispatchEvent: vi.fn(),
        }) as unknown as MediaQueryList,
    );
    expect(prefereMovimentoReduzido()).toBe(true);
  });
});

describe("IntroPandora", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("mostra a intro na primeira visita com foco no botão Pular e arte oculta para leitores de tela", async () => {
    await renderizarAbertura();

    const palco = screen.getByTestId("intro-pandora");
    expect(palco).toBeInTheDocument();

    const botaoPular = screen.getByRole("button", { name: /Pular/i });
    expect(botaoPular).toBeVisible();
    expect(botaoPular).toHaveFocus();

    const video = palco.querySelector("video");
    expect(video).not.toBeNull();
    expect(video).toHaveAttribute("aria-hidden", "true");
    expect(video?.muted).toBe(true);
    const fontes = [...(video?.querySelectorAll("source") ?? [])].map((f) => f.getAttribute("type"));
    expect(fontes).toEqual(["video/webm", "video/mp4"]);

    // Não duplica o <h1> principal da Abertura.
    expect(screen.getAllByRole("heading", { level: 1, name: "PANDORA" })).toHaveLength(1);
    expect(sessionStorage.getItem(CHAVE_INTRO)).toBe("1");
  });

  it("mantém a intro visível mesmo sob React StrictMode na primeira visita", async () => {
    await renderizarAbertura(true);
    expect(screen.getByTestId("intro-pandora")).toBeInTheDocument();
  });

  it("não mostra a intro na segunda visita da mesma sessão", async () => {
    const primeira = await renderizarAbertura();
    expect(screen.getByTestId("intro-pandora")).toBeInTheDocument();
    primeira.unmount();

    await renderizarAbertura();
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "PANDORA" })).toBeInTheDocument();
  });

  it("pula imediatamente ao pressionar Escape", async () => {
    await renderizarAbertura();
    expect(screen.getByTestId("intro-pandora")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });

    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
    expect(sessionStorage.getItem(CHAVE_INTRO)).toBe("1");
  });

  it("pula imediatamente ao pressionar Enter", async () => {
    await renderizarAbertura();
    fireEvent.keyDown(window, { key: "Enter" });
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });

  it("pula imediatamente ao clicar no botão Pular ou no palco", async () => {
    const primeira = await renderizarAbertura();
    fireEvent.click(screen.getByRole("button", { name: /Pular/i }));
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
    primeira.unmount();

    sessionStorage.clear();
    await renderizarAbertura();
    fireEvent.click(screen.getByTestId("intro-pandora"));
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });

  it("corta direto para a abertura quando prefers-reduced-motion: reduce está ativo", async () => {
    vi.mocked(window.matchMedia).mockImplementation(
      (query: string) =>
        ({
          matches: query.includes("prefers-reduced-motion"),
          media: query,
          onchange: null,
          addEventListener: vi.fn(),
          removeEventListener: vi.fn(),
          addListener: vi.fn(),
          removeListener: vi.fn(),
          dispatchEvent: vi.fn(),
        }) as unknown as MediaQueryList,
    );

    await renderizarAbertura();
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "PANDORA" })).toBeInTheDocument();
    expect(sessionStorage.getItem(CHAVE_INTRO)).toBe("1");
  });

  it("esmaece e entra na abertura quando o vídeo termina", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await renderizarAbertura();
    const palco = screen.getByTestId("intro-pandora");
    const video = palco.querySelector("video") as HTMLVideoElement;

    fireEvent.playing(video);
    act(() => {
      vi.advanceTimersByTime(PRAZO_PARA_TOCAR_MS + 100);
    });
    expect(screen.getByTestId("intro-pandora")).toBeInTheDocument();

    fireEvent.ended(video);
    expect(screen.getByTestId("intro-pandora")).toHaveAttribute("data-saindo", "true");
    act(() => {
      vi.advanceTimersByTime(SAIDA_MS + 10);
    });

    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "PANDORA" })).toBeInTheDocument();
  });

  it("entra direto na abertura se o vídeo não começar a tocar", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await renderizarAbertura();
    expect(screen.getByTestId("intro-pandora")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(PRAZO_PARA_TOCAR_MS + 10);
    });
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });

  it("nunca passa do limite, mesmo com o vídeo travado depois de começar", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await renderizarAbertura();
    fireEvent.playing(screen.getByTestId("intro-pandora").querySelector("video") as HTMLVideoElement);

    act(() => {
      vi.advanceTimersByTime(LIMITE_INTRO_MS + 10);
    });
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });

  it("entra direto na abertura quando o vídeo dá erro", async () => {
    await renderizarAbertura();
    fireEvent.error(screen.getByTestId("intro-pandora").querySelector("video") as HTMLVideoElement);
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });

  it("entra direto na abertura quando o navegador recusa o autoplay", async () => {
    vi.mocked(HTMLMediaElement.prototype.play).mockRejectedValue(new DOMException("bloqueado", "NotAllowedError"));
    await renderizarAbertura();
    await waitFor(() => expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument());
  });

  it("não baixa o vídeo com economia de dados ligada", async () => {
    Object.defineProperty(navigator, "connection", { value: { saveData: true }, configurable: true });
    try {
      await renderizarAbertura();
      expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
      expect(sessionStorage.getItem(CHAVE_INTRO)).toBe("1");
    } finally {
      Reflect.deleteProperty(navigator, "connection");
    }
  });

  it("não mostra a intro quando o fluxo de crise está ativo", async () => {
    sessionStorage.setItem(CHAVE_CRISE, "1");
    await renderizarAbertura();
    expect(await screen.findByRole("heading", { name: "Agora o dinheiro pode esperar." })).toBeInTheDocument();
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });

  it("retém foco no botão Pular com Tab e restaura foco para Começar ao pular com Escape", async () => {
    const rafSpy = vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 1;
    });

    await renderizarAbertura();
    const botaoPular = screen.getByRole("button", { name: /Pular/i });
    expect(botaoPular).toHaveFocus();

    fireEvent.keyDown(window, { key: "Tab" });
    expect(botaoPular).toHaveFocus();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();

    const primeiroComecar = screen.getAllByRole("link", { name: "Começar" })[0];
    expect(primeiroComecar).toHaveFocus();
    rafSpy.mockRestore();
  });

  it("não trava e permite pular mesmo quando sessionStorage.setItem falha", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("QuotaExceeded", "QuotaExceededError");
    });

    await renderizarAbertura();
    expect(screen.getByTestId("intro-pandora")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Pular/i }));
    expect(screen.queryByTestId("intro-pandora")).not.toBeInTheDocument();
  });
});
