import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  AcessosDeCuidado,
  CustosDoCuidado,
  LancamentoDoCuidado,
  PainelDoCuidado as Painel,
  RelatorioDeCustos,
} from "@/lib/api/tipos";
import { comSessao, CONSENTIMENTO, json, simularApi } from "@/test/apiFalsa";
import { renderizar } from "@/test/renderizar";
import { Cuidado } from "./Cuidado";

vi.mock("next/navigation", () => ({
  usePathname: () => "/inicio/cuidado",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }),
}));

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

const CALCULO = { fonte: "motor_deterministico" as const, entradas: [{ nome: "Meses", valor: "3" }] };
const sem = () => new Response(null, { status: 204 });

const APARECE: AcessosDeCuidado["aparece"] = [
  { item: "renda", texto: "Quanto entrou no mês" },
  { item: "gastos", texto: "Quanto saiu e quanto foi do essencial" },
  { item: "descontos", texto: "Descontos que se repetem todo mês" },
  { item: "pix", texto: "Pix de valor alto ou de madrugada" },
];

const acessos = (mudancas: Partial<AcessosDeCuidado> = {}): AcessosDeCuidado => ({
  consentimento_ativo: true,
  aparece: APARECE,
  nao_aparece: "Nenhum lançamento, nenhum nome e nada que mova o dinheiro.",
  dados: [],
  recebidos: [],
  ...mudancas,
});

const PATRICIA = {
  id: "a-1",
  nome_da_cuidadora: "Patrícia",
  seu_nome: "Dona Lurdes",
  itens: ["renda", "gastos"] as AcessosDeCuidado["dados"][number]["itens"],
  aceito: true,
  convite_expira_em: null,
  palavra_combinada: false,
  dica: null,
};

const LANCAMENTOS: LancamentoDoCuidado[] = [
  { id: "t-1", data: "2026-11-05", descricao: "CUIDADORA MARIA", valor_centavos: 96000, do_cuidado: true },
  { id: "t-2", data: "2026-11-06", descricao: "FARMACIA", valor_centavos: 31000, do_cuidado: false },
];

const CUSTOS: CustosDoCuidado = {
  desde: "2026-09-01",
  ate: "2026-11-30",
  linhas: [{ id: "t-1", data: "2026-11-05", descricao: "CUIDADORA MARIA", valor_centavos: 96000 }],
  por_mes: [
    { mes: "2026-10", total_centavos: 155000 },
    { mes: "2026-11", total_centavos: 155000 },
  ],
  total_centavos: 310000,
  media_mensal_centavos: 155000,
  calculo: CALCULO,
};

const SEM_CUSTOS: CustosDoCuidado = { ...CUSTOS, linhas: [], por_mes: [], total_centavos: 0, media_mensal_centavos: 0 };

const PAINEL: Painel = {
  situacao: "ativo",
  nome_da_titular: "Dona Lurdes",
  itens: ["renda", "gastos", "descontos", "pix"],
  sem_dados: false,
  mes: "2026-10",
  renda_centavos: 185000,
  gastos_centavos: 86750,
  essencial_centavos: 73000,
  descontos: [
    {
      descricao: "RESERVA DE MARGEM RMC",
      valor_centavos: 9250,
      meses: 8,
      desde: "2026-03-05",
      ate: "2026-10-05",
      total_centavos: 74000,
    },
  ],
  alertas: [{ data: "2026-11-03", hora: "22:30", valor_centavos: 9000, motivos: ["noite"] }],
  palavra_combinada: true,
  dica: "o nome do cachorro",
  calculo: CALCULO,
};

async function abrir(aba: string) {
  await renderizar(<Cuidado />);
  await userEvent.click(screen.getByRole("radio", { name: aba }));
}

