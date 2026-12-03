import { describe, expect, it } from "vitest";
import { DESTINOS_DO_APP, filtrarDestinos, normalizarBusca, type Destino } from "./busca";

const titulos = (destinos: Destino[]) => destinos.map((d) => d.titulo);

describe("normalizarBusca", () => {
  it("tira acento, caixa e espaço a mais", () => {
    expect(normalizarBusca("  SAÚDE   Mental ")).toBe("saude mental");
  });
});

describe("filtrarDestinos", () => {
  it("sem texto devolve tudo, na ordem do app", () => {
    expect(filtrarDestinos(DESTINOS_DO_APP, "  ")[0].titulo).toBe("Início");
    expect(filtrarDestinos(DESTINOS_DO_APP, "")).toHaveLength(DESTINOS_DO_APP.length);
  });

  it("acha pelo título, sem acento nem caixa", () => {
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "guardiao"))[0]).toBe("Guardião");
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "DÍVIDAS"))[0]).toBe("Dívidas");
  });

  it("acha pelas palavras-chave: rotativo leva a Dívidas e fatura leva a Minha fatura", () => {
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "rotativo"))).toContain("Dívidas");
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "fatura"))[0]).toBe("Minha fatura");
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "demissao"))).toContain("Saí do emprego");
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "tema escuro"))).toContain("Minha conta e dados");
  });

  it("exige todas as palavras, em qualquer ordem", () => {
    expect(titulos(filtrarDestinos(DESTINOS_DO_APP, "conta dados"))).toEqual(["Minha conta e dados"]);
    expect(filtrarDestinos(DESTINOS_DO_APP, "rotativo astronauta")).toEqual([]);
  });

  it("título vem antes de palavra-chave", () => {
    const [primeiro] = filtrarDestinos(DESTINOS_DO_APP, "trilha");
    expect(primeiro.titulo).toBe("Trilha");
  });
});
