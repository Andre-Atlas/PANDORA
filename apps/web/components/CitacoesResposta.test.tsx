import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";
import { FONTE, FONTE_WEB } from "@/test/apiFalsa";
import { CartoesDeFonte, TextoComCitacoes } from "./CitacoesResposta";

describe("CartoesDeFonte", () => {
  it("exibe a data de coleta da fonte do corpus quando disponível", async () => {
    render(
      <PandoraProvider>
        <CartoesDeFonte citacoes={[FONTE]} base="msg-1" />
      </PandoraProvider>,
    );

    const data = await screen.findByText("17/11/2026");
    expect(data.tagName).toBe("TIME");
    expect(data).toHaveAttribute("dateTime", "2026-11-17T14:42:39Z");
    expect(data.closest(".app-data-fonte")).toHaveTextContent("Coletado em 17/11/2026");
  });

  it("omite a data de coleta quando ausente e mantém o selo web para consulta ao vivo", async () => {
    render(
      <PandoraProvider>
        <CartoesDeFonte
          citacoes={[
            { ...FONTE, data_coleta: null },
            { ...FONTE_WEB, data_coleta: "2026-11-17T14:42:39Z" },
          ]}
          base="msg-2"
        />
      </PandoraProvider>,
    );

    expect(await screen.findByText(/Consultado agora · Banco Central · 24\/11\/2026/)).toBeInTheDocument();
    expect(screen.queryByText(/Coletado em/)).not.toBeInTheDocument();
  });
});

describe("TextoComCitacoes", () => {
  const texto = "O mínimo existencial é de R$ 600 [1]. AVISO DE VIGÊNCIA: Trechos sobre o consignado foram superados [1]. Veja a lei [2].";
  const comAviso = { ...FONTE, ressalva: "Trechos sobre o consignado foram superados." };

  it("tira o aviso repetido quando o cartão da fonte já traz a ressalva", async () => {
    render(
      <PandoraProvider>
        <TextoComCitacoes texto={texto} citacoes={[comAviso, { ...FONTE, n: 2 }]} base="m" semAvisoRepetido />
        <CartoesDeFonte citacoes={[comAviso, { ...FONTE, n: 2 }]} base="m" />
      </PandoraProvider>,
    );
    await screen.findByText(/Atenção:/);
    expect(screen.queryByText(/AVISO DE VIGÊNCIA/)).not.toBeInTheDocument();
    expect(screen.getByText(/Veja a lei/)).toBeInTheDocument();
  });

  it("mantém o aviso quando nenhum cartão mostra a ressalva", async () => {
    render(
      <PandoraProvider>
        <TextoComCitacoes texto={texto} citacoes={[FONTE, { ...FONTE, n: 2 }]} base="m" semAvisoRepetido />
      </PandoraProvider>,
    );
    expect(await screen.findByText(/AVISO DE VIGÊNCIA/)).toBeInTheDocument();
  });

  it("sem o pedido, nunca mexe no texto", async () => {
    render(
      <PandoraProvider>
        <TextoComCitacoes texto={texto} citacoes={[comAviso]} base="m" />
      </PandoraProvider>,
    );
    expect(await screen.findByText(/AVISO DE VIGÊNCIA/)).toBeInTheDocument();
  });
});