describe("Custo do cuidado", () => {
  it("soma o que foi marcado e marca uma saída nova", async () => {
    let custos = CUSTOS;
    const api = simularApi({
      "GET /cuidado/lancamentos": () => json(LANCAMENTOS),
      "GET /cuidado/custos": () => json(custos),
      "PUT /cuidado/lancamentos/t-2": () => {
        custos = CUSTOS;
        return json(custos);
      },
    });
    await renderizar(<Cuidado />);

    expect(await screen.findByText(/por mês, em média/)).toHaveTextContent("R$ 1.550,00");
    const saidas = screen.getByRole("list", { name: "Saídas recentes" });
    expect(within(saidas).getByRole("checkbox", { name: /CUIDADORA MARIA/ })).toBeChecked();
    await userEvent.click(within(saidas).getByRole("checkbox", { name: /FARMACIA/ }));

    await waitFor(() =>
      expect(api.chamadas.find((c) => c.rota === "PUT /cuidado/lancamentos/t-2")?.corpo).toEqual({ do_cuidado: true }),
    );
  });

  it("sem nada marcado, ensina a marcar e não oferece dividir", async () => {
    simularApi({
      "GET /cuidado/lancamentos": () => json(LANCAMENTOS.map((l) => ({ ...l, do_cuidado: false }))),
      "GET /cuidado/custos": () => json(SEM_CUSTOS),
    });
    await renderizar(<Cuidado />);

    expect(await screen.findByText(/Marque abaixo o que foi gasto com o cuidado/)).toBeInTheDocument();
    expect(screen.queryByText("Dividir com a família")).not.toBeInTheDocument();
  });

  it("monta o texto para dividir com a família e mostra quanto cada uma repassa", async () => {
    const relatorio: RelatorioDeCustos = {
      pessoas: 3,
      parte_centavos: 103333,
      cada_outra_repassa_centavos: 103333,
      texto: "Custos do cuidado de Dona Lurdes\nTotal: R$ 3.100,00",
      custos: CUSTOS,
    };
    const api = simularApi({
      "GET /cuidado/lancamentos": () => json(LANCAMENTOS),
      "GET /cuidado/custos": () => json(CUSTOS),
      "POST /cuidado/relatorio": () => json(relatorio),
    });
    await renderizar(<Cuidado />);
    const formulario = await screen.findByRole("form", { name: "Dividir os custos" });
    await userEvent.clear(within(formulario).getByLabelText(/Quantas pessoas/));
    await userEvent.type(within(formulario).getByLabelText(/Quantas pessoas/), "3");
    await userEvent.type(within(formulario).getByLabelText(/Cuidado de quem/), "Dona Lurdes");
    await userEvent.click(within(formulario).getByRole("button", { name: "Montar o texto" }));

    const texto = await screen.findByRole("group", { name: "Texto para a família" });
    expect(texto).toHaveTextContent("Total: R$ 3.100,00");
    expect(texto).toHaveTextContent("R$ 1.033,33");
    expect(api.chamadas.find((c) => c.rota === "POST /cuidado/relatorio")?.corpo).toEqual({
      pessoas: 3,
      cuidado_de: "Dona Lurdes",
    });
  });

  it("não aceita dividir por uma pessoa só", async () => {
    const api = simularApi({
      "GET /cuidado/lancamentos": () => json(LANCAMENTOS),
      "GET /cuidado/custos": () => json(CUSTOS),
    });
    await renderizar(<Cuidado />);
    const formulario = await screen.findByRole("form", { name: "Dividir os custos" });
    await userEvent.clear(within(formulario).getByLabelText(/Quantas pessoas/));
    await userEvent.type(within(formulario).getByLabelText(/Quantas pessoas/), "1");
    await userEvent.click(within(formulario).getByRole("button", { name: "Montar o texto" }));

    expect(await screen.findByText("Diga entre 2 e 10 pessoas, contando quem pagou.")).toBeInTheDocument();
    expect(api.chamadas.map((c) => c.rota)).not.toContain("POST /cuidado/relatorio");
  });
});

