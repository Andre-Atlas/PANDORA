import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CascaApp } from "@/components/CascaApp";
import { CHAVE_CRISE } from "@/components/crise/CriseProvider";
import { Guardiao } from "@/components/telas/Guardiao";
import type { Diario, RegistroDeHumor } from "@/lib/api/tipos";
import { comSessao, CONSENTIMENTO, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { DiarioDeHumor } from "./Diario";

vi.mock("next/navigation", () => ({
  usePathname: () => "/guardiao",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

class GravadorFalso {
  static isTypeSupported = () => true;
  state = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["som"], { type: "audio/webm" }) });
    this.onstop?.();
  }
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  comSessao();
});
afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

const REGISTRO: RegistroDeHumor = {
  id: "h-1",
  humor: 2,
  causa: "dinheiro",
  origem: "voz",
  registrado_em: "2026-11-20T22:00:00Z",
};

const diario = (mudancas: Partial<Diario> = {}): Diario => ({
  registros: [],
  consentimento_ativo: true,
  comparacao: null,
  dias_dificeis: 0,
  outros_dias: 0,
  dias_minimos: 3,
  falta_autorizar_extratos: false,
  ...mudancas,
});

const semConteudo = () => new Response(null, { status: 204 });

function comMicrofone() {
  vi.stubGlobal("MediaRecorder", GravadorFalso);
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: async () => ({ getTracks: () => [{ stop: vi.fn() }] }) },
  });
}

async function falar() {
  await userEvent.click(screen.getByRole("button", { name: "Dizer em voz alta" }));
  await userEvent.click(await screen.findByRole("button", { name: "Parar de gravar" }));
}

