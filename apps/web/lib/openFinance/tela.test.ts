import { describe, expect, it } from "vitest";
import { MENSAGEM_PADRAO_DA_FALHA, mensagemDaFalha } from "./tela";

describe("mensagemDaFalha", () => {
  it.each([
    ["Popup blocked by the browser", /bloqueou a janela/],
    ["Consent expired", /autorização com o banco venceu/],
    ["INVALID_CREDENTIALS", /não aceitou o acesso/],
  ])("%s", (message, esperado) => {
    expect(mensagemDaFalha({ message })).toMatch(esperado);
  });

  it("conexão repetida pede para apagar a antiga", () => {
    expect(mensagemDaFalha({ message: "ITEM_USER_ALREADY_EXISTS" })).toMatch(/Apague a conexão antiga/);
  });

  it("sem motivo conhecido, volta ao texto padrão", () => {
    expect(mensagemDaFalha({ message: "An unexpected error occurred" })).toBe(MENSAGEM_PADRAO_DA_FALHA);
    expect(mensagemDaFalha(undefined)).toBe(MENSAGEM_PADRAO_DA_FALHA);
  });
});
