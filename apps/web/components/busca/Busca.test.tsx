import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EVENTO_ABRIR_BUSCA } from "@/lib/busca";
import { retirarEntrega } from "@/lib/elpis/entrega";
import { ETAPAS, TRANSACOES, comSessao, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Busca } from "./Busca";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => navegacao, usePathname: () => "/inicio" }));

const paginaDe = (itens: unknown[]) => json({ itens, total: itens.length, pagina: 1, por_pagina: 5 });

function simular(transacoes: () => Response | Promise<Response> = () => paginaDe([])) {
  return simularApi({
    "GET /trilha": () => json(ETAPAS),
    "GET /transacoes": () => transacoes(),
  });
}

async function abrir() {
  await renderizar(<Busca />);
  act(() => {
    window.dispatchEvent(new Event(EVENTO_ABRIR_BUSCA));
  });
  return screen.findByRole("dialog", { name: "Buscar no PANDORA" }, { timeout: 5000 });
}

beforeEach(() => {
  comSessao();
  sessionStorage.clear();
  navegacao.push.mockClear();
});
afterEach(() => vi.unstubAllGlobals());

describe("Busca", () => {
  it("fica fechada até a lupa pedir, e abre com o foco no campo", async () => {
    simular();
    await renderizar(<Busca />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    // Pedir de novo é inofensivo (a busca já aberta continua aberta) e cobre a CI lenta, em que o
    // bundle do design system ainda não montou quando o primeiro pedido chega.
    const campo = await waitFor(
      () => {
        act(() => {
          window.dispatchEvent(new Event(EVENTO_ABRIR_BUSCA));
        });
        return screen.getByRole("combobox", { name: /Buscar telas/ });
      },
      { timeout: 5000 },
    );
    expect(campo).toHaveFocus();
    // Sem texto, mostra as telas e funções para escolher.
    expect(screen.getByRole("option", { name: /Início/ })).toBeInTheDocument();
  });

  it("abre e fecha com Ctrl+K e fecha com Esc", async () => {
    simular();
    await renderizar(<Busca />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    // O diálogo vem de um bundle carregado sob demanda: na CI carregada, passa do 1 s padrão.
    expect(await screen.findByRole("dialog", {}, { timeout: 5000 })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    fireEvent.keyDown(window, { key: "K", metaKey: true });
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("acha tela pela palavra e leva até ela com Enter", async () => {
    simular();
    await abrir();
    await userEvent.type(screen.getByRole("combobox"), "rotativo");
    expect(await screen.findByRole("option", { name: /Dívidas/ })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Enter}");
    expect(navegacao.push).toHaveBeenCalledWith("/dividas");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("mostra as lições da Trilha e abre a escolhida", async () => {
    simular();
    await abrir();
    await userEvent.type(screen.getByRole("combobox"), "juros");
    const licao = await screen.findByRole("option", { name: /Juros e CET/ });
    await userEvent.click(licao);
    expect(navegacao.push).toHaveBeenCalledWith("/trilha/licao?id=juros-e-cet");
  });

  it("procura nas transações, sem acento, e mostra data, categoria e valor", async () => {
    const api = simular(() => paginaDe([TRANSACOES[1]]));
    await abrir();
    await userEvent.type(screen.getByRole("combobox"), "alugúel");
    const secao = await screen.findByRole("region", { name: "Suas transações" });
    expect(await screen.findByText("PAGAMENTO ALUGUEL RESIDENCIAL")).toBeInTheDocument();
    expect(secao).toHaveTextContent("06/10 · Moradia · -R$ 950,00");
    const pedido = api.pedidos.filter((p) => p.rota === "GET /transacoes").at(-1);
    expect(new URLSearchParams(pedido?.busca).get("q")).toBe("alugúel");
    expect(new URLSearchParams(pedido?.busca).get("por_pagina")).toBe("5");
  });

  it("espera a pessoa parar de digitar antes de buscar transações", async () => {
    const api = simular();
    await abrir();
    await userEvent.type(screen.getByRole("combobox"), "mercado");
    await screen.findByText("Nenhuma transação com esse nome.");
    expect(api.pedidos.filter((p) => p.rota === "GET /transacoes")).toHaveLength(1);
  });

  it("sem resposta das transações, avisa e continua achando telas", async () => {
    simular(() => json({ title: "Falhou" }, 500));
    await abrir();
    await userEvent.type(screen.getByRole("combobox"), "dividas");
    expect(await screen.findByText("Não consegui buscar nas transações agora.")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Dívidas/ })).toBeInTheDocument();
  });

  it("sem nenhum resultado, oferece perguntar à Elpis e entrega a pergunta", async () => {
    simular();
    await abrir();
    await userEvent.type(screen.getByRole("combobox"), "como funciona o cheque especial");
    const perguntar = await screen.findByRole("option", { name: /Perguntar à Elpis/ });
    expect(perguntar).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Nada com esse nome. A Elpis pode ajudar.")).toBeInTheDocument();
    await userEvent.keyboard("{Enter}");
    expect(retirarEntrega()).toEqual({ tipo: "pergunta", texto: "como funciona o cheque especial" });
    expect(navegacao.push).toHaveBeenCalledWith("/elpis");
  });

  it("as setas trocam a opção ativa e o foco não sai da busca com Tab", async () => {
    simular();
    await abrir();
    const campo = screen.getByRole("combobox");
    await userEvent.keyboard("{ArrowDown}");
    const opcoes = screen.getAllByRole("option");
    expect(opcoes[1]).toHaveAttribute("aria-selected", "true");
    expect(campo).toHaveAttribute("aria-activedescendant", opcoes[1].id);
    await userEvent.keyboard("{ArrowUp}{ArrowUp}");
    expect(screen.getAllByRole("option").at(-1)).toHaveAttribute("aria-selected", "true");
    await userEvent.tab();
    await userEvent.tab();
    expect(screen.getByRole("dialog")).toContainElement(document.activeElement as HTMLElement);
  });

  it("devolve o foco a quem abriu a busca ao fechar", async () => {
    simular();
    await renderizar(
      <>
        <button type="button">Lupa</button>
        <Busca />
      </>,
    );
    const lupa = screen.getByRole("button", { name: "Lupa" });
    lupa.focus();
    act(() => {
      window.dispatchEvent(new Event(EVENTO_ABRIR_BUSCA));
    });
    await screen.findByRole("dialog", {}, { timeout: 5000 });
    await userEvent.click(screen.getByRole("button", { name: "Fechar" }));
    expect(lupa).toHaveFocus();
  });
});