describe("Quem cuida de mim", () => {
  const tela = (lista: AcessosDeCuidado) => ({
    "GET /cuidado/lancamentos": () => json([]),
    "GET /cuidado/custos": () => json(SEM_CUSTOS),
    "GET /cuidado/acessos": () => json(lista),
  });

  it("só convida depois da autorização própria", async () => {
    let ativo = false;
    const api = simularApi({
      ...tela(acessos()),
      "GET /cuidado/acessos": () => json(acessos({ consentimento_ativo: ativo })),
      "POST /consentimentos": () => {
        ativo = true;
        return json(CONSENTIMENTO, 201);
      },
    });
    await abrir("Quem cuida de mim");
    await screen.findByText("Ninguém vê a sua conta sem a sua autorização.");
    expect(screen.queryByText("Convidar quem cuida de mim")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Autorizar quem eu escolher a ver o essencial" }));

    expect(await screen.findByText("Convidar quem cuida de mim")).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /consentimentos")?.corpo).toMatchObject({
      finalidade: "cuidado_delegado",
    });
  });

  it("cria o convite com o que foi marcado e mostra o código uma vez", async () => {
    const api = simularApi({
      ...tela(acessos()),
      "POST /cuidado/acessos": () =>
        json(
          {
            acessos: acessos({ dados: [{ ...PATRICIA, aceito: false, convite_expira_em: "2026-12-08T10:00:00Z" }] }),
            codigo: "ABCD2345",
          },
          201,
        ),
    });
    await abrir("Quem cuida de mim");
    await userEvent.click(await screen.findByText("Convidar quem cuida de mim"));
    const formulario = screen.getByRole("form", { name: "Convidar quem cuida" });
    for (const caixa of within(formulario).getAllByRole("checkbox")) expect(caixa).not.toBeChecked();
    await userEvent.type(within(formulario).getByLabelText("Como você aparece para ela"), "Dona Lurdes");
    await userEvent.type(within(formulario).getByLabelText("Nome de quem cuida"), "Patrícia");

    await userEvent.click(within(formulario).getByRole("button", { name: "Criar convite" }));
    expect(await screen.findByText("Marque o que essa pessoa pode ver.")).toBeInTheDocument();
    expect(api.chamadas.map((c) => c.rota)).not.toContain("POST /cuidado/acessos");

    await userEvent.click(within(formulario).getByRole("checkbox", { name: /Quanto entrou/ }));
    await userEvent.click(within(formulario).getByRole("button", { name: "Criar convite" }));

    expect(await screen.findByRole("group", { name: "Convite criado" })).toHaveTextContent("ABCD 2345");
    expect(api.chamadas.find((c) => c.rota === "POST /cuidado/acessos")?.corpo).toEqual({
      seu_nome: "Dona Lurdes",
      nome_da_cuidadora: "Patrícia",
      itens: ["renda"],
    });
  });

  it("muda o que a cuidadora vê, não deixa tirar tudo e tira a pessoa com confirmação", async () => {
    let lista = [PATRICIA];
    const api = simularApi({
      ...tela(acessos({ dados: lista })),
      "GET /cuidado/acessos": () => json(acessos({ dados: lista })),
      "PUT /cuidado/acessos/a-1/itens": (corpo) => {
        lista = [{ ...PATRICIA, itens: (corpo as { itens: typeof PATRICIA.itens }).itens }];
        return json(acessos({ dados: lista }));
      },
      "DELETE /cuidado/acessos/a-1": () => {
        lista = [];
        return sem();
      },
    });
    await abrir("Quem cuida de mim");
    const quem = await screen.findByRole("group", { name: "O que Patrícia vê" });
    await userEvent.click(within(quem).getByRole("checkbox", { name: /Pix de valor alto/ }));
    await waitFor(() =>
      expect(api.chamadas.find((c) => c.rota === "PUT /cuidado/acessos/a-1/itens")?.corpo).toEqual({
        itens: ["renda", "gastos", "pix"],
      }),
    );

    await waitFor(() => expect(within(quem).getByRole("checkbox", { name: /Pix de valor alto/ })).toBeChecked());
    for (const nome of [/Quanto entrou/, /Quanto saiu/]) {
      await userEvent.click(within(quem).getByRole("checkbox", { name: nome }));
      await waitFor(() => expect(within(quem).getByRole("checkbox", { name: nome })).not.toBeChecked());
    }
    await userEvent.click(within(quem).getByRole("checkbox", { name: /Pix de valor alto/ }));
    expect(await screen.findByText(/Deixe ao menos uma coisa marcada/)).toBeInTheDocument();
    expect(api.chamadas.filter((c) => c.rota === "PUT /cuidado/acessos/a-1/itens")).toHaveLength(3);

    await userEvent.click(screen.getByRole("button", { name: "Tirar Patrícia" }));
    expect(api.chamadas.map((c) => c.rota)).not.toContain("DELETE /cuidado/acessos/a-1");
    await userEvent.click(screen.getByRole("button", { name: "Tirar" }));
    await waitFor(() => expect(api.chamadas.map((c) => c.rota)).toContain("DELETE /cuidado/acessos/a-1"));
  });

  it("registra a palavra da família sem pedir a palavra, só uma dica", async () => {
    let atual = acessos({ dados: [PATRICIA] });
    const api = simularApi({
      ...tela(atual),
      "GET /cuidado/acessos": () => json(atual),
      "PUT /cuidado/palavra": (corpo) => {
        const c = corpo as { combinada: boolean; dica: string | null };
        atual = acessos({ dados: [{ ...PATRICIA, palavra_combinada: c.combinada, dica: c.dica }] });
        return json(atual);
      },
    });
    await abrir("Quem cuida de mim");
    await userEvent.click(await screen.findByRole("checkbox", { name: "A família combinou uma palavra" }));
    expect(screen.getByText(/não guarda a palavra/)).toBeInTheDocument();

    const formulario = await screen.findByRole("form", { name: "Dica da palavra" });
    await userEvent.type(within(formulario).getByLabelText(/Uma dica para lembrar/), "o nome do cachorro");
    await userEvent.click(within(formulario).getByRole("button", { name: "Guardar a dica" }));

    await waitFor(() =>
      expect(api.chamadas.filter((c) => c.rota === "PUT /cuidado/palavra").at(-1)?.corpo).toEqual({
        combinada: true,
        dica: "o nome do cachorro",
      }),
    );
  });

  it("sem ninguém que já aceitou, não oferece a palavra", async () => {
    simularApi(tela(acessos()));
    await abrir("Quem cuida de mim");
    await screen.findByText("Convidar quem cuida de mim");
    expect(screen.queryByText("A palavra da família")).not.toBeInTheDocument();
  });
});

