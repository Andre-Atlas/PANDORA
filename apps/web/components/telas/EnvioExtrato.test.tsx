import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TemaProvider } from "@/components/TemaProvider";
import { ROTA_PROTEGER_CONTA } from "@/lib/navegacao";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";
import { comSessao, json, simularApi } from "@/test/apiFalsa";
import { EnvioExtrato } from "./EnvioExtrato";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/inicio",
  useRouter: () => navegacao,
}));

const APOSTAS = {
  desde: "2026-09-01",
  ate: "2026-11-30",
  quantidade: 9,
  apostado_centavos: 110_000,
  noturnas: 7,
};
const extrato = (id: string, extra: object = {}) => ({
  id,
  nome_arquivo: `${id}.jpg`,
  status: "concluido",
  transacoes_importadas: 4,
  avisos: [],
  recebido_em: "",
  ...extra,
});
const print = (nome: string) => new File(["imagem"], nome, { type: "image/jpeg" });

async function renderizar(onConcluido = vi.fn()) {
  render(
    <TemaProvider>
      <PandoraProvider>
        <EnvioExtrato primeiro onConcluido={onConcluido} />
      </PandoraProvider>
    </TemaProvider>,
  );
  await screen.findByRole("button", { name: "Escolher arquivo" });
  return onConcluido;
}

/** Um aparelho com a voz em português que o teste pedir. */
function comVoz(localService: boolean) {
  const falas: string[] = [];
  vi.stubGlobal(
    "SpeechSynthesisUtterance",
    class {
      constructor(public text: string) {}
    },
  );
  vi.stubGlobal("speechSynthesis", {
    getVoices: () => [{ lang: "pt-BR", localService }],
    speak: (fala: { text: string }) => falas.push(fala.text),
    cancel: vi.fn(),
  });
  return falas;
}

beforeEach(() => {
  navegacao.push.mockClear();
  localStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

describe("Envio de extrato", () => {
  it("aceita a planilha arrastada para o cartão e explica como baixar o extrato", async () => {
    const api = simularApi({
      "POST /extratos": () => json(extrato("planilha", { nome_arquivo: "extrato.xlsx" }), 202),
      "GET /apostas": () => json({ ...APOSTAS, quantidade: 0 }),
    });
    const onConcluido = await renderizar();
    expect(screen.getByLabelText("Extrato ou fatura")).toHaveAttribute("accept", expect.stringContaining(".xlsx"));
    expect(screen.getByText("Como baixar o extrato do seu banco")).toBeInTheDocument();
    expect(screen.getByText(/prefira/)).toHaveTextContent(/OFX/);

    const planilha = new File(["PK"], "extrato.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    fireEvent.drop(screen.getByTestId("soltar-arquivo"), { dataTransfer: { files: [planilha] } });

    expect(await screen.findByText(/extrato\.xlsx: 4 transações lidas/)).toBeInTheDocument();
    expect(api.chamadas.filter((c) => c.rota === "POST /extratos")).toHaveLength(1);
    expect(onConcluido).toHaveBeenCalled();
  });

  it("manda vários prints, um de cada vez, e pergunta sobre as apostas encontradas", async () => {
    let enviados = 0;
    const api = simularApi({
      "POST /extratos": () => json(extrato(`print-${++enviados}`), 202),
      "GET /apostas": () => json(APOSTAS),
    });
    const falas = comVoz(true);
    const onConcluido = await renderizar();

    await userEvent.upload(screen.getByLabelText("Extrato ou fatura"), [print("1.jpg"), print("2.jpg")]);

    expect(await screen.findByText(/print-2\.jpg: 4 transações lidas/)).toBeInTheDocument();
    expect(screen.getByText(/print-1\.jpg: 4 transações lidas/)).toBeInTheDocument();
    expect(api.chamadas.filter((c) => c.rota === "POST /extratos")).toHaveLength(2);
    expect(onConcluido).toHaveBeenCalled();
    const pergunta = await screen.findByText(/Encontrei 9 envios para sites de aposta/);
    expect(api.pedidos.find((p) => p.rota === "GET /apostas")?.busca).toBe("?meses=12");
    expect(pergunta).toHaveTextContent(/R\$\s1\.100,00\. 7 foram entre 23h e 6h\. Você reconhece esses envios\?/);

    await userEvent.click(screen.getByRole("button", { name: "Ouvir" }));
    expect(falas).toEqual([pergunta.textContent]);

    await userEvent.click(screen.getByRole("button", { name: "Não fui eu" }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_PROTEGER_CONTA);
  });

  it("não usa voz que fala fora do aparelho e aceita o reconhecimento sem cobrança", async () => {
    simularApi({
      "POST /extratos": () => json(extrato("print"), 202),
      "GET /apostas": () => json(APOSTAS),
    });
    comVoz(false);
    await renderizar();
    await userEvent.upload(screen.getByLabelText("Extrato ou fatura"), print("1.jpg"));

    await userEvent.click(await screen.findByRole("button", { name: "Reconheço" }));

    expect(screen.queryByRole("button", { name: "Ouvir" })).not.toBeInTheDocument();
    expect(screen.getByText(/retrato completo das apostas fica no Guardião/)).toBeInTheDocument();
  });

  it("um print ilegível não impede os outros, e sem lançamento novo não pergunta nada", async () => {
    let enviados = 0;
    const api = simularApi({
      "POST /extratos": () =>
        ++enviados === 1
          ? json(extrato("ruim", { status: "falhou", avisos: ["Nenhum lançamento legível na imagem."] }), 202)
          : json(extrato("repetido", { transacoes_importadas: 0 }), 202),
    });
    await renderizar();
    await userEvent.upload(screen.getByLabelText("Extrato ou fatura"), [print("a.jpg"), print("b.jpg")]);

    expect(await screen.findByRole("alert")).toHaveTextContent("a.jpg: Nenhum lançamento legível na imagem.");
    expect(await screen.findByText(/repetido\.jpg: 0 transações lidas/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Escolher arquivo" })).toBeEnabled());
    expect(api.chamadas.some((c) => c.rota === "GET /apostas")).toBe(false);
  });

  it(
    "acompanha a leitura da imagem até terminar",
    async () => {
      simularApi({
        "POST /extratos": () => json(extrato("lento", { status: "processando", transacoes_importadas: null }), 202),
        "GET /extratos/lento": () => json(extrato("lento", { transacoes_importadas: 2 })),
        "GET /apostas": () => json({ ...APOSTAS, quantidade: 0 }),
      });
      await renderizar();
      await userEvent.upload(screen.getByLabelText("Extrato ou fatura"), print("lento.jpg"));

      expect(await screen.findByText(/Prints e fotos levam alguns minutos/)).toBeInTheDocument();
      expect(await screen.findByText(/lento\.jpg: 2 transações lidas/, {}, { timeout: 6000 })).toBeInTheDocument();
      expect(screen.queryByText(/Você reconhece/)).not.toBeInTheDocument();
    },
    10_000,
  );
});
