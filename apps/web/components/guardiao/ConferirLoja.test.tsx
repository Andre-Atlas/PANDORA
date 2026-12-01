import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ConferenciaDeLoja } from "@/lib/api/tipos";
import { CHAVE_COMPARTILHADO, lerParametros } from "@/lib/guardiao/compartilhado";
import { json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { ConferirLoja } from "./ConferirLoja";

const RESULTADO: ConferenciaDeLoja = {
  risco: "alto",
  veredito: "Alto risco de golpe (3 de 3 sinais).",
  conselho: "Não pague por Pix.",
  sinais: [
    {
      codigo: "pagamento",
      situacao: "encontrado",
      titulo: "Pagamento só por Pix",
      detalhe: "Pedem Pix no nome de uma pessoa.",
      porque: "O Pix cai na hora e é difícil de reaver.",
    },
    {
      codigo: "cnpj",
      situacao: "encontrado",
      titulo: "CNPJ",
      detalhe: "Não há CNPJ no anúncio.",
      porque: "Loja precisa se identificar.",
    },
    {
      codigo: "dominio",
      situacao: "nao_conferido",
      titulo: "Idade do site",
      detalhe: "Não consegui consultar.",
      porque: "Sites de golpe costumam ser novos.",
    },
  ],
  cnpj_consultado: null,
  dominio_consultado: "ofertas-do-dia.shop",
};

describe("ConferirLoja", () => {
  beforeEach(() => window.history.replaceState(null, "", "/guardiao/loja"));

  it("não consulta nada sem link, texto, print ou CNPJ", async () => {
    const api = simularApi({});
    await renderizar(<ConferirLoja />);
    await userEvent.click(screen.getByRole("button", { name: "Conferir" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Mande o link, o texto, o print do anúncio ou o CNPJ");
    expect(api.chamadas).toHaveLength(0);
  });

  it("envia o que a pessoa informou e explica cada sinal", async () => {
    const api = simularApi({ "POST /lojas/verificacao": () => json(RESULTADO) });
    await renderizar(<ConferirLoja />);
    await userEvent.type(screen.getByLabelText("Endereço do site da loja"), "https://ofertas-do-dia.shop/tenis");
    await userEvent.selectOptions(screen.getByLabelText("Como pedem para pagar?"), "so_pix_pessoa");
    await userEvent.click(screen.getByLabelText("Procurei e não achei CNPJ"));
    await userEvent.type(screen.getByLabelText("Desconto anunciado (%)"), "70");
    await userEvent.click(screen.getByRole("button", { name: "Conferir" }));

    expect(await screen.findByText(RESULTADO.veredito)).toBeInTheDocument();
    const enviado = api.chamadas[0].corpo as FormData;
    expect(enviado.get("link")).toBe("https://ofertas-do-dia.shop/tenis");
    expect(enviado.get("pagamento")).toBe("so_pix_pessoa");
    expect(enviado.get("sem_cnpj")).toBe("true");
    expect(enviado.get("desconto_percentual")).toBe("70");

    const sinais = within(screen.getByRole("list", { name: "Sinais conferidos" })).getAllByRole("listitem");
    expect(sinais).toHaveLength(3);
    expect(sinais[0]).toHaveTextContent("Sinal de golpe");
    expect(sinais[0]).toHaveTextContent("Por que importa: O Pix cai na hora");
    expect(sinais[2]).toHaveTextContent("Não conferido");
    expect(screen.getByText("Para a consulta pública saiu só o domínio ofertas-do-dia.shop.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Conferir outra loja" }));
    expect(screen.getByLabelText("Endereço do site da loja")).toHaveValue("");
  });

  it("recusa desconto fora da faixa sem chamar a API", async () => {
    const api = simularApi({});
    await renderizar(<ConferirLoja />);
    await userEvent.type(screen.getByLabelText("CNPJ da loja"), "11222333000181");
    await userEvent.type(screen.getByLabelText("Desconto anunciado (%)"), "150");
    await userEvent.click(screen.getByRole("button", { name: "Conferir" }));
    expect(screen.getByRole("alert")).toHaveTextContent("O desconto vai de 0 a 100.");
    expect(api.chamadas).toHaveLength(0);
  });

  it("recebe o que foi compartilhado e limpa o endereço", async () => {
    window.history.replaceState(null, "", "/guardiao/loja?texto=Promo%C3%A7%C3%A3o+https%3A%2F%2Floja.exemplo%2Fx");
    await renderizar(<ConferirLoja />);
    expect(screen.getByLabelText("Endereço do site da loja")).toHaveValue("https://loja.exemplo/x");
    expect(screen.getByLabelText("Texto do anúncio ou da conversa")).toHaveValue("Promoção https://loja.exemplo/x");
    expect(window.location.search).toBe("");
  });

  it("esquece o compartilhado depois de conferir", async () => {
    sessionStorage.setItem(CHAVE_COMPARTILHADO, JSON.stringify({ link: "https://loja.exemplo", texto: "" }));
    simularApi({ "POST /lojas/verificacao": () => json(RESULTADO) });
    await renderizar(<ConferirLoja />);
    await userEvent.click(screen.getByRole("button", { name: "Conferir" }));
    await screen.findByText(RESULTADO.veredito);
    expect(sessionStorage.getItem(CHAVE_COMPARTILHADO)).toBeNull();
  });
});

describe("lerParametros", () => {
  it("prefere o link enviado à parte e ignora endereço sem nada", () => {
    expect(lerParametros("?link=https%3A%2F%2Fa.com&titulo=Loja")).toEqual({ link: "https://a.com", texto: "Loja" });
    expect(lerParametros("?aba=x")).toBeNull();
    expect(lerParametros("")).toBeNull();
  });
});

vi.mock("next/navigation", () => ({
  usePathname: () => "/guardiao/loja",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));