describe("Quem eu cuido", () => {
  const RECEBIDO = { id: "r-1", nome_da_titular: "Dona Lurdes", itens: PAINEL.itens };
  const tela = (lista: AcessosDeCuidado) => ({
    "GET /cuidado/lancamentos": () => json([]),
    "GET /cuidado/custos": () => json(SEM_CUSTOS),
    "GET /cuidado/acessos": () => json(lista),
  });

  it("mostra só o essencial que a titular escolheu: valores, descontos e Pix para olhar", async () => {
    simularApi({
      ...tela(acessos({ recebidos: [RECEBIDO] })),
      "GET /cuidado/acessos/r-1/painel": () => json(PAINEL),
    });
    await abrir("Quem eu cuido");

    const painel = await screen.findByRole("region", { name: "Descontos no benefício" });
    expect(painel).toHaveTextContent("RESERVA DE MARGEM RMC");
    expect(painel).toHaveTextContent("R$ 92,50");
    expect(painel).toHaveTextContent("R$ 740,00 no total");
    expect(screen.getByRole("region", { name: "Pix para olhar" })).toHaveTextContent("de noite");
    expect(screen.getByText("R$ 1.850,00")).toBeInTheDocument();
    expect(screen.getByText(/Dica: o nome do cachorro/)).toBeInTheDocument();
  });

  it("some o que a titular não mostrou", async () => {
    simularApi({
      ...tela(acessos({ recebidos: [{ ...RECEBIDO, itens: ["renda"] }] })),
      "GET /cuidado/acessos/r-1/painel": () =>
        json({
          ...PAINEL,
          itens: ["renda"],
          gastos_centavos: null,
          essencial_centavos: null,
          descontos: [],
          alertas: [],
          palavra_combinada: false,
          dica: null,
        }),
    });
    await abrir("Quem eu cuido");

    expect(await screen.findByText("R$ 1.850,00")).toBeInTheDocument();
    expect(screen.queryByText("Saiu")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Descontos no benefício" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Pix para olhar" })).not.toBeInTheDocument();
  });

  it.each([
    [{ situacao: "pausado" as const }, /está pausado/],
    [{ sem_dados: true }, /ainda não enviou um extrato/],
  ])("diz quando não há o que mostrar (%o)", async (mudanca, texto) => {
    simularApi({
      ...tela(acessos({ recebidos: [RECEBIDO] })),
      "GET /cuidado/acessos/r-1/painel": () => json({ ...PAINEL, ...mudanca }),
    });
    await abrir("Quem eu cuido");

    expect(await screen.findByText(texto)).toBeInTheDocument();
    expect(screen.queryByText("R$ 1.850,00")).not.toBeInTheDocument();
  });

  it("mostra o convite antes de aceitar e junta a autorização ao aceite", async () => {
    let recebidos: AcessosDeCuidado["recebidos"] = [];
    let ativo = false;
    const api = simularApi({
      ...tela(acessos()),
      "GET /cuidado/acessos": () => json(acessos({ consentimento_ativo: ativo, recebidos })),
      "POST /cuidado/convites/consulta": () =>
        json({ de: "Dona Lurdes", para: "Patrícia", aparece: APARECE.slice(0, 2), nao_aparece: "Nenhum lançamento." }),
      "POST /consentimentos": () => {
        ativo = true;
        return json(CONSENTIMENTO, 201);
      },
      "POST /cuidado/convites/aceite": () => {
        recebidos = [RECEBIDO];
        return json(acessos({ recebidos }), 201);
      },
      "GET /cuidado/acessos/r-1/painel": () => json(PAINEL),
    });
    await abrir("Quem eu cuido");
    await userEvent.type(await screen.findByLabelText("Código do convite"), "abcd 2345");
    await userEvent.click(screen.getByRole("button", { name: /Ver convite/ }));

    const previa = await screen.findByRole("group", { name: "Convite de Dona Lurdes" });
    expect(previa).toHaveTextContent("Quanto entrou no mês");
    expect(api.chamadas.map((c) => c.rota)).not.toContain("POST /cuidado/convites/aceite");
    await userEvent.click(within(previa).getByRole("button", { name: "Autorizar e aceitar" }));

    expect(await screen.findByRole("button", { name: "Deixar de ver a conta de Dona Lurdes" })).toBeInTheDocument();
    const rotas = api.chamadas.map((c) => c.rota);
    expect(rotas.indexOf("POST /consentimentos")).toBeLessThan(rotas.indexOf("POST /cuidado/convites/aceite"));
  });
});
