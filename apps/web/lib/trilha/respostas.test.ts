import { beforeEach, describe, expect, it } from "vitest";
import {
  CHAVE_RESPOSTAS,
  chaveDaLicao,
  embaralhar,
  guardarResposta,
  lerRespostas,
  licoesRespondidas,
} from "./respostas";

beforeEach(() => localStorage.clear());

describe("respostas da trilha", () => {
  it("guarda uma resposta por pergunta e a última vale", () => {
    guardarResposta("rotativo", 0, 3, new Date("2026-12-04T10:00:00Z"));
    guardarResposta("rotativo", 1, 0);
    guardarResposta("rotativo", 0, 1);
    expect(lerRespostas("rotativo")).toEqual({ 0: 1, 1: 0 });
    expect(lerRespostas("outra")).toEqual({});
    expect(licoesRespondidas()).toEqual(["rotativo"]);
  });

  it("lição de ciclo tem chave própria", () => {
    expect(chaveDaLicao("a")).toBe("a");
    expect(chaveDaLicao("a", "c1")).toBe("c1/a");
  });

  it("ignora armazenamento estragado", () => {
    localStorage.setItem(CHAVE_RESPOSTAS, "{não é json");
    expect(lerRespostas("x")).toEqual({});
    localStorage.setItem(CHAVE_RESPOSTAS, "[1,2]");
    expect(licoesRespondidas()).toEqual([]);
  });
});

describe("embaralhar", () => {
  it("devolve uma permutação de todas as posições", () => {
    for (let i = 0; i < 20; i++) expect([...embaralhar(5)].sort()).toEqual([0, 1, 2, 3, 4]);
  });

  it("a certa não fica sempre na mesma posição", () => {
    const posicoes = new Set(Array.from({ length: 200 }, () => embaralhar(5).indexOf(0)));
    expect(posicoes.size).toBe(5);
  });

  it("usa o sorteio recebido", () => {
    expect(embaralhar(3, () => 0)).toEqual([1, 2, 0]);
    expect(embaralhar(3, () => 0.999)).toEqual([0, 1, 2]);
  });
});
