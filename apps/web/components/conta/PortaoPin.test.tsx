import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CHAVE_PIN, criarPin, esquecerPinDeOutraConta, navegador, temPin } from "@/lib/conta/pin";
import { CHAVE_SESSAO } from "@/lib/conta/sessao";
import { comSessao, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { PortaoPin } from "./PortaoPin";
import { TravaComPin } from "./TravaComPin";

beforeEach(() => {
  localStorage.clear();
  comSessao();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const app = (
  <PortaoPin>
    <p>Saldo de R$ 1.234,00</p>
  </PortaoPin>
);

function visibilidade(estado: "hidden" | "visible") {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => estado });
  act(() => void document.dispatchEvent(new Event("visibilitychange")));
}

describe("PIN do aparelho", () => {
  it("sem PIN, o app abre direto", async () => {
    await renderizar(app);
    expect(screen.getByText(/Saldo de/)).toBeVisible();
  });

  it("guarda só o resumo e não monta nada antes do PIN certo", async () => {
    await criarPin("2580", "Rosa@exemplo.com");
    expect(localStorage.getItem(CHAVE_PIN)).not.toContain("2580");
    const usuario = userEvent.setup();
    await renderizar(app);

    expect(screen.queryByText(/Saldo de/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /CVV 188/ })).toHaveAttribute("href", "tel:188");
    await usuario.type(screen.getByLabelText("Seu PIN"), "1111");
    await usuario.click(screen.getByRole("button", { name: "Abrir" }));
    expect(await screen.findByText("PIN errado. Restam 4 tentativas.")).toBeInTheDocument();

    await usuario.type(screen.getByLabelText("Seu PIN"), "2580");
    await usuario.click(screen.getByRole("button", { name: "Abrir" }));
    expect(await screen.findByText(/Saldo de/)).toBeVisible();
  });

  it("na quinta vez errada, encerra a sessão", async () => {
    await criarPin("2580", "rosa@exemplo.com");
    const irParaEntrar = vi.spyOn(navegador, "irParaEntrar").mockImplementation(() => {});
    simularApi({ "DELETE /auth/sessoes/atual": () => new Response(null, { status: 204 }) });
    const usuario = userEvent.setup();
    await renderizar(app);

    for (let i = 0; i < 5; i++) {
      await usuario.type(screen.getByLabelText("Seu PIN"), "0000");
      await usuario.click(screen.getByRole("button", { name: "Abrir" }));
      await waitFor(() => expect(screen.getByLabelText("Seu PIN")).toHaveValue(""));
    }
    await waitFor(() => expect(irParaEntrar).toHaveBeenCalled());
    expect(localStorage.getItem(CHAVE_SESSAO)).toBeNull();
    expect(temPin()).toBe(false);
  });

  it("depois de um minuto fora da tela, tranca de novo sem perder o que estava aberto", async () => {
    const agora = vi.spyOn(Date, "now").mockReturnValue(1_000_000);
    await renderizar(app);
    await criarPin("2580", "rosa@exemplo.com");

    visibilidade("hidden");
    expect(screen.getByText(/Saldo de/)).not.toBeVisible();
    agora.mockReturnValue(1_030_000);
    visibilidade("visible");
    expect(screen.getByText(/Saldo de/)).toBeVisible();

    visibilidade("hidden");
    agora.mockReturnValue(1_100_000);
    visibilidade("visible");
    expect(screen.getByText(/Saldo de/)).not.toBeVisible();
    expect(screen.getByRole("heading", { name: "PANDORA trancado" })).toBeInTheDocument();
  });

  it("outra conta não herda o PIN", async () => {
    await criarPin("2580", "rosa@exemplo.com");
    esquecerPinDeOutraConta(" ROSA@exemplo.com ");
    expect(temPin()).toBe(true);
    esquecerPinDeOutraConta("kaua@exemplo.com");
    expect(temPin()).toBe(false);
  });

  it("em Minha conta, cria o PIN conferindo a repetição e só desliga com o atual", async () => {
    const usuario = userEvent.setup();
    await renderizar(<TravaComPin email="rosa@exemplo.com" />);

    await usuario.type(screen.getByLabelText("PIN novo (4 a 6 números)"), "2580");
    await usuario.type(screen.getByLabelText("Repita o PIN"), "2581");
    await usuario.click(screen.getByRole("button", { name: "Criar o PIN" }));
    expect(screen.getByText("Os dois PINs estão diferentes.")).toBeInTheDocument();
    await usuario.clear(screen.getByLabelText("Repita o PIN"));
    await usuario.type(screen.getByLabelText("Repita o PIN"), "2580");
    await usuario.click(screen.getByRole("button", { name: "Criar o PIN" }));
    expect(await screen.findByText("PIN ligado neste aparelho.")).toBeInTheDocument();

    await usuario.type(screen.getByLabelText("PIN atual"), "9999");
    await usuario.click(screen.getByRole("button", { name: "Desligar o PIN" }));
    expect(await screen.findByText("PIN errado.")).toBeInTheDocument();
    await usuario.type(screen.getByLabelText("PIN atual"), "2580");
    await usuario.click(screen.getByRole("button", { name: "Desligar o PIN" }));
    expect(await screen.findByLabelText("Repita o PIN")).toBeInTheDocument();
    expect(temPin()).toBe(false);
  });
});
