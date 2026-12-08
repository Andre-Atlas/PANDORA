import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { INTERVALO_MS, PAUSA_MS } from "@/components/elpis/usePreparo";
import { CHAVE_CRISE } from "@/components/crise/CriseProvider";
import { entregarAElpis } from "@/lib/elpis/entrega";
import { CHAVE_TRILHA } from "@/lib/trilha/progresso";
import { guardarResposta, lerRespostas } from "@/lib/trilha/respostas";
import {
  AVISO_WEB,
  CICLO,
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
    const api = simularApi({ "POST /chat/fluxo": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    const campo = await perguntar("Qual o prazo do plano?");
    expect(screen.getByText("Qual o prazo do plano?")).toBeInTheDocument();
    expect(await screen.findByText(/O plano pode durar até cinco anos/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver a fonte 1" })).toHaveAttribute("href", expect.stringContaining("-fonte-1"));
    expect(screen.getByText(/Lei 14.181\/2021, Art. 104-A/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Ler no Planalto/ })).toHaveAttribute("href", expect.stringContaining("planalto.gov.br"));
    expect(api.chamadas).toEqual([{ rota: "POST /chat/fluxo", corpo: { pergunta: "Qual o prazo do plano?" } }]);
    expect(campo).toHaveValue("");
  });

  it("adianta a busca numa pausa da digitação, uma vez por texto, e não depois do envio", async () => {
    comSessao();
    const api = simularApi({
      "POST /chat/preparar": () => new Response(null, { status: 204 }),
      "POST /chat/fluxo": () => json(RESPOSTA),
    });
    await renderizar(<Elpis />);
    const campo = screen.getByRole("textbox", { name: "Pergunte à Elpis" });
    await userEvent.type(campo, "Qual o prazo do plano");
    await waitFor(() => expect(api.chamadas).toHaveLength(1), { timeout: 2000 });
    expect(api.chamadas[0]).toEqual({ rota: "POST /chat/preparar", corpo: { pergunta: "Qual o prazo do plano" } });
    await userEvent.type(campo, "?{Enter}");
    await screen.findByText(/O plano pode durar até cinco anos/);
    await new Promise((fim) => setTimeout(fim, INTERVALO_MS + 200));
    expect(api.chamadas.map((c) => c.rota)).toEqual(["POST /chat/preparar", "POST /chat/fluxo"]);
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
      "POST /chat/fluxo": () =>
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
    simularApi({ "POST /chat/fluxo": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo do plano?");
    expect(await screen.findByText(/O plano pode durar até cinco anos/)).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByText(/Consultado agora/)).not.toBeInTheDocument();
  });

  it("pede para entrar na conta quando não há sessão", async () => {
    simularApi({ "POST /chat/fluxo": () => json({ title: "Entre de novo para continuar.", status: 401 }, 401) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo do plano?");
    expect(await screen.findByRole("alert")).toHaveTextContent("Entre na sua conta para continuar.");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_ENTRAR);
  });

  it("mostra 'Sem fonte suficiente' quando a Elpis se abstém", async () => {
    simularApi({ "POST /chat/fluxo": () => json({ ...RESPOSTA, texto: "Não encontrei isso nas fontes oficiais.", abstencao: true, citacoes: [] }) });
    await renderizar(<Elpis />);
    await perguntar("Devo comprar bitcoin?");
    expect(await screen.findByText("Sem fonte suficiente")).toBeInTheDocument();
    expect(screen.getByText("Não encontrei isso nas fontes oficiais.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Ler no/ })).not.toBeInTheDocument();
  });

  it("abre o fluxo de crise quando a resposta traz sinal de crise", async () => {
    simularApi({ "POST /chat/fluxo": () => json({ ...RESPOSTA, texto: "Sinto muito que esteja tão pesado.", abstencao: true, citacoes: [], crise: true }) });
    await renderizar(<Elpis />);
    await perguntar("não aguento mais, quero sumir");
    expect(await screen.findByText("Apoio agora")).toBeInTheDocument();
    expect(sessionStorage.getItem(CHAVE_CRISE)).toBe("1");
  });

  it("bloqueia o campo enquanto espera e mostra que está consultando as fontes", async () => {
    let liberar: (r: Response) => void = () => {};
    simularApi({ "POST /chat/fluxo": () => new Promise<Response>((ok) => (liberar = ok)) });
    await renderizar(<Elpis />);
    const campo = await perguntar("Qual o prazo?");
    expect(await screen.findByText(/Consultando as fontes oficiais/)).toBeInTheDocument();
    expect(campo).toBeDisabled();
    liberar(json(RESPOSTA));
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(campo).toBeEnabled();
  });

  it("mostra o rascunho enquanto a Elpis escreve e troca pela resposta conferida no fim", async () => {
    const codificar = new TextEncoder();
    let enviar: (texto: string) => void = () => {};
    let fechar: () => void = () => {};
    const corpo = new ReadableStream<Uint8Array>({
      start(controle) {
        enviar = (texto) => controle.enqueue(codificar.encode(texto));
        fechar = () => controle.close();
      },
    });
    simularApi({
      "POST /chat/fluxo": () => new Response(corpo, { headers: { "Content-Type": "text/event-stream" } }),
    });
    await renderizar(<Elpis />);
    const campo = await perguntar("Qual o prazo?");
    enviar('event: parcial\ndata: {"texto": "O plano pode "}\n\n');
    enviar('event: parcial\ndata: {"texto": "durar"}\n\n');
    expect(await screen.findByText("O plano pode durar")).toBeInTheDocument();
    expect(screen.getByText(/Escrevendo e conferindo as fontes/)).toBeInTheDocument();
    expect(campo).toBeDisabled();
    enviar(`event: final\ndata: ${JSON.stringify(RESPOSTA)}\n\n`);
    fechar();
    expect(await screen.findByRole("link", { name: "Ver a fonte 1" })).toBeInTheDocument();
    expect(screen.queryByText(/Escrevendo e conferindo/)).not.toBeInTheDocument();
    expect(campo).toBeEnabled();
  });

  it("erro no meio do fluxo vira aviso e deixa tentar de novo", async () => {
    const sse = 'event: erro\ndata: {"type": "urn:pandora:erro:elpis-indisponivel", "title": "A Elpis não está disponível agora.", "status": 503}\n\n';
    simularApi({ "POST /chat/fluxo": () => new Response(sse, { headers: { "Content-Type": "text/event-stream" } }) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/A Elpis não está disponível agora. Tente de novo/);
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("explica a falha e deixa tentar de novo", async () => {
    let falhar = true;
    simularApi({ "POST /chat/fluxo": () => (falhar ? json({ title: "x", status: 503 }, 503) : json(RESPOSTA)) });
    await renderizar(<Elpis />);
    await perguntar("Qual o prazo?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Tente de novo em instantes/);
    falhar = false;
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("uma sugestão envia a pergunta pronta", async () => {
    const api = simularApi({ "POST /chat/fluxo": () => json(RESPOSTA) });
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
    simularApi({ "POST /chat/fluxo": () => json({ ...RESPOSTA, simulacao: SIMULACAO_NA_CONVERSA }) });
    await renderizar(<Elpis />);
    await perguntar("Quanto R$ 500 por mês viram em 1 ano?");
    const lista = await screen.findByRole("list", { name: "Resultado em 1 ano" });
    expect(lista).toHaveTextContent(/Títulos Selic.*6\.341,20/);
    expect(lista).toHaveTextContent(/Poupança.*6\.193,55/);
  });

  it("em golpe com Pix, mostra os dados só quando a pessoa pede e copia com um toque", async () => {
    const api = simularApi({
      "POST /chat/fluxo": () => json({ ...RESPOSTA, pode_contestar_pix: true }),
      "GET /protecao/med": () => json(DADOS_DO_MED),
    });
    const pessoa = userEvent.setup();
    await renderizar(<Elpis />);
    await pessoa.type(screen.getByRole("textbox", { name: "Pergunte à Elpis" }), "Caí num golpe{Enter}");
    const abrir = await screen.findByText("Dados do Pix para pedir a devolução");
    expect(api.chamadas.map((c) => c.rota)).toEqual(["POST /chat/fluxo"]);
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
    const api = simularApi({ "POST /chat/fluxo": () => json(RESPOSTA) });
    await renderizar(<Elpis />);
    expect(await screen.findByText(/O plano pode durar/)).toBeInTheDocument();
    expect(api.chamadas).toEqual([{ rota: "POST /chat/fluxo", corpo: { pergunta: "O que é CET?" } }]);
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

  it("nada vem marcado nem revelado antes de a pessoa escolher", async () => {
    api();
    await abrirPergunta();
    const opcoes = screen.getAllByRole("button", { pressed: false });
    expect(opcoes.filter((b) => b.getAttribute("data-estado"))).toHaveLength(5);
    for (const b of opcoes.filter((o) => o.getAttribute("data-estado"))) {
      expect(b).toHaveAttribute("data-estado", "neutra");
      expect(b).not.toHaveAccessibleName(/Resposta certa/);
    }
    expect(screen.queryByText(/juros e encargos param no valor original/)).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Isso mesmo" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Seguir/ })).toBeDisabled();
  });

  it("depois da escolha mostra, em cada alternativa, por que está certa ou errada, sem chamar a API", async () => {
    const simulada = api();
    await abrirPergunta();
    const antes = simulada.chamadas.length;
    await userEvent.click(screen.getByRole("button", { name: /Não há teto/ }));
    expect(screen.getByRole("heading", { name: "Vale rever este ponto" })).toBeInTheDocument();
    expect(screen.getByText(/não pode exceder o valor original/)).toBeInTheDocument();
    for (const o of LICAO.perguntas[0].opcoes) {
      expect(screen.getByText(o.explicacao.replace(" [1].", ""), { exact: false })).toBeInTheDocument();
    }
    expect(simulada.chamadas.length).toBe(antes);
    expect(screen.getByRole("button", { name: /Seguir/ })).toBeEnabled();
  });

  it("a primeira escolha vale: as explicações já estão na tela, então a resposta não muda", async () => {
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
    await userEvent.click(certa);
    expect(certa).toHaveAttribute("aria-pressed", "false");
    expect(errada).toHaveAttribute("aria-pressed", "true");
  });

  it("embaralha as cinco alternativas a cada exibição", async () => {
    api();
    const sorteio = vi.spyOn(Math, "random");
    sorteio.mockReturnValue(0); // Fisher–Yates com 0: a primeira alternativa vai para o fim
    await abrirPergunta();
    const textos = () =>
      screen
        .getAllByRole("button")
        .filter((b) => b.getAttribute("data-estado"))
        .map((b) => b.textContent);
    expect(textos()[4]).toContain("O valor original da dívida");
    expect(textos()[0]).not.toContain("O valor original da dívida");
    sorteio.mockReturnValue(0.999); // nada troca de lugar
    await userEvent.click(screen.getByRole("button", { name: "Voltar" }));
    await userEvent.click(screen.getByRole("button", { name: /Começar as perguntas/ }));
    expect(textos()[0]).toContain("O valor original da dívida");
    sorteio.mockRestore();
  });

  it("voltar a uma pergunta não leva a resposta da seguinte (bug das respostas automáticas)", async () => {
    api();
    await abrirPergunta();
    await userEvent.click(screen.getByRole("button", { name: /O dobro da dívida/ }));
    await userEvent.click(screen.getByRole("button", { name: /Seguir/ }));
    expect(screen.getByRole("heading", { name: /portabilidade da fatura/ })).toBeInTheDocument();
    // A segunda ainda não foi respondida: nada marcado.
    expect(screen.queryByText("Sua resposta")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Concluir lição/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Só o banco/ }));
    await userEvent.click(screen.getByRole("button", { name: "Voltar" }));
    // De volta à primeira: só a resposta dela, a mesma de antes.
    expect(screen.getByRole("button", { name: /O dobro da dívida/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByText("Sua resposta")).toHaveLength(1);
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

  it("concluir guarda o progresso e as respostas neste navegador e volta à trilha", async () => {
    api();
    await abrirPergunta();
    await userEvent.click(screen.getByRole("button", { name: /O valor original da dívida/ }));
    await userEvent.click(screen.getByRole("button", { name: /Seguir/ }));
    await userEvent.click(screen.getByRole("button", { name: /Ninguém/ }));
    await userEvent.click(screen.getByRole("button", { name: /Concluir lição/ }));
    expect(JSON.parse(localStorage.getItem(CHAVE_TRILHA) ?? "[]")).toEqual(["rotativo"]);
    expect(lerRespostas("rotativo")).toEqual({ 0: 0, 1: 2 });
    expect(navegacao.push).toHaveBeenCalledWith("/trilha");
  });

  it("na revisão mostra a resposta guardada e as explicações", async () => {
    guardarResposta("rotativo", 0, 2);
    busca.atual = "id=rotativo&rever=1";
    api();
    await renderizar(<Licao />);
    expect(await screen.findByText(/Revisão · Etapa 3/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Rever as perguntas/ }));
    expect(screen.getByRole("button", { name: /Não há teto/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/a lei criou um teto justamente para isso/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Seguir/ }));
    await userEvent.click(screen.getByRole("button", { name: /Voltar à trilha/ }));
    expect(localStorage.getItem(CHAVE_TRILHA)).toBeNull(); // rever não conta como concluir de novo
  });

  it("abre a lição de um ciclo do Aprender mais pela rota com conta", async () => {
    comSessao();
    busca.atual = `id=cheque-especial-c2&ciclo=${CICLO.id}`;
    const simulada = simularApi({
      [`GET /trilha/ciclos/${CICLO.id}/licoes/cheque-especial-c2`]: () =>
        json({ ...LICAO, id: "cheque-especial-c2", titulo: "Cheque especial" }),
      "GET /trilha/ciclos": () => json([CICLO]),
    });
    await renderizar(<Licao />);
    expect(await screen.findByText("Etapa 1 · Cheque especial")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Começar as perguntas/ }));
    await userEvent.click(screen.getByRole("button", { name: /O valor original da dívida/ }));
    expect(screen.queryByRole("button", { name: "Por quê?" })).not.toBeInTheDocument();
    expect(lerRespostas(`${CICLO.id}/cheque-especial-c2`)).toEqual({ 0: 0 });
    expect(simulada.pedidos[0].init?.headers).toMatchObject({ Authorization: "Bearer token-de-teste" });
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

  it("ao fim da trilha, sem conta, convida a entrar para aprender mais", async () => {
    localStorage.setItem(CHAVE_TRILHA, JSON.stringify(ETAPAS.map((e) => e.licao_id)));
    simularApi({ "GET /trilha": () => json(ETAPAS) });
    await renderizar(<Trilha />);
    expect(await screen.findByRole("link", { name: /Entrar para aprender mais/ })).toHaveAttribute("href", "/entrar");
  });

  it("'Aprender mais' gera um ciclo novo, que passa a ser a trilha atual, e o antigo fica para rever", async () => {
    comSessao();
    localStorage.setItem(CHAVE_TRILHA, JSON.stringify(ETAPAS.map((e) => e.licao_id)));
    const simulada = simularApi({
      "GET /trilha": () => json(ETAPAS),
      "GET /trilha/ciclos": () => json([]),
      "POST /trilha/ciclos": () => json(CICLO, 201),
    });
    await renderizar(<Trilha />);
    await userEvent.click(await screen.findByRole("button", { name: /Aprender mais/ }));
    expect(await screen.findByText(/Ciclo 2 · 04\/12\/2026 · 0 de 2 etapas concluídas/)).toBeInTheDocument();
    expect(simulada.chamadas.filter((c) => c.rota === "POST /trilha/ciclos")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: /Começar lição/ }));
    expect(navegacao.push).toHaveBeenCalledWith(rotaDaLicao("cheque-especial-c2", { ciclo: CICLO.id }));
    const rever = screen.getByRole("region", { name: "Trilha inicial" });
    expect(rever).toHaveTextContent("Rever Rotativo");
  });

  it("mostra o ciclo mais novo e, quando ele termina, oferece aprender mais de novo", async () => {
    comSessao();
    localStorage.setItem(
      CHAVE_TRILHA,
      JSON.stringify([...ETAPAS.map((e) => e.licao_id), ...CICLO.etapas.map((e) => `${CICLO.id}/${e.licao_id}`)]),
    );
    simularApi({ "GET /trilha": () => json(ETAPAS), "GET /trilha/ciclos": () => json([CICLO]) });
    await renderizar(<Trilha />);
    expect(await screen.findByRole("heading", { name: "Ciclo concluído" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Aprender mais/ })).toBeInTheDocument();
    const ciclo = screen.getByRole("region", { name: /Ciclo 2/ });
    expect(ciclo.querySelector("a")).toHaveAttribute(
      "href",
      rotaDaLicao("cheque-especial-c2", { ciclo: CICLO.id, rever: true }),
    );
  });

  it("explica quando não deu para gerar lições novas", async () => {
    comSessao();
    localStorage.setItem(CHAVE_TRILHA, JSON.stringify(ETAPAS.map((e) => e.licao_id)));
    simularApi({
      "GET /trilha": () => json(ETAPAS),
      "GET /trilha/ciclos": () => json([]),
      "POST /trilha/ciclos": () => json({ title: "Não consegui montar lições novas agora.", status: 503 }, 503),
    });
    await renderizar(<Trilha />);
    await userEvent.click(await screen.findByRole("button", { name: /Aprender mais/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Não consegui montar lições novas/);
  });

  it("lição só respondida pela metade também aparece para rever", async () => {
    guardarResposta("juros-e-cet", 0, 1);
    simularApi({ "GET /trilha": () => json(ETAPAS) });
    await renderizar(<Trilha />);
    expect(await screen.findByRole("link", { name: "Rever Juros e CET" })).toHaveAttribute(
      "href",
      rotaDaLicao("juros-e-cet", { rever: true }),
    );
  });
});
