import { describe, expect, it } from "vitest";
import { ABAS, abaDaRota, infoDaRota, rotaDaAba } from "./navegacao";

describe("navegação", () => {
  it("tem as 5 abas da NavBase, na ordem do design system", () => {
    expect(ABAS.map((a) => a.rotulo)).toEqual(["Início", "Dívidas", "Elpis", "Trilha", "Guardião"]);
  });

  it("acha a aba de cada rota, inclusive em subpáginas", () => {
    expect(abaDaRota("/dividas")).toBe("dividas");
    expect(abaDaRota("/inicio/metas")).toBe("inicio");
    expect(abaDaRota("/guardiao/autoexclusao")).toBe("guardiao");
  });

  it("não confunde rotas com o mesmo começo", () => {
    expect(abaDaRota("/inicio-falso")).toBeUndefined();
    expect(abaDaRota(null)).toBeUndefined();
  });

  it("acha a rota de cada aba", () => {
    expect(rotaDaAba("guardiao")).toBe("/guardiao");
    expect(rotaDaAba("metas")).toBeUndefined();
  });

  it("mapeia todas as subpáginas com seu pai para voltar e breadcrumb", () => {
    expect(infoDaRota("/inicio")?.pai).toBeUndefined();
    expect(infoDaRota("/inicio/metas")?.pai).toEqual({ rota: "/inicio", titulo: "Início" });
    expect(infoDaRota("/dividas/fatura/")?.pai).toEqual({ rota: "/dividas", titulo: "Dívidas" });
    expect(infoDaRota("/guardiao/autoexclusao")?.pai).toEqual({ rota: "/guardiao", titulo: "Guardião" });
  });
});
