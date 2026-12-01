import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CriseProvider } from "@/components/crise/CriseProvider";
import { TemaProvider } from "@/components/TemaProvider";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";
import { COFRE, comSessao, json, simularApi, TRAVA } from "@/test/apiFalsa";
import { ProtegerConta, ROTEIRO_DA_CONVERSA } from "./ProtegerConta";

vi.mock("next/navigation", () => ({
  usePathname: () => "/guardiao/proteger-conta",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

async function renderizar() {
  render(
    <TemaProvider>
      <PandoraProvider>
        <CriseProvider>
          <ProtegerConta />
        </CriseProvider>
      </PandoraProvider>
    </TemaProvider>,
  );
  await screen.findByRole("heading", { name: "Cofre do Benefício" });
}

beforeEach(() => {
  localStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

describe("Proteger a conta", () => {
  it("orienta na conta da titular, com fonte, roteiro de conversa e os limites do aviso", async () => {
    simularApi({ "GET /travas": () => json([]), "GET /protecao/beneficio": () => json({ ...COFRE, creditos: [] }) });
    await renderizar();

    expect(screen.getByText(/remova os que não são seus/)).toBeInTheDocument();
    expect(screen.getByText(/só libera depois de pelo menos 24 horas/)).toBeInTheDocument();
    expect(screen.getByText(ROTEIRO_DA_CONVERSA[1])).toBeInTheDocument();
    expect(screen.getByText(/Ele não bloqueia nenhuma saída/)).toBeInTheDocument();
    expect(screen.getByText(/não informa nada a órgão público nem a outra pessoa/)).toBeInTheDocument();
    expect(screen.getByText(/Resolução BCB nº 142\/2021/)).toBeInTheDocument();
    expect(await screen.findByText("Não achei um benefício recente nos extratos.")).toBeInTheDocument();
  });

  it("liga o aviso com a espera para desligar e mostra o que saiu depois do benefício", async () => {
    const travas: object[] = [];
    const api = simularApi({
      "GET /travas": () => json(travas),
      "GET /protecao/beneficio": () => json(COFRE),
      "POST /travas": (corpo) => {
        const trava = { ...TRAVA, ...(corpo as object), inicio: null, fim: null, valendo_agora: false };
        travas.push(trava);
        return json(trava, 201);
      },
    });
    await renderizar();

    await userEvent.click(await screen.findByRole("switch", { name: /Cofre do Benefício/ }));

    await waitFor(() =>
      expect(api.chamadas.find((c) => c.rota === "POST /travas")?.corpo).toEqual({
        tipo: "cofre_do_beneficio",
        resfriamento_horas: 48,
      }),
    );
    expect(await screen.findByText(/Ligado\. Para desligar, há 48h de espera\./)).toBeInTheDocument();
    expect(screen.getByText("PIX BET.BR")).toBeInTheDocument();
    expect(screen.getByText("18/10")).toBeInTheDocument();
  });
});
