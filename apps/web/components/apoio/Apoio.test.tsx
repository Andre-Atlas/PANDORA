import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CascaApp } from "@/components/CascaApp";
import { CHAVE_CRISE } from "@/components/crise/CriseProvider";
import { Guardiao } from "@/components/telas/Guardiao";
import { Verificacao } from "@/components/telas/Verificacao";
import type { AvisoDoContato, Contato, Contatos } from "@/lib/api/tipos";
import { APOSTAS, comSessao, CONFERENCIA, CONSENTIMENTO, json, simularApi, TRAVA } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { AvisosRecebidos } from "./AvisosRecebidos";
import { ContatoDeConfianca } from "./ContatoDeConfianca";
import { PedirContato } from "./PedirContato";

vi.mock("next/navigation", () => ({
  usePathname: () => "/inicio/conta",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

const ANA: Contato = {
  id: "v-1",
  nome: "Ana",
  seu_nome: "Diego",
  avisos: ["golpe"],
  situacao: "ativo",
  criado_em: "2026-11-20T10:00:00Z",
  expira_em: "2026-11-27T10:00:00Z",
  aceito_em: "2026-11-21T10:00:00Z",
  avisos_enviados: [],
};

const contatos = (mudancas: Partial<Contatos> = {}): Contatos => ({
  contatos: [],
  sou_contato_de: [],
  consentimento_ativo: true,
  maximo: 3,
  ...mudancas,
});

const semConteudo = () => new Response(null, { status: 204 });

describe("Contato de confiança", () => {
  it("só convida depois da autorização própria", async () => {
    let ativo = false;
    const api = simularApi({
      "GET /contatos": () => json(contatos({ consentimento_ativo: ativo })),
      "POST /consentimentos": () => {
        ativo = true;
        return json(CONSENTIMENTO, 201);
      },
    });
    await renderizar(<ContatoDeConfianca />);
    await screen.findByText("Nenhum aviso sai sem a sua autorização.");
    expect(screen.queryByRole("form", { name: "Convidar contato de confiança" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Autorizar avisos a quem eu escolher" }));

    expect(await screen.findByText("Convidar alguém")).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /consentimentos")?.corpo).toMatchObject({
      finalidade: "contato_de_confianca",
    });
  });

  it("cria o convite sem nada marcado de antemão e mostra o código", async () => {
    const api = simularApi({
      "GET /contatos": () => json(contatos()),
      "POST /contatos": () => json({ contato: { ...ANA, situacao: "pendente" }, codigo: "ABCD2345" }, 201),
    });
    await renderizar(<ContatoDeConfianca />);
    await userEvent.click(await screen.findByText("Convidar alguém"));
    const formulario = screen.getByRole("form", { name: "Convidar contato de confiança" });
    for (const caixa of within(formulario).getAllByRole("checkbox")) expect(caixa).not.toBeChecked();

    await userEvent.type(within(formulario).getByLabelText("Como você aparece nos avisos"), "Diego");
    await userEvent.type(within(formulario).getByLabelText("Nome da pessoa"), "Ana");
    await userEvent.click(within(formulario).getByRole("checkbox", { name: /sinais de golpe/ }));
    await userEvent.click(within(formulario).getByRole("button", { name: /Criar convite/ }));

    const convite = await screen.findByRole("group", { name: "Convite criado" });
    expect(convite).toHaveTextContent("ABCD 2345");
    expect(api.chamadas.find((c) => c.rota === "POST /contatos")?.corpo).toEqual({
      seu_nome: "Diego",
      nome_do_contato: "Ana",
      avisos: ["golpe"],
    });
  });

  it("muda o que a pessoa recebe e remove com confirmação", async () => {
    let lista = [ANA];
    const api = simularApi({
      "GET /contatos": () => json(contatos({ contatos: lista })),
      "PATCH /contatos/v-1": () => json(ANA),
      "DELETE /contatos/v-1": () => {
        lista = [];
        return semConteudo();
      },
    });
    await renderizar(<ContatoDeConfianca />);
    const deAna = await screen.findByRole("group", { name: "Avisar Ana" });
    await userEvent.click(within(deAna).getByRole("checkbox", { name: /pausa noturna/ }));
    await waitFor(() =>
      expect(api.chamadas.find((c) => c.rota === "PATCH /contatos/v-1")?.corpo).toEqual({
        avisos: ["golpe", "trava_noturna"],
      }),
    );

    await userEvent.click(screen.getByRole("button", { name: "Remover Ana" }));
    expect(api.chamadas.map((c) => c.rota)).not.toContain("DELETE /contatos/v-1");
    await userEvent.click(screen.getByRole("button", { name: "Remover" }));
    await waitFor(() => expect(screen.queryByText("Ana")).not.toBeInTheDocument());
  });

  it("mostra o que pode chegar antes de aceitar um convite", async () => {
    let apoio: Contatos["sou_contato_de"] = [];
    const api = simularApi({
      "GET /contatos": () => json(contatos({ sou_contato_de: apoio })),
      "POST /contatos/convites/consulta": () =>
        json({ de: "Diego", avisos: ["golpe"], exemplos: ["Diego pediu para você entrar em contato."] }),
      "POST /contatos/convites/aceite": () => {
        apoio = [{ id: "v-9", nome: "Diego", avisos: ["golpe"], aceito_em: "2026-11-30T10:00:00Z" }];
        return json(apoio[0], 201);
      },
    });
    await renderizar(<ContatoDeConfianca />);
    await userEvent.type(await screen.findByLabelText("Código do convite"), "abcd 2345");
    await userEvent.click(screen.getByRole("button", { name: /Ver convite/ }));

    const previa = await screen.findByRole("group", { name: "Convite de Diego" });
    expect(previa).toHaveTextContent("Diego pediu para você entrar em contato.");
    expect(api.chamadas.map((c) => c.rota)).not.toContain("POST /contatos/convites/aceite");
    await userEvent.click(within(previa).getByRole("button", { name: "Aceitar" }));

    expect(await screen.findByRole("button", { name: "Deixar de ser contato de Diego" })).toBeInTheDocument();
  });
});

const AVISO: AvisoDoContato = {
  id: "a-1",
  tipo: "pedido_de_ajuda",
  de: "Diego",
  texto: "Diego pediu para você entrar em contato.",
  criado_em: "2026-11-30T10:00:00Z",
  lido_em: null,
};

describe("Avisos recebidos", () => {
  it("mostra só os novos e some depois de visto", async () => {
    let avisos = [AVISO, { ...AVISO, id: "a-0", texto: "Aviso antigo", lido_em: "2026-11-29T10:00:00Z" }];
    simularApi({
      "GET /avisos": () => json(avisos),
      "POST /avisos/a-1/leitura": () => {
        avisos = avisos.map((a) => ({ ...a, lido_em: "2026-11-30T11:00:00Z" }));
        return json(avisos[0]);
      },
    });
    await renderizar(<AvisosRecebidos />);
    expect(await screen.findByText("Diego pediu para você entrar em contato.")).toBeInTheDocument();
    expect(screen.queryByText("Aviso antigo")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Já vi o aviso de Diego" }));
    await waitFor(() => expect(screen.queryByText(AVISO.texto)).not.toBeInTheDocument());
  });
});

describe("Pedir para me chamarem", () => {
  it("só aparece para quem tem contato que aceitou", async () => {
    const api = simularApi({
      "GET /contatos": () => json(contatos({ contatos: [{ ...ANA, situacao: "pendente" }] })),
    });
    await renderizar(<PedirContato />);
    await waitFor(() => expect(api.chamadas.length).toBeGreaterThan(0));
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("na tela de apoio, avisa os contatos sem tirar o CVV do lugar", async () => {
    sessionStorage.setItem(CHAVE_CRISE, "1");
    simularApi({
      "GET /contatos": () => json(contatos({ contatos: [ANA, { ...ANA, id: "v-2", nome: "Bia" }] })),
      "POST /contatos/pedidos-de-ajuda": () => json({ avisados: 2, ja_avisados: 0 }),
    });
    await renderizar(
      <CascaApp>
        <p>Início</p>
      </CascaApp>,
    );
    const botao = await screen.findByRole("button", { name: /Pedir para Ana e Bia me chamar/ });
    expect(screen.getByRole("link", { name: /CVV: 188/ }).compareDocumentPosition(botao)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );

    await userEvent.click(botao);
    expect(await screen.findByText(/Avisei 2 contatos/)).toHaveTextContent("se for urgente, ligue");
  });

  it("se a API falhar, a tela de apoio continua inteira", async () => {
    sessionStorage.setItem(CHAVE_CRISE, "1");
    const api = simularApi({ "GET /contatos": () => json({ title: "x", status: 500 }, 500) });
    await renderizar(
      <CascaApp>
        <p>Início</p>
      </CascaApp>,
    );
    await waitFor(() => expect(api.chamadas.length).toBeGreaterThan(0));
    expect(screen.getByRole("link", { name: /CVV: 188/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("Transparência", () => {
  it("depois de um golpe, diz quantos souberam e oferece pedir contato", async () => {
    simularApi({
      "POST /verificacoes": () => json({ ...CONFERENCIA, contatos_avisados: 1 }),
      "GET /contatos": () => json(contatos({ contatos: [ANA] })),
    });
    await renderizar(<Verificacao />);
    await userEvent.type(screen.getByLabelText("Linha digitável do boleto"), "123");
    await userEvent.click(screen.getByRole("button", { name: /Conferir/ }));

    expect(await screen.findByRole("note")).toHaveTextContent(
      "1 contato de confiança recebeu um aviso de golpe, sem ver o documento nem valores.",
    );
    expect(await screen.findByRole("button", { name: /Pedir para Ana me chamar/ })).toBeInTheDocument();
  });

  it("ao pedir para desligar a pausa, diz que o contato foi avisado", async () => {
    let travas = [TRAVA];
    simularApi({
      "GET /apostas": () => json(APOSTAS),
      "GET /apostas/repasse": () => json({ aviso: null }),
      "GET /travas": () => json(travas),
      "POST /travas/tr-1/desligamento": () => {
        travas = [{ ...TRAVA, situacao: "desligando", desliga_em: "2026-12-03T10:00:00-03:00" }];
        return json({ ...travas[0], contatos_avisados: 1 });
      },
    });
    await renderizar(<Guardiao />);
    await userEvent.click(screen.getByRole("radio", { name: "Apostas" }));
    await userEvent.click(await screen.findByRole("switch", { name: /Pausa noturna/ }));

    expect(await screen.findByText("1 contato de confiança foi avisado deste pedido.")).toBeInTheDocument();
  });
});
