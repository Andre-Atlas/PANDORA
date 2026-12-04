import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { voltarParaPaiOuHistorico } from "@/lib/navegacao";
import { renderizar } from "@/test/renderizar";
import { TrilhaDeNavegacao } from "./TrilhaDeNavegacao";

const nav = vi.hoisted(() => ({
  pathname: "/inicio",
  push: vi.fn(),
  back: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => nav.pathname,
  useRouter: () => ({ push: nav.push, back: nav.back, prefetch: vi.fn() }),
}));

beforeEach(() => {
  nav.pathname = "/inicio";
  nav.push.mockClear();
  nav.back.mockClear();
});

describe("TrilhaDeNavegacao", () => {
  it("não aparece nas abas principais", async () => {
    await renderizar(<TrilhaDeNavegacao />);
    expect(screen.queryByRole("navigation", { name: "Caminho da página" })).not.toBeInTheDocument();
  });

  it("exibe breadcrumb com link para a seção pai nas subpáginas", async () => {
    nav.pathname = "/inicio/metas";
    await renderizar(<TrilhaDeNavegacao />);

    const barra = screen.getByRole("navigation", { name: "Caminho da página" });
    expect(barra).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Início" })).toHaveAttribute("href", "/inicio");
    expect(screen.getByText("Metas e previsão")).toHaveAttribute("aria-current", "page");
  });

  it("voltarParaPaiOuHistorico usa back() com histórico ou push(pai) sem histórico", () => {
    const original = window.history.length;
    Object.defineProperty(window.history, "length", { value: 3, configurable: true });
    voltarParaPaiOuHistorico({ back: nav.back, push: nav.push }, "/inicio");
    expect(nav.back).toHaveBeenCalledTimes(1);
    expect(nav.push).not.toHaveBeenCalled();

    nav.back.mockClear();
    Object.defineProperty(window.history, "length", { value: 1, configurable: true });
    voltarParaPaiOuHistorico({ back: nav.back, push: nav.push }, "/inicio");
    expect(nav.push).toHaveBeenCalledWith("/inicio");
    expect(nav.back).not.toHaveBeenCalled();
    Object.defineProperty(window.history, "length", { value: original, configurable: true });
  });
});