describe("Diário de humor", () => {
  it("é uma aba do Guardião", async () => {
    simularApi({ "GET /diario": () => json(diario()) });
    await renderizar(<Guardiao />);
    await userEvent.click(screen.getByRole("radio", { name: "Diário" }));
    expect(await screen.findByRole("heading", { name: "Como você está?" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Precisa de apoio agora/ })).toBeInTheDocument();
  });

  it("pede a autorização própria antes de anotar", async () => {
    let ativo = false;
    const api = simularApi({
      "GET /diario": () => json(diario({ consentimento_ativo: ativo })),
      "POST /consentimentos": () => {
        ativo = true;
        return json(CONSENTIMENTO, 201);
      },
    });
    await renderizar(<DiarioDeHumor />);
    expect(screen.queryByRole("group", { name: "Como você está" })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Autorizar o diário" }));

    expect(await screen.findByRole("group", { name: "Como você está" })).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /consentimentos")?.corpo).toMatchObject({
      finalidade: "diario_de_humor",
    });
  });

  it("anota com um toque e a causa escolhida", async () => {
    const api = simularApi({
      "GET /diario": () => json(diario()),
      "POST /diario": () => json(REGISTRO, 201),
    });
    await renderizar(<DiarioDeHumor />);
    expect(await screen.findByText(/Até agora: 0 e 0/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Triste" }));
    expect(screen.getByRole("button", { name: "Triste" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.selectOptions(screen.getByLabelText("O que pesou? (se quiser)"), "dinheiro");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Anotado: triste.")).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /diario")?.corpo).toEqual({
      humor: 2,
      causa: "dinheiro",
      origem: "toque",
    });
  });

  it("exibe os cinco medalhões claro e escuro com as novas frases", async () => {
    simularApi({ "GET /diario": () => json(diario()) });
    await renderizar(<DiarioDeHumor />);
    const grupo = await screen.findByRole("group", { name: "Como você está" });
    const botoes = within(grupo).getAllByRole("button");
    expect(botoes.map((b) => b.textContent?.trim())).toEqual(["No limite", "Triste", "Sereno", "Tranquilo", "Alegre"]);
    const imagens = grupo.querySelectorAll("img");
    expect(imagens).toHaveLength(10);
    expect(imagens[0]).toHaveAttribute("src", "/humores/mascara-1-claro.png");
    expect(imagens[1]).toHaveAttribute("src", "/humores/mascara-1-escuro.png");
    expect(imagens[0]).toHaveAttribute("alt", "");
  });

  it("depois de um dia muito ruim, o apoio aparece junto do registro", async () => {
    simularApi({ "GET /diario": () => json(diario()), "POST /diario": () => json(REGISTRO, 201) });
    await renderizar(<DiarioDeHumor />);
    await userEvent.click(await screen.findByRole("button", { name: "No limite" }));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText(/há apoio aqui/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Precisa de apoio agora/ })).toHaveLength(2);
  });

  it("a fala vira uma sugestão que só é guardada com a confirmação", async () => {
    comMicrofone();
    const api = simularApi({
      "GET /diario": () => json(diario()),
      "POST /diario/voz": () =>
        json({ transcricao: "estou estressada no trabalho", humor: 2, causa: "trabalho", crise: false }),
      "POST /diario": () => json(REGISTRO, 201),
    });
    await renderizar(<DiarioDeHumor />);
    await screen.findByRole("group", { name: "Como você está" });
    await falar();

    expect(await screen.findByText(/Ouvi: “estou estressada no trabalho”/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Triste" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("O que pesou? (se quiser)")).toHaveValue("trabalho");
    expect(api.chamadas.some((c) => c.rota === "POST /diario")).toBe(false);
    const audio = api.chamadas.find((c) => c.rota === "POST /diario/voz")?.corpo as FormData;
    expect((audio.get("audio") as File).name).toBe("diario.webm");

    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() =>
      expect(api.chamadas.find((c) => c.rota === "POST /diario")?.corpo).toMatchObject({ origem: "voz" }),
    );
  });

  it("fala com sinal de crise abre o apoio e não sugere humor", async () => {
    comMicrofone();
    simularApi({
      "GET /diario": () => json(diario()),
      "POST /diario/voz": () => json({ transcricao: "não aguento mais", humor: null, causa: null, crise: true }),
    });
    await renderizar(
      <CascaApp>
        <DiarioDeHumor />
      </CascaApp>,
    );
    await screen.findByRole("group", { name: "Como você está" });
    await falar();

    await waitFor(() => expect(sessionStorage.getItem(CHAVE_CRISE)).not.toBeNull());
    expect(screen.queryByText(/Ouvi:/)).not.toBeInTheDocument();
  });

  it("mostra a comparação sem afirmar causa", async () => {
    simularApi({
      "GET /diario": () =>
        json(
          diario({
            comparacao: {
              desde: "2026-11-01",
              ate: "2026-11-20",
              dificeis: { dias: 4, dias_com_gasto: 3, total_centavos: 24000, media_centavos: 6000 },
              outros: { dias: 5, dias_com_gasto: 1, total_centavos: 5000, media_centavos: 1000 },
              causas: [{ causa: "dinheiro", dias: 3 }],
              calculo: { fonte: "motor_deterministico", entradas: [{ nome: "Conta", valor: "noites" }] },
            },
          }),
        ),
    });
    await renderizar(<DiarioDeHumor />);

    const texto = await screen.findByText(/Nos dias difíceis, você gastou em média/);
    expect(texto).toHaveTextContent(/R\$\s60,00.*3 de 4.*R\$\s10,00.*1 de 5/);
    expect(screen.getByText(/dinheiro \(3\)/)).toBeInTheDocument();
    expect(screen.getByText(/não prova que uma coisa causa a outra/)).toBeInTheDocument();
  });

  it("apaga um registro só depois de confirmar", async () => {
    let registros = [REGISTRO];
    const api = simularApi({
      "GET /diario": () => json(diario({ registros })),
      "DELETE /diario/h-1": () => {
        registros = [];
        return semConteudo();
      },
    });
    await renderizar(<DiarioDeHumor />);
    await userEvent.click(await screen.findByText("Ver os registros (1)"));
    await userEvent.click(screen.getByRole("button", { name: /Apagar o registro de/ }));
    expect(api.chamadas.some((c) => c.rota.startsWith("DELETE"))).toBe(false);
    await userEvent.click(
      within(screen.getByRole("group", { name: "Apagar este registro?" })).getByRole("button", { name: "Apagar" }),
    );

    expect(await screen.findByText("Nada anotado ainda.")).toBeInTheDocument();
  });
});
