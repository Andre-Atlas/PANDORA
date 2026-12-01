import { describe, expect, it } from "vitest";
import { centavosDeTexto, dataCurta, taxaDeTexto, textoDeCentavos } from "./formato";

describe("valores digitados", () => {
  it.each([
    ["1.234,56", 123456],
    ["1234,5", 123450],
    ["R$ 80", 8000],
    ["80.5", 8050],
    ["1.250", 125000],
    ["1.250.000,00", 125000000],
    ["0,07", 7],
    ["-35,10", -3510],
  ])("lê %s sem erro de arredondamento", (texto, centavos) => {
    expect(centavosDeTexto(texto)).toBe(centavos);
  });

  it.each(["", "abc", "1,234", "12,3,4", "1..2"])("recusa %j", (texto) => {
    expect(centavosDeTexto(texto)).toBeNull();
  });

  it("devolve o valor ao campo no mesmo formato", () => {
    expect(textoDeCentavos(123456)).toBe("1234,56");
    expect(textoDeCentavos(null)).toBe("");
  });

  it("lê taxas em porcento", () => {
    expect(taxaDeTexto("112,5%")).toBe("112.5");
    expect(taxaDeTexto("doze")).toBeNull();
  });

  it("mostra a data sem trocar de dia por causa do fuso", () => {
    expect(dataCurta("2026-12-01T00:00:00-03:00")).toBe("01/12/2026");
  });
});
