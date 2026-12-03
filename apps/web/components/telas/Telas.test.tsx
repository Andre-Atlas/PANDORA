import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { INTERVALO_MS, PAUSA_MS } from "@/components/elpis/usePreparo";
import { CHAVE_CRISE } from "@/components/crise/CriseProvider";
import { entregarAElpis } from "@/lib/elpis/entrega";
import { CHAVE_TRILHA } from "@/lib/trilha/progresso";
import {
  AVISO_WEB,
  comSessao,
  CONFERENCIA,
  DADOS_DO_MED,
  ETAPAS,
  FONTE,
  FONTE_WEB,
  json,
  LICAO,
  RESPOSTA,
  SIMULACAO_NA_CONVERSA,
  simularApi,
} from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Elpis } from "./Elpis";
import { Licao } from "./Licao";
import { rotaDaLicao, Trilha } from "./Trilha";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), prefetch: vi.fn() }));
const busca = vi.hoisted(() => ({ atual: "id=rotativo" }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => navegacao,
  useSearchParams: () => new URLSearchParams(busca.atual),
}));

// jsdom não implementa scrollIntoView.
Element.prototype.scrollIntoView = vi.fn();

beforeEach(() => {
  navegacao.push.mockClear();
  busca.atual = "id=rotativo";
  localStorage.clear();
  sessionStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

describe("Elpis", () => {
  async function perguntar(texto: string) {
    const campo = screen.getByRole("textbox", { name: "Pergunte à Elpis" });
    await userEvent.type(campo, `${texto}{Enter}`);
    return campo;
  }

  it("responde com o texto, o marcador da fonte e o cartão com o link oficial", async () => {
    const api = simularApi({ "POST /chat": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    const campo = await perguntar("Qual o prazo do plano?");
    expect(screen.getByText("Qual o prazo do plano?")).toBeInTheDocument();
    expect(await screen.findByText(/O plano pode durar até cinco anos/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver a fonte 1" })).toHaveAttribute("href", expect.stringContaining("-fonte-1"));
    expect(screen.getByText(/Lei 14.181\/2021, Art. 104-A/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Ler no Planalto/ })).toHaveAttribute("href", expect.stringContaining("planalto.gov.br"));
    expect(api.chamadas).toEqual([{ rota: "POST /chat", corpo: { pergunta: "Qual o prazo do plano?" } }]);
    expect(campo).toHaveValue("");
  });

  it("adianta a busca numa pausa da digitação, uma vez por texto, e não depois do envio", async () => {
    comSessao();
    const api = simularApi({
      "POST /chat/preparar": () => new Response(null, { status: 204 }),
      "POST /chat": () => json(RESPOSTA),
    });
    await renderizar(<Elpis />);
    const campo = screen.getByRole("textbox", { name: "Pergunte à Elpis" });
    await userEvent.type(campo, "Qual o prazo do plano");
    await waitFor(() => expect(api.chamadas).toHaveLength(1), { timeout: 2000 });
    expect(api.chamadas[0]).toEqual({ rota: "POST /chat/preparar", corpo: { pergunta: "Qual o prazo do plano" } });
    await userEvent.type(campo, "?{Enter}");
    await screen.findByText(/O plano pode durar até cinco anos/);
    await new Promise((fim) => setTimeout(fim, INTERVALO_MS + 200));
    expect(api.chamadas.map((c) => c.rota)).toEqual(["POST /chat/preparar", "POST /chat"]);
  });

  it("sem conta, não manda o que está sendo digitado", async () => {
    const api = simularApi({});
    await renderizar(<Elpis />);
    await userEvent.type(screen.getByRole("textbox", { name: "Pergunte à Elpis" }), "Qual o prazo do plano");
    await new Promise((fim) => setTimeout(fim, PAUSA_MS + 200));
    expect(api.chamadas).toEqual([]);
  });

  it("marca a página consultada agora na web com selo e mostra o aviso acima das fontes", async () => {
    simularApi({
      "POST /chat": () =>
        json({
          ...RESPOSTA,
          texto: "O plano pode durar até cinco anos [1]. Veja suas dívidas no Registrato [2].",
          citacoes: [FONTE, FONTE_WEB],
          origem_resposta: "misto",
          aviso: AVISO_WEB,
        }),
    });
    await renderizar(<Elpis />);
    await perguntar("Como vejo minhas dívidas?");
    const aviso = await screen.findByRole("note");
    expect(aviso).toHaveTextContent("Consulta na web");
    expect(aviso).toHaveTextContent(AVISO_WEB);
    const selo = screen.getByText("Consultado agora · Banco Central · 24/11/2026");
    expect(selo.closest(".pd-selo")?.querySelector("svg")).not.toBeNull();
    // O selo vai só no cartão da fonte web, e o aviso vem antes das fontes.
    expect(screen.getAllByText(/Consultado agora/)).toHaveLength(1);
    expect(document.getElementById(selo.closest(".app-fonte")?.id ?? "")?.id).toMatch(/-fonte-2$/);
    expect(aviso.compareDocumentPosition(selo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("resposta só do corpus não mostra aviso nem selo de consulta", async () => {
    simularApi({ "POST /chat": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo do plano?");
    expect(await screen.findByText(/O plano pode durar até cinco anos/)).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByText(/Consultado agora/)).not.toBeInTheDocument();
  });

  it("pede para entrar na conta quando não há sessão", async () => {
    simularApi({ "POST /chat": () => json({ title: "Entre de novo para continuar.", status: 401 }, 401) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo do plano?");
    expect(await screen.findByRole("alert")).toHaveTextContent("Entre na sua conta para continuar.");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_ENTRAR);
  });

  it("mostra 'Sem fonte suficiente' quando a Elpis se abstém", async () => {
    simularApi({ "POST /chat": () => json({ ...RESPOSTA, texto: "Não encontrei isso nas fontes oficiais.", abstencao: true, citacoes: [] }) });
    await renderizar(<Elpis />);
    await perguntar("Devo comprar bitcoin?");
    expect(await screen.findByText("Sem fonte suficiente")).toBeInTheDocument();
    expect(screen.getByText("Não encontrei isso nas fontes oficiais.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Ler no/ })).not.toBeInTheDocument();
  });

  it("abre o fluxo de crise quando a resposta traz sinal de crise", async () => {
    simularApi({ "POST /chat": () => json({ ...RESPOSTA, texto: "Sinto muito que esteja tão pesado.", abstencao: true, citacoes: [], crise: true }) });
    await renderizar(<Elpis />);
    await perguntar("não aguento mais, quero sumir");
    expect(await screen.findByText("Apoio agora")).toBeInTheDocument();
    expect(sessionStorage.getItem(CHAVE_CRISE)).toBe("1");
  });

  it("bloqueia o campo enquanto espera e mostra que está consultando as fontes", async () => {
    let liberar: (r: Response) => void = () => {};
    simularApi({ "POST /chat": () => new Promise<Response>((ok) => (liberar = ok)) });
    await renderizar(<Elpis />);
    const campo = await perguntar("Qual o prazo?");
    expect(await screen.findByText(/Consultando as fontes oficiais/)).toBeInTheDocument();
    expect(campo).toBeDisabled();
    liberar(json(RESPOSTA));
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(campo).toBeEnabled();
  });

  it("explica a falha e deixa tentar de novo", async () => {
    let falhar = true;
    simularApi({ "POST /chat": () => (falhar ? json({ title: "x", status: 503 }, 503) : json(RESPOSTA)) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Tente de novo em instantes/);
    falhar = false;
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("uma sugestão envia a pergunta pronta", async () => {
    const api = simularApi({ "POST /chat": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    await userEvent.click(screen.getByRole("button", { name: "O que é o mínimo existencial?" }));
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(api.chamadas[0].corpo).toEqual({ pergunta: "O que é o mínimo existencial?" });
  });

  it("envia o arquivo anexado, com a pergunta digitada, e mostra o veredito", async () => {
    const api = simularApi({
      "POST /chat/anexos": () => json({ ...RESPOSTA, texto: "Não pague.", citacoes: [], verificacao: CONFERENCIA }),
    });
    await renderizar(<Elpis />);
    const arquivo = new File(["%PDF-1.4"], "boleto.pdf", { type: "application/pdf" });
    await userEvent.upload(screen.getByLabelText("Foto, PDF ou áudio para a Elpis"), arquivo);
    expect(screen.getByRole("group", { name: "Arquivo anexado" })).toHaveTextContent("boleto.pdf");
    await perguntar("Posso pagar?");

    expect(await screen.findByText("Pare: não pague nem transfira")).toBeInTheDocument();
    expect(screen.getByText("Arquivo: boleto.pdf")).toBeInTheDocument();
    const corpo = api.chamadas[0].corpo as FormData;
    expect((corpo.get("arquivo") as File).name).toBe("boleto.pdf");
    expect(corpo.get("pergunta")).toBe("Posso pagar?");
    expect(screen.queryByRole("group", { name: "Arquivo anexado" })).not.toBeInTheDocument();
  });

  it("manda só o arquivo quando a pessoa não escreve nada", async () => {
    const api = simularApi({ "POST /chat/anexos": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    await userEvent.upload(
      screen.getByLabelText("Foto, PDF ou áudio para a Elpis"),
      new File(["x"], "print.png", { type: "image/png" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Enviar arquivo" }));
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect((api.chamadas[0].corpo as FormData).has("pergunta")).toBe(false);
  });

  it("desenha a simulação que a pergunta pediu, com todos os valores escritos", async () => {
    simularApi({ "POST /chat": () => json({ ...RESPOSTA, simulacao: SIMULACAO_NA_CONVERSA }) });
    await renderizar(<Elpis />);
    await perguntar("Quanto R$ 500 por mês viram em 1 ano?");
    const lista = await screen.findByRole("list", { name: "Resultado em 1 ano" });
    expect(lista).toHaveTextContent(/Títulos Selic.*6\.341,20/);
    expect(lista).toHaveTextContent(/Poupança.*6\.193,55/);
  });

  it("em golpe com Pix, mostra os dados só quando a pessoa pede e copia com um toque", async () => {
    const api = simularApi({
      "POST /chat": () => json({ ...RESPOSTA, pode_contestar_pix: true }),
      "GET /protecao/med": () => json(DADOS_DO_MED),
    });
    const pessoa = userEvent.setup();
    await renderizar(<Elpis />);
    await pessoa.type(screen.getByRole("textbox", { name: "Pergunte à Elpis" }), "Caí num golpe{Enter}");
    const abrir = await screen.findByText("Dados do Pix para pedir a devolução");
    expect(api.chamadas.map((c) => c.rota)).toEqual(["POST /chat"]);
    await pessoa.click(abrir);
    expect(await screen.findByRole("list", { name: "Pix enviados no prazo" })).toHaveTextContent("Pedir até 27/01/2027");
    await pessoa.click(screen.getByRole("button", { name: "Copiar" }));
    expect(await screen.findByText("Copiado.")).toBeInTheDocument();
    const copiado = await navigator.clipboard.readText();
    expect(copiado).toMatch(/^Pix de R\$\s350,00 em 08\/11\/2026 às 14:30, para PIX LOJA$/);
  });

  it("recusa arquivo acima de 5 MB sem chamar a API", async () => {
    const api = simularApi({});
    await renderizar(<Elpis />);
    await userEvent.upload(
      screen.getByLabelText("Foto, PDF ou áudio para a Elpis"),
      new File([new Uint8Array(5 * 1024 * 1024 + 1)], "enorme.pdf", { type: "application/pdf" }),
    );
    expect(screen.getByRole("alert")).toHaveTextContent("5 MB");
    expect(api.chamadas).toEqual([]);
  });

  it("recebe a pergunta digitada no Início e envia uma vez só", async () => {
    entregarAElpis({ tipo: "pergunta", texto: "O que é CET?" });
    const api = simularApi({ "POST /chat": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(api.chamadas).toEqual([{ rota: "POST /chat", corpo: { pergunta: "O que é CET?" } }]);
  });
});

describe("Elpis por voz", () => {
  const soltar = vi.fn();

  /** Um microfone de mentira: grava um pedaço e entrega ao parar. */
  class GravadorFalso {
    static isTypeSupported = (tipo: string) => tipo.startsWith("audio/webm");
    state = "inactive";
    mimeType = "audio/webm;codecs=opus";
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

  function comMicrofone(getUserMedia: () => Promise<unknown>) {
    vi.stubGlobal("MediaRecorder", GravadorFalso);
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  }

  afterEach(() => {
    soltar.mockClear();
    Reflect.deleteProperty(navigator, "mediaDevices");
  });

  it("grava, envia o áudio pedindo resposta falada e mostra a transcrição", async () => {
    comMicrofone(async () => ({ getTracks: () => [{ stop: soltar }] }));
    const api = simularApi({
      "POST /chat/anexos": () =>
        json({ ...RESPOSTA, transcricao: "quanto posso pagar", audio_wav_base64: "UklGRg==" }),
    });
    await renderizar(<Elpis />);
    await userEvent.click(screen.getByRole("button", { name: "Falar com Elpis" }));
    expect(await screen.findByRole("heading", { name: "Pode falar. Estou ouvindo." })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Parar de gravar" }));

    expect(await screen.findByText("Ouvi: “quanto posso pagar”")).toBeInTheDocument();
    expect(screen.getByLabelText("Resposta em áudio")).toHaveAttribute("src", "data:audio/wav;base64,UklGRg==");
    const corpo = api.chamadas[0].corpo as FormData;
    expect((corpo.get("arquivo") as File).name).toBe("pergunta.webm");
    expect((corpo.get("arquivo") as File).type).toBe("audio/webm");
    expect(corpo.get("gerar_audio")).toBe("true");
    expect(soltar).toHaveBeenCalled();
  });

  it("manda a foto junto com a pergunta falada", async () => {
    comMicrofone(async () => ({ getTracks: () => [{ stop: soltar }] }));
    const api = simularApi({ "POST /chat/anexos": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    await userEvent.upload(
      screen.getByLabelText("Foto, PDF ou áudio para a Elpis"),
      new File(["x"], "print.png", { type: "image/png" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Falar com Elpis" }));
    expect(screen.getByText(/vai junto com o arquivo print\.png/)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Parar de gravar" }));

    expect(await screen.findByText("Arquivo: print.png")).toBeInTheDocument();
    const corpo = api.chamadas[0].corpo as FormData;
    expect((corpo.get("arquivo") as File).name).toBe("print.png");
    expect((corpo.get("audio") as File).name).toBe("pergunta.webm");
    expect(screen.queryByRole("group", { name: "Arquivo anexado" })).not.toBeInTheDocument();
  });

  it("cancelar descarta a gravação e solta o microfone", async () => {
    comMicrofone(async () => ({ getTracks: () => [{ stop: soltar }] }));
    const api = simularApi({});
    await renderizar(<Elpis />);
    await userEvent.click(screen.getByRole("button", { name: "Falar com Elpis" }));
    await screen.findByRole("button", { name: "Parar de gravar" });
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.getByRole("textbox", { name: "Pergunte à Elpis" })).toBeInTheDocument();
    expect(soltar).toHaveBeenCalled();
    expect(api.chamadas).toEqual([]);
  });

  it("em endereço http da rede, avisa que precisa de https e não tenta gravar", async () => {
    const getUserMedia = vi.fn();
    comMicrofone(getUserMedia);
    Object.defineProperty(window, "isSecureContext", { configurable: true, value: false });
    try {
      await renderizar(<Elpis />);
      await userEvent.click(screen.getByRole("button", { name: "Falar com Elpis" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(/https:\/\/ ou por localhost.*escreva a sua pergunta/i);
      expect(getUserMedia).not.toHaveBeenCalled();
    } finally {
      Reflect.deleteProperty(window, "isSecureContext");
    }
  });

  it("sem permissão para o microfone, explica e deixa voltar", async () => {
    comMicrofone(() => Promise.reject(new DOMException("negado", "NotAllowedError")));
    await renderizar(<Elpis />);
    await userEvent.click(screen.getByRole("button", { name: "Falar com Elpis" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/microfone/);
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.getByRole("textbox", { name: "Pergunte à Elpis" })).toBeInTheDocument();
  });
});

describe("Lição", () => {
  const api = () =>
    simularApi({
      "GET /trilha/licoes/rotativo": () => json(LICAO),
      "GET /trilha": () => json(ETAPAS),
      "POST /trilha/licoes/rotativo/porque": () => json({ ...RESPOSTA, texto: "Porque a lei fixa esse teto [1]." }),
    });

  async function abrirPergunta() {
    await renderizar(<Licao />);
    await screen.findByRole("heading", { name: "Rotativo" });
    await userEvent.click(screen.getByRole("button", { name: /Começar as perguntas/ }));
  }

  it("mostra a explicação com a fonte antes das perguntas", async () => {
    api();
    await renderizar(<Licao />);
    expect(await screen.findByRole("heading", { name: "Rotativo" })).toBeInTheDocument();
    expect(screen.getByText(/não passam do valor original/)).toBeInTheDocument();
    expect(screen.getByText("Etapa 3 · Rotativo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Ler no Planalto/ })).toBeInTheDocument();
  });

  it("só segue depois de responder, explica o erro com a fonte e permite trocar a resposta", async () => {
    api();
    await abrirPergunta();
    const seguir = screen.getByRole("button", { name: /Concluir lição/ });
    expect(seguir).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Não há teto/ }));
    expect(screen.getByRole("heading", { name: "Vale rever este ponto" })).toBeInTheDocument();
    expect(screen.getByText(/não pode exceder o valor original/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /O valor original da dívida/ }));
    expect(screen.getByRole("heading", { name: "Isso mesmo" })).toBeInTheDocument();
    expect(seguir).toBeEnabled();
  });

  it("marca com 'Sua resposta' a opção escolhida, errada ou certa, e diz qual é a certa", async () => {
    api();
    await abrirPergunta();
    const errada = screen.getByRole("button", { name: /Não há teto/ });
    await userEvent.click(errada);
    expect(errada).toHaveAttribute("aria-pressed", "true");
    expect(errada).toHaveAttribute("data-estado", "revisar");
    expect(errada).toHaveTextContent("Sua resposta");
    const certa = screen.getByRole("button", { name: /O valor original da dívida/ });
    expect(certa).toHaveAttribute("aria-pressed", "false");
    expect(certa).toHaveAccessibleName(/Resposta certa/);
    expect(certa).not.toHaveTextContent("Sua resposta");
    await userEvent.click(certa);
    expect(certa).toHaveAttribute("aria-pressed", "true");
    expect(certa).toHaveTextContent("Sua resposta");
    expect(errada).toHaveAttribute("aria-pressed", "false");
  });

  it("'Por quê?' pede a explicação à Elpis com a opção escolhida", async () => {
    const simulada = api();
    await abrirPergunta();
    await userEvent.click(screen.getByRole("button", { name: /O dobro da dívida/ }));
    await userEvent.click(screen.getByRole("button", { name: "Por quê?" }));
    expect(await screen.findByRole("heading", { name: "A Elpis explica" })).toBeInTheDocument();
    expect(screen.getByText(/Porque a lei fixa esse teto/)).toBeInTheDocument();
    expect(simulada.chamadas.find((c) => c.rota.endsWith("/porque"))?.corpo).toEqual({ pergunta_idx: 0, opcao: 1 });
  });

  it("concluir guarda o progresso neste navegador e volta à trilha", async () => {
    api();
    await abrirPergunta();
    await userEvent.click(screen.getByRole("button", { name: /O valor original da dívida/ }));
    await userEvent.click(screen.getByRole("button", { name: /Concluir lição/ }));
    expect(JSON.parse(localStorage.getItem(CHAVE_TRILHA) ?? "[]")).toEqual(["rotativo"]);
    expect(navegacao.push).toHaveBeenCalledWith("/trilha");
  });

  it("avisa quando a lição não existe e oferece voltar", async () => {
    simularApi({ "GET /trilha/licoes/rotativo": () => json({ title: "x", status: 404 }, 404), "GET /trilha": () => json(ETAPAS) });
    await renderizar(<Licao />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Não encontrei isso/);
    await userEvent.click(screen.getByRole("button", { name: "Voltar à trilha" }));
    expect(navegacao.push).toHaveBeenCalledWith("/trilha");
  });

  it("sem id na URL pede para escolher uma lição", async () => {
    busca.atual = "";
    api();
    await renderizar(<Licao />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Escolha uma lição/);
  });
});

describe("Trilha", () => {
  it("carrega as etapas da API e continua da primeira pendente", async () => {
    localStorage.setItem(CHAVE_TRILHA, JSON.stringify(["minimo-existencial"]));
    simularApi({ "GET /trilha": () => json(ETAPAS) });
    await renderizar(<Trilha />);
    expect(await screen.findByText(/1 de 3 etapas concluídas/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Juros e CET" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Continuar lição/ }));
    expect(navegacao.push).toHaveBeenCalledWith(rotaDaLicao("juros-e-cet"));
    expect(screen.getByRole("heading", { name: "conheço meus direitos" })).toBeInTheDocument();
  });

  it("na primeira visita oferece 'Começar lição'", async () => {
    simularApi({ "GET /trilha": () => json(ETAPAS) });
    await renderizar(<Trilha />);
    expect(await screen.findByText(/0 de 3 etapas concluídas/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Começar lição/ })).toBeInTheDocument();
  });

  it("com tudo concluído mostra a trilha completa", async () => {
    localStorage.setItem(CHAVE_TRILHA, JSON.stringify(ETAPAS.map((e) => e.licao_id)));
    simularApi({ "GET /trilha": () => json(ETAPAS) });
    await renderizar(<Trilha />);
    expect(await screen.findByRole("heading", { name: "Trilha concluída" })).toBeInTheDocument();
  });

  it("explica a falha e deixa tentar de novo", async () => {
    let falhar = true;
    simularApi({ "GET /trilha": () => (falhar ? json({ title: "x", status: 500 }, 500) : json(ETAPAS)) });
    await renderizar(<Trilha />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Algo deu errado/);
    falhar = false;
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText(/0 de 3 etapas concluídas/)).toBeInTheDocument();
  });
});
