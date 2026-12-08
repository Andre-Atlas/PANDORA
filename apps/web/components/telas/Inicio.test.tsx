import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { TemaProvider } from "@/components/TemaProvider";
import { lerToken } from "@/lib/conta/sessao";
import { retirarEntrega } from "@/lib/elpis/entrega";
import { ROTA_CONTA, ROTA_METAS, ROTA_PROTEGER_CONTA } from "@/lib/navegacao";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";
import {
  COFRE,
  comSessao,
  CONEXAO,
  json,
  pagina,
  RAIO_X,
  SEM_DADOS,
  simularApi,
  TRANSACOES,
  TRAVA,
} from "@/test/apiFalsa";
import { Inicio } from "./Inicio";

const navegacao = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/inicio",
  useRouter: () => navegacao,
}));

/** A tela da Pluggy de mentira: guarda as opções para o teste chamar `onSuccess`. */
const pluggy = vi.hoisted(() => ({
  opcoes: null as null | {
    connectToken: string;
    includeSandbox?: boolean;
    onSuccess: (dados: { item: { id: string } }) => void;
  },
  iniciar: vi.fn(async () => {}),
}));
vi.mock("pluggy-connect-sdk", () => ({
  PluggyConnect: class {
    constructor(opcoes: NonNullable<typeof pluggy.opcoes>) {
      pluggy.opcoes = opcoes;
    }
    init = pluggy.iniciar;
  },
}));

async function renderizar() {
  render(
    <StrictMode>
      <TemaProvider>
        <PandoraProvider>
          <Inicio />
        </PandoraProvider>
      </TemaProvider>
    </StrictMode>,
  );
  await waitFor(() => expect(screen.queryByText("Carregando o PANDORA")).not.toBeInTheDocument());
}

/** API com um mês de transações; `transacoes` pode mudar durante o teste (envio, correção). */
function apiComMes(transacoes = TRANSACOES, extras: Parameters<typeof simularApi>[0] = {}) {
  return simularApi({
    "GET /transacoes": () => pagina(transacoes),
    "GET /raio-x": () => json(RAIO_X),
    "GET /score": SEM_DADOS,
    "GET /travas": () => json([]),
    "GET /apostas/repasse": () => json({ aviso: null }),
    "GET /protecao/beneficio": () => json({ ligado: false, limite_centavos: 5_000, horas: 48, creditos: [] }),
    "GET /open-finance/conexoes": () => json([]),
    "GET /open-finance/credenciais": () =>
      json({ configurada: true, origem: "servidor", client_id_dica: null, atualizada_em: null }),
    ...extras,
  });
}

beforeEach(() => {
  navegacao.push.mockClear();
  navegacao.replace.mockClear();
  localStorage.clear();
  sessionStorage.clear();
  comSessao();
});
afterEach(() => vi.unstubAllGlobals());

describe("Início", () => {
  it("mostra o Raio-X do mês da transação mais recente, com o selo Calculado", async () => {
    const api = apiComMes();
    await renderizar();

    expect(await screen.findByRole("heading", { name: /Renda de R\$\s2\.850,00/ })).toBeInTheDocument();
    expect(screen.getByText("Protegido em outubro de 2026")).toBeInTheDocument();
    expect(screen.getAllByText("Calculado").length).toBeGreaterThan(0);
    expect(screen.getByText("Para onde foi o dinheiro")).toBeInTheDocument();
    expect(await screen.findByText(/informe sua renda no perfil/)).toBeInTheDocument();
    expect(screen.queryByText(/Carla/)).not.toBeInTheDocument();

    const raioX = api.pedidos.find((c) => c.rota === "GET /raio-x");
    expect(raioX?.busca).toBe("?mes=2026-10");
    expect(api.pedidos.filter((c) => c.rota === "GET /transacoes").map((c) => c.busca)).toContain(
      "?mes=2026-10&por_pagina=200",
    );
    const autorizacao = (api.pedidos[0].init?.headers as Record<string, string>).Authorization;
    expect(autorizacao).toBe("Bearer token-de-teste");
  });

  it("no mês fechado, separa a folga real do que de fato sobrou depois de todos os gastos", async () => {
    apiComMes();
    await renderizar();
    expect(await screen.findByText("Folga real")).toBeInTheDocument();
    expect(screen.getByText(/Folga é o que fica depois do essencial/)).toBeInTheDocument();
    expect(screen.getByText(/Depois de todos os gastos do mês, sobraram/)).toHaveTextContent(/R\$\s1\.900,00/);
  });

  it("diz quando os gastos do mês passaram da renda", async () => {
    apiComMes(TRANSACOES, { "GET /raio-x": () => json({ ...RAIO_X, gastos_centavos: 300000 }) });
    await renderizar();
    expect(await screen.findByText(/o mês fechou/)).toHaveTextContent(/R\$\s150,00\s*no vermelho/);
  });

  it("no mês que ainda corre, não diz quanto sobrou: a conta ainda não fechou", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-10-20T12:00:00-03:00"));
    try {
      apiComMes();
      await renderizar();
      expect(await screen.findByText("Folga até agora")).toBeInTheDocument();
      expect(screen.queryByText(/Depois de todos os gastos do mês/)).not.toBeInTheDocument();
      expect(screen.queryByText(/o mês fechou/)).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("com o aviso ligado, mostra o que saiu depois do benefício", async () => {
    apiComMes(TRANSACOES, { "GET /protecao/beneficio": () => json(COFRE) });
    await renderizar();

    expect(await screen.findByText(/O benefício de R\$\s700,00 entrou em 17\/10\./)).toHaveTextContent(
      /saíram 2 envios acima de R\$\s50,00, somando R\$\s320,00\. 1 para apostas\. Você reconhece\?/,
    );
    await userEvent.click(screen.getByRole("button", { name: "Não reconheço" }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_PROTEGER_CONTA);
  });

  it("avisa quando o saldo deve ficar negativo em poucos dias e leva ao plano", async () => {
    apiComMes(TRANSACOES, {
      "POST /cheque-especial/calendario": () =>
        json({
          contas: [],
          saldo_do_perfil: true,
          calendario: {
            dias: [],
            saldo_inicial_centavos: 14_000,
            situacao: { dias_no_vermelho: 3, juros_centavos: 900 },
            proximo_vermelho: { data: "2026-12-16", falta_centavos: 219_000, em_dias: 2, avisar: true },
            mudancas: [],
            com_as_mudancas: null,
          },
        }),
    });
    await renderizar();

    expect(await screen.findByText("Seu saldo deve ficar negativo em breve")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Ver o plano em Dívidas/ }));
    expect(navegacao.push).toHaveBeenCalledWith("/dividas");
  });

  it("separa os encargos e o dinheiro do MEI", async () => {
    apiComMes(TRANSACOES, {
      "GET /raio-x": () =>
        json({
          ...RAIO_X,
          encargos_centavos: 34_218,
          negocio: {
            entradas_centavos: 500_000,
            saidas_centavos: 19_590,
            guia_centavos: 7_590,
            resultado_centavos: 480_410,
            entradas_pessoais_centavos: 0,
            gastos_pessoais_centavos: 115_000,
          },
        }),
    });
    await renderizar();
    expect(await screen.findByText(/foi só encargo/)).toHaveTextContent(/R\$\s342,18/);
    expect(screen.getByRole("heading", { name: "Seu MEI separado de você" })).toBeInTheDocument();
    expect(screen.getByText(/^R\$\s4\.804,10$/)).toBeInTheDocument();
  });

  it("separa o salário das outras entradas e conta a fatura sem detalhe como gasto", async () => {
    apiComMes(TRANSACOES, {
      "GET /raio-x": () =>
        json({
          ...RAIO_X,
          renda_centavos: 213_000,
          salario_centavos: 138_000,
          outras_entradas_centavos: 75_000,
          fatura_sem_detalhe_centavos: 139_027,
        }),
    });
    await renderizar();
    expect(await screen.findByText(/de outras entradas/)).toHaveTextContent(
      /R\$\s1\.380,00 de salário e R\$\s750,00 de outras entradas/,
    );
    expect(screen.getByText("Fatura do cartão")).toBeInTheDocument();
    expect(screen.getByText(/^R\$\s1\.390,27$/)).toBeInTheDocument();
    expect(screen.getByText(/Envie a fatura para ver em que o dinheiro foi gasto/)).toBeInTheDocument();
  });

  it("no mês que ainda corre, não diz que o essencial passou da renda antes de o salário entrar", async () => {
    // Caso real: em 08/12, com lançamentos até 05/12 e o salário só no dia 27, a tela dizia "Renda de R$ 0,00" e
    // "O essencial passou da renda".
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-10-08T12:00:00-03:00"));
    try {
      apiComMes(TRANSACOES, {
        "GET /raio-x": () =>
          json({ ...RAIO_X, renda_centavos: 0, salario_centavos: 0, folga_centavos: -RAIO_X.minimo_existencial_centavos }),
      });
      await renderizar();

      expect(await screen.findByText(/Renda até agora: R\$\s0,00/)).toBeInTheDocument();
      expect(screen.getByText(/O mês ainda está correndo: os lançamentos vão até \d{2}\/10/)).toBeInTheDocument();
      expect(screen.getByText("Folga até agora")).toBeInTheDocument();
      expect(screen.queryByText(/O essencial passou da renda/)).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("no mês em andamento sem salário, mostra o esperado pelo histórico e a folga prevista", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-10-07T12:00:00-03:00"));
    try {
      apiComMes(TRANSACOES, {
        "GET /raio-x": () =>
          json({
            ...RAIO_X,
            renda_centavos: 0,
            salario_centavos: 0,
            outras_entradas_centavos: 0,
            minimo_existencial_centavos: 7_000,
            folga_centavos: -7_000,
            salario_esperado_centavos: 150_000,
            gastos_centavos: 19_000,
            essencial_esperado_centavos: 50_000,
            a_guardar_centavos: 43_000,
            margem_folga_centavos: 88_000,
          }),
      });
      await renderizar();

      expect(await screen.findByText(/Salário esperado: R\$\s1\.500,00/)).toBeInTheDocument();
      expect(screen.getByText(/Recebido até agora: R\$\s0,00/)).toBeInTheDocument();
      expect(screen.getByText("Já gasto no mês")).toBeInTheDocument();
      expect(screen.getByText("A guardar para o essencial")).toBeInTheDocument();
      expect(screen.getByText("Margem de folga")).toBeInTheDocument();
      expect(screen.getByText(/^R\$\s880,00$/)).toBeInTheDocument();
      expect(screen.getByText(/Guarde R\$\s430,00 para o essencial que ainda vem/)).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Essenciais deste mês" })).toBeInTheDocument();
      expect(screen.queryByText("Protegido")).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("no mês fechado, a folga negativa continua sendo o ponto de partida do plano", async () => {
    apiComMes(TRANSACOES, {
      "GET /raio-x": () => json({ ...RAIO_X, folga_centavos: -10_000 }),
    });
    await renderizar();

    expect(await screen.findByText(/O essencial passou da renda em R\$\s100,00/)).toBeInTheDocument();
    expect(screen.getByText("Folga real")).toBeInTheDocument();
    expect(screen.queryByText(/O mês ainda está correndo/)).not.toBeInTheDocument();
  });

  it("em mês sem gasto essencial, explica o que falta em vez de mostrar R$ 0,00 protegido", async () => {
    apiComMes(TRANSACOES, {
      "GET /raio-x": () =>
        json({ ...RAIO_X, minimo_existencial_centavos: 0, folga_centavos: RAIO_X.renda_centavos, gastos: [] }),
    });
    await renderizar();

    expect(await screen.findByText("Ainda sem gasto essencial em outubro de 2026")).toBeInTheDocument();
    expect(screen.getByText(/ainda não dá para dizer quanto é folga/)).toBeInTheDocument();
    expect(screen.queryByText("Protegido em outubro de 2026")).not.toBeInTheDocument();
    expect(screen.queryByText("Folga real")).not.toBeInTheDocument();
    expect(screen.queryByText(/R\$\s0,00/)).not.toBeInTheDocument();
  });

  it("sem transações, pede o primeiro extrato e mostra o Raio-X depois do envio", async () => {
    let transacoes: typeof TRANSACOES = [];
    const api = apiComMes(undefined, {
      "GET /transacoes": () => pagina(transacoes),
      "POST /extratos": () => {
        transacoes = TRANSACOES;
        return json(
          { id: "e-1", nome_arquivo: "outubro.csv", status: "concluido", transacoes_importadas: 3, avisos: [], recebido_em: "" },
          202,
        );
      },
    });
    await renderizar();

    expect(await screen.findByRole("heading", { name: "Envie um extrato ou fatura" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Renda de/ })).not.toBeInTheDocument();

    const arquivo = new File(["data,valor,descricao\n2026-10-05,2850.00,SALARIO\n"], "outubro.csv", { type: "text/csv" });
    await userEvent.upload(screen.getByLabelText("Extrato ou fatura"), arquivo);

    expect(await screen.findByText(/outubro\.csv: 3 transações lidas/)).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /Renda de R\$\s2\.850,00/ })).toBeInTheDocument();
    const envio = api.chamadas.find((c) => c.rota === "POST /extratos");
    expect((envio?.corpo as FormData).get("arquivo")).toBeInstanceOf(File);
  });

  it("repete o que o score calculou e o que ficou de fora, sem emendar a pontuação", async () => {
    apiComMes(TRANSACOES, {
      "GET /score": () =>
        json({
          valor: 78,
          componentes: [{ nome: "dias_sem_apostas", valor: 11, detalhe: "10 dia(s) desde a última aposta." }],
          ausentes: ["As taxas (CET) das suas dívidas.", "Quanto você tem guardado."],
        }),
    });
    await renderizar();
    expect(await screen.findByText("78 de 100")).toBeInTheDocument();
    expect(screen.getByText("10 dia(s) desde a última aposta.")).toBeInTheDocument();
    expect(
      screen.getByText("Fora da conta por falta de dados: As taxas (CET) das suas dívidas. Quanto você tem guardado."),
    ).toBeInTheDocument();
  });

  it("mostra o erro do envio sem perder a tela", async () => {
    apiComMes([], {
      "POST /extratos": () => json({ title: "Falta o seu consentimento.", status: 403 }, 403),
    });
    await renderizar();
    await screen.findByRole("heading", { name: "Envie um extrato ou fatura" });
    await userEvent.upload(screen.getByLabelText("Extrato ou fatura"), new File(["x"], "x.csv", { type: "text/csv" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Falta o seu consentimento.");
  });

  it("corrige a categoria com um toque e refaz o Raio-X", async () => {
    const api = apiComMes(TRANSACOES, {
      "PATCH /transacoes/t-3/categoria": (corpo) =>
        json({ ...TRANSACOES[0], categoria: (corpo as { categoria: string }).categoria, origem_categoria: "pessoa" }),
    });
    await renderizar();

    const seletor = await screen.findByRole("combobox", { name: /Categoria de PARCELA EMPRESTIMO PESSOAL/ });
    expect(seletor).toHaveValue("TRANSFERENCIA");
    const antes = api.chamadas.filter((c) => c.rota === "GET /raio-x").length;

    await userEvent.selectOptions(seletor, "DIVIDA_JUROS");

    expect(seletor).toHaveValue("DIVIDA_JUROS");
    expect(await screen.findByText("PARCELA EMPRESTIMO PESSOAL: agora em Dívidas e juros.")).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "PATCH /transacoes/t-3/categoria")?.corpo).toEqual({ categoria: "DIVIDA_JUROS" });
    await waitFor(() => expect(api.chamadas.filter((c) => c.rota === "GET /raio-x").length).toBeGreaterThan(antes));
  });

  it("desfaz a escolha quando a correção falha", async () => {
    apiComMes(TRANSACOES, {
      "PATCH /transacoes/t-3/categoria": () => json({ title: "x", status: 500 }, 500),
    });
    await renderizar();
    const seletor = await screen.findByRole("combobox", { name: /Categoria de PARCELA EMPRESTIMO PESSOAL/ });
    await userEvent.selectOptions(seletor, "LAZER");
    expect(await screen.findByText(/Não consegui corrigir/)).toBeInTheDocument();
    expect(seletor).toHaveValue("TRANSFERENCIA");
  });

  it("com a sessão vencida, oferece entrar de novo", async () => {
    simularApi({
      "GET /transacoes": () => json({ title: "x", status: 401 }, 401),
      "GET /travas": () => json([]),
      "GET /apostas/repasse": () => json({ aviso: null }),
    "GET /protecao/beneficio": () => json({ ligado: false, limite_centavos: 5_000, horas: 48, creditos: [] }),
    });
    await renderizar();
    const cartao = (await screen.findByText("Não consegui abrir o seu mês")).closest("section") as HTMLElement;
    await userEvent.click(within(cartao).getByRole("button", { name: "Entrar de novo" }));
    expect(navegacao.replace).toHaveBeenCalledWith(ROTA_ENTRAR);
    expect(lerToken()).toBeNull();
  });

  it("mostra o aviso de quando o dinheiro entra e liga a pausa noturna", async () => {
    const aviso = {
      data_da_entrada: "2026-11-11",
      entrada_centavos: 112_000,
      entradas_comparadas: 4,
      apostado_apos_centavos: 32_000,
      referencia: { tipo: "parcela", valor_centavos: 45_000, credor: "Moto", categoria: null },
      proporcao_pct: 71,
      separar_centavos: 45_000,
      pausa_noturna_ativa: false,
      calculo: { fonte: "motor_deterministico", entradas: [{ nome: "Entrou em 11/11/2026", valor: "R$ 1.120,00" }] },
    };
    let ligada = false;
    const api = apiComMes(TRANSACOES, {
      "GET /apostas/repasse": () => json({ aviso: { ...aviso, pausa_noturna_ativa: ligada } }),
      "POST /travas": () => {
        ligada = true;
        return json(TRAVA, 201);
      },
      "POST /metas": () => json({}, 201),
    });
    await renderizar();

    expect(await screen.findByRole("heading", { name: /Chegaram R\$\s1\.120,00/ })).toBeInTheDocument();
    expect(screen.getByText(/Nas últimas 4 vezes/)).toHaveTextContent(/71% da parcela de R\$\s450,00 \(Moto\)/);
    await userEvent.click(screen.getByRole("button", { name: "Ligar a pausa noturna" }));

    expect(await screen.findByText("Sua pausa noturna já está ligada.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ligar a pausa noturna" })).not.toBeInTheDocument();
    expect(api.chamadas.filter((c) => c.rota === "POST /travas")).toHaveLength(1);
    expect(api.chamadas.find((c) => c.rota === "POST /travas")?.corpo).toEqual({
      tipo: "pausa_noturna",
      resfriamento_horas: 24,
      inicio: "22:00",
      fim: "07:00",
    });

    await userEvent.click(screen.getByRole("button", { name: /Separar R\$\s450,00/ }));
    expect(await screen.findByText(/Anotado em Metas como separado/)).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /metas")?.corpo).toEqual({
      nome: "Separado: parcela (Moto)",
      alvo_centavos: 45_000,
      guardado_centavos: 45_000,
    });
  });

  it("lembra a trava que está valendo e abre Metas e a conta", async () => {
    apiComMes(TRANSACOES, { "GET /travas": () => json([{ ...TRAVA, valendo_agora: true }]) });
    await renderizar();
    expect(await screen.findByRole("heading", { name: "Sua pausa noturna está valendo" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Metas e previsão/ }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_METAS);
    await userEvent.click(screen.getByRole("button", { name: /Minha conta e dados/ }));
    expect(navegacao.push).toHaveBeenCalledWith(ROTA_CONTA);
  });

  it("leva a pergunta digitada para a Elpis, fora da URL", async () => {
    apiComMes();
    await renderizar();
    await userEvent.type(await screen.findByRole("textbox", { name: "Pergunte à Elpis" }), "O que é CET?{Enter}");
    expect(navegacao.push).toHaveBeenCalledWith("/elpis");
    expect(retirarEntrega()).toEqual({ tipo: "pergunta", texto: "O que é CET?" });
  });
});

describe("Open Finance", () => {
  it("abre a tela do banco com a chave da API e registra a conexão", async () => {
    let conectadas: (typeof CONEXAO)[] = [];
    const api = apiComMes(TRANSACOES, {
      "GET /open-finance/conexoes": () => json(conectadas),
      "POST /open-finance/token": () => json({ token: "chave-de-uso-unico" }),
      "POST /open-finance/conexoes": () => {
        conectadas = [CONEXAO];
        return json(CONEXAO, 202);
      },
    });
    await renderizar();
    await userEvent.click(await screen.findByRole("button", { name: "Conectar um banco" }));
    await waitFor(() => expect(pluggy.opcoes?.connectToken).toBe("chave-de-uso-unico"));
    expect(pluggy.opcoes?.includeSandbox).toBe(true);
    expect(pluggy.iniciar).toHaveBeenCalled();

    act(() => pluggy.opcoes?.onSuccess({ item: { id: "item-1" } }));

    expect(await screen.findByText("Pluggy Bank")).toBeInTheDocument();
    expect(screen.getByText(/Atualizada: 42 lançamentos/)).toBeInTheDocument();
    expect(api.chamadas.find((c) => c.rota === "POST /open-finance/conexoes")?.corpo).toEqual({ item_id: "item-1" });
  });

  it("registra a conexão mesmo que o banco avise antes de a tela terminar de abrir", async () => {
    pluggy.iniciar.mockImplementationOnce(() => new Promise<void>(() => {}));
    const api = apiComMes(TRANSACOES, {
      "POST /open-finance/token": () => json({ token: "chave-de-uso-unico" }),
      "POST /open-finance/conexoes": () => json(CONEXAO, 202),
    });
    await renderizar();
    await userEvent.click(await screen.findByRole("button", { name: "Conectar um banco" }));
    await waitFor(() => expect(pluggy.iniciar).toHaveBeenCalled());

    act(() => pluggy.opcoes?.onSuccess({ item: { id: "item-1" } }));

    await waitFor(() => expect(api.chamadas.map((c) => c.rota)).toContain("POST /open-finance/conexoes"));
  });

  it("diz que está indisponível quando a API não tem o agregador", async () => {
    apiComMes(TRANSACOES, {
      "POST /open-finance/token": () =>
        json({ title: "O Open Finance não está disponível agora.", status: 503 }, 503),
    });
    await renderizar();
    await userEvent.click(await screen.findByRole("button", { name: "Conectar um banco" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("O Open Finance não está disponível agora.");
  });

  it("desconecta só depois da confirmação", async () => {
    let conectadas = [CONEXAO];
    const api = apiComMes(TRANSACOES, {
      "GET /open-finance/conexoes": () => json(conectadas),
      "DELETE /open-finance/conexoes/cx-1": () => {
        conectadas = [];
        return new Response(null, { status: 204 });
      },
    });
    await renderizar();
    await userEvent.click(await screen.findByRole("button", { name: "Desconectar" }));
    expect(api.chamadas.map((c) => c.rota)).not.toContain("DELETE /open-finance/conexoes/cx-1");
    await userEvent.click(screen.getByRole("button", { name: "Desconectar e apagar" }));
    await waitFor(() => expect(screen.queryByText("Pluggy Bank")).not.toBeInTheDocument());
  });
});

describe("Para revisar", () => {
  function itemRevisao(
    id: string,
    data: string,
    descricao: string,
    categoria: (typeof TRANSACOES)[number]["categoria"],
    valorCentavos = -4500,
    confianca = 0.63,
  ): (typeof TRANSACOES)[number] {
    return {
      ...TRANSACOES[0],
      id,
      data_hora: `${data}T00:00:00-03:00`,
      descricao_mascarada: descricao,
      categoria,
      valor_centavos: valorCentavos,
      origem_categoria: "modelo",
      confianca_categoria: confianca,
    };
  }

  function apiComRevisao(
    obterPendentes: () => (typeof TRANSACOES)[number][],
    extras: Parameters<typeof simularApi>[0] = {},
  ) {
    return apiComMes(TRANSACOES, {
      "GET /transacoes": (_corpo, _init, busca) => {
        if (busca?.includes("para_revisar=true")) {
          return pagina(obterPendentes());
        }
        return pagina(TRANSACOES);
      },
      ...extras,
    });
  }

  it("não renderiza o cartão quando não há pendências", async () => {
    apiComRevisao(() => []);
    await renderizar();

    expect(await screen.findByRole("heading", { name: "Alguma categoria errada?" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Para revisar" })).not.toBeInTheDocument();
  });

  it("exibe pendências acima de Alguma categoria errada? com rótulos acessíveis e data por ano", async () => {
    const anoAtual = new Date().getFullYear();
    const anoPassado = anoAtual - 1;
    const pendentes = [
      itemRevisao("r-1", `${anoAtual}-10-15`, "PADARIA DO BAIRRO", "ALIMENTACAO", -2350),
      itemRevisao("r-2", `${anoPassado}-12-20`, "FARMACIA CENTRAL", "SAUDE", -8900),
    ];
    apiComRevisao(() => pendentes);
    await renderizar();

    const tituloRevisar = await screen.findByRole("heading", { name: "Para revisar" });
    const tituloMes = screen.getByRole("heading", { name: "Alguma categoria errada?" });
    expect(tituloRevisar.compareDocumentPosition(tituloMes) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    expect(screen.getByText("2 lançamentos para conferir")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Ainda não tenho certeza sobre estas categorias. Confirme em um toque ou escolha outra — o Raio-X se refaz na hora.",
      ),
    ).toBeInTheDocument();

    const botaoConfirmar1 = screen.getByRole("button", {
      name: /Confirmar Alimentação para PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    expect(botaoConfirmar1).toHaveTextContent("Confirmar Alimentação");

    const botaoConfirmar2 = screen.getByRole("button", {
      name: new RegExp(`Confirmar Saúde para FARMACIA CENTRAL, 20\\/12\\/${anoPassado}, -R\\$\\s89,00`),
    });
    expect(botaoConfirmar2).toBeInTheDocument();

    const seletor1 = screen.getByRole("combobox", {
      name: /Trocar categoria de PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    expect(seletor1).toHaveValue("");
  });

  it("confirma em 1 toque com estado otimista, atualiza lista, foca próximo botão e refaz o Raio-X", async () => {
    const anoAtual = new Date().getFullYear();
    let pendentes = [
      itemRevisao("r-1", `${anoAtual}-10-15`, "PADARIA DO BAIRRO", "ALIMENTACAO", -2350),
      itemRevisao("r-2", `${anoAtual}-10-12`, "FARMACIA CENTRAL", "SAUDE", -8900),
    ];
    let resolverPatch: () => void = () => {};
    const api = apiComRevisao(() => pendentes, {
      "PATCH /transacoes/r-1/categoria": async (corpo) => {
        await new Promise<void>((resolve) => {
          resolverPatch = resolve;
        });
        const atualizado = {
          ...pendentes[0],
          categoria: (corpo as { categoria: string }).categoria,
          origem_categoria: "pessoa",
        };
        pendentes = [pendentes[1]];
        return json(atualizado);
      },
    });
    await renderizar();

    const botao1 = await screen.findByRole("button", {
      name: /Confirmar Alimentação para PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    const raioXAntes = api.chamadas.filter((c) => c.rota === "GET /raio-x").length;

    const clique = userEvent.click(botao1);
    await waitFor(() => expect(screen.getByText("Salvando…")).toBeInTheDocument());
    const linha = botao1.closest("li") as HTMLElement;
    expect(linha).toHaveAttribute("aria-busy", "true");
    expect(botao1).toHaveAttribute("aria-disabled", "true");
    expect(botao1).toHaveAttribute(
      "aria-label",
      expect.stringMatching(/^Salvando Alimentação para PADARIA DO BAIRRO, 15\/10, -R\$\s23,50$/),
    );

    resolverPatch();
    await clique;

    expect(await screen.findByText("PADARIA DO BAIRRO: confirmada em Alimentação.")).toBeInTheDocument();
    expect(screen.getByText("1 lançamento para conferir")).toBeInTheDocument();
    expect(screen.queryByText("PADARIA DO BAIRRO")).not.toBeInTheDocument();

    const botao2 = screen.getByRole("button", {
      name: /Confirmar Saúde para FARMACIA CENTRAL, 12\/10, -R\$\s89,00/,
    });
    expect(botao2).toHaveFocus();
    expect(api.chamadas.find((c) => c.rota === "PATCH /transacoes/r-1/categoria")?.corpo).toEqual({
      categoria: "ALIMENTACAO",
    });
    await waitFor(() => expect(api.chamadas.filter((c) => c.rota === "GET /raio-x").length).toBeGreaterThan(raioXAntes));
  });

  it("troca categoria no select, remove repetidos propagados e anuncia a contagem", async () => {
    const anoAtual = new Date().getFullYear();
    let pendentes = [
      itemRevisao("r-1", `${anoAtual}-10-15`, "LOJA PARCELA 1/3", "COMPRAS_IMPULSO", -12000),
      itemRevisao("r-2", `${anoAtual}-09-15`, "LOJA PARCELA 2/3", "COMPRAS_IMPULSO", -12000),
      itemRevisao("r-3", `${anoAtual}-08-15`, "LOJA PARCELA 3/3", "COMPRAS_IMPULSO", -12000),
      itemRevisao("r-4", `${anoAtual}-10-10`, "OUTRA COMPRA", "LAZER", -5000),
    ];
    const api = apiComRevisao(() => pendentes, {
      "PATCH /transacoes/r-1/categoria": (corpo) => {
        const atualizado = {
          ...pendentes[0],
          categoria: (corpo as { categoria: string }).categoria,
          origem_categoria: "pessoa",
        };
        pendentes = [pendentes[3]];
        return json(atualizado);
      },
    });
    await renderizar();

    const seletor = await screen.findByRole("combobox", {
      name: /Trocar categoria de LOJA PARCELA 1\/3, 15\/10, -R\$\s120,00/,
    });
    await userEvent.selectOptions(seletor, "EDUCACAO");

    expect(
      await screen.findByText("LOJA PARCELA 1/3 e mais 2 parecido(s): atualizados para Educação."),
    ).toBeInTheDocument();
    expect(screen.getByText("1 lançamento para conferir")).toBeInTheDocument();
    const proximoSeletor = screen.getByRole("combobox", {
      name: /Trocar categoria de OUTRA COMPRA, 10\/10, -R\$\s50,00/,
    });
    expect(proximoSeletor).toHaveFocus();
    expect(api.chamadas.find((c) => c.rota === "PATCH /transacoes/r-1/categoria")?.corpo).toEqual({
      categoria: "EDUCACAO",
    });
  });

  it("pagina quando há mais de 5 itens com Ver mais X (Y no total) e Mostrar menos pendências", async () => {
    const anoAtual = new Date().getFullYear();
    const pendentes = Array.from({ length: 7 }, (_, i) =>
      itemRevisao(`r-${i + 1}`, `${anoAtual}-10-${String(20 - i).padStart(2, "0")}`, `ITEM REVISAO ${i + 1}`, "LAZER"),
    );
    apiComRevisao(() => pendentes);
    await renderizar();

    expect(await screen.findByText("7 lançamentos para conferir")).toBeInTheDocument();
    expect(screen.getByText("ITEM REVISAO 5")).toBeInTheDocument();
    expect(screen.queryByText("ITEM REVISAO 6")).not.toBeInTheDocument();

    const verMais = screen.getByRole("button", { name: "Ver mais 2 (7 no total)" });
    await userEvent.click(verMais);

    expect(screen.getByText("ITEM REVISAO 6")).toBeInTheDocument();
    expect(screen.getByText("ITEM REVISAO 7")).toBeInTheDocument();
    const mostrarMenos = screen.getByRole("button", { name: "Mostrar menos pendências" });

    await userEvent.click(mostrarMenos);
    expect(screen.queryByText("ITEM REVISAO 6")).not.toBeInTheDocument();
  });

  it("reverte estado, mostra alerta e preserva foco na linha quando o PATCH falha", async () => {
    const anoAtual = new Date().getFullYear();
    const pendentes = [itemRevisao("r-1", `${anoAtual}-10-15`, "PADARIA DO BAIRRO", "ALIMENTACAO", -2350)];
    apiComRevisao(() => pendentes, {
      "PATCH /transacoes/r-1/categoria": () => json({ title: "Serviço indisponível.", status: 500 }, 500),
    });
    await renderizar();

    const seletor = await screen.findByRole("combobox", {
      name: /Trocar categoria de PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    await userEvent.selectOptions(seletor, "SAUDE");

    const alerta = await screen.findByRole("alert");
    expect(alerta).toHaveTextContent(
      "Não consegui salvar agora. Nada mudou — tente de novo. Algo deu errado do nosso lado. Tente de novo em instantes.",
    );
    expect(seletor).toHaveValue("");
    expect(seletor).toHaveAttribute("aria-disabled", "false");
    expect(seletor).toHaveAttribute("aria-describedby", "revisao-erro-r-1");
    expect(seletor).toHaveFocus();
  });

  it("exibe aviso sem dizer Nada mudou quando o PATCH salva mas a recarga da lista falha", async () => {
    const anoAtual = new Date().getFullYear();
    const pendentes = [
      itemRevisao("r-1", `${anoAtual}-10-15`, "PADARIA DO BAIRRO", "ALIMENTACAO", -2350),
      itemRevisao("r-2", `${anoAtual}-10-12`, "FARMACIA CENTRAL", "SAUDE", -8900),
    ];
    let falharListaRevisao = false;
    const api = apiComRevisao(() => pendentes, {
      "GET /transacoes": (_corpo, _init, busca) => {
        if (busca?.includes("para_revisar=true")) {
          if (falharListaRevisao) return json({ title: "Falha temporária", status: 500 }, 500);
          return pagina(pendentes);
        }
        return pagina(TRANSACOES);
      },
      "PATCH /transacoes/r-1/categoria": (corpo) => {
        falharListaRevisao = true;
        return json({ ...pendentes[0], categoria: (corpo as { categoria: string }).categoria, origem_categoria: "pessoa" });
      },
    });
    await renderizar();

    const botao1 = await screen.findByRole("button", {
      name: /Confirmar Alimentação para PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    const raioXAntes = api.chamadas.filter((c) => c.rota === "GET /raio-x").length;

    await userEvent.click(botao1);

    expect(
      await screen.findByText(
        "PADARIA DO BAIRRO: confirmada em Alimentação. Não consegui atualizar a lista agora; tente recarregar em instantes.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Nada mudou/)).not.toBeInTheDocument();
    expect(screen.queryByText("PADARIA DO BAIRRO")).not.toBeInTheDocument();
    await waitFor(() => expect(api.chamadas.filter((c) => c.rota === "GET /raio-x").length).toBeGreaterThan(raioXAntes));
  });

  it("bloqueia clique concorrente enquanto uma pendência está salvando", async () => {
    const anoAtual = new Date().getFullYear();
    let pendentes = [
      itemRevisao("r-1", `${anoAtual}-10-15`, "PADARIA DO BAIRRO", "ALIMENTACAO", -2350),
      itemRevisao("r-2", `${anoAtual}-10-12`, "FARMACIA CENTRAL", "SAUDE", -8900),
    ];
    let resolverPatch: () => void = () => {};
    const api = apiComRevisao(() => pendentes, {
      "PATCH /transacoes/r-1/categoria": async (corpo) => {
        await new Promise<void>((resolve) => {
          resolverPatch = resolve;
        });
        const atualizado = {
          ...pendentes[0],
          categoria: (corpo as { categoria: string }).categoria,
          origem_categoria: "pessoa",
        };
        pendentes = [pendentes[1]];
        return json(atualizado);
      },
    });
    await renderizar();

    const botao1 = await screen.findByRole("button", {
      name: /Confirmar Alimentação para PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    const botao2 = screen.getByRole("button", {
      name: /Confirmar Saúde para FARMACIA CENTRAL, 12\/10, -R\$\s89,00/,
    });

    const clique1 = userEvent.click(botao1);
    await waitFor(() => expect(botao1).toHaveAttribute("aria-disabled", "true"));
    expect(botao2).toHaveAttribute("aria-disabled", "true");

    await userEvent.click(botao2);
    expect(api.chamadas.filter((c) => c.rota.startsWith("PATCH /transacoes/"))).toHaveLength(1);

    resolverPatch();
    await clique1;
    expect(await screen.findByText("PADARIA DO BAIRRO: confirmada em Alimentação.")).toBeInTheDocument();
  });

  it("ao confirmar o último item, desmonta o cartão, anuncia em status persistente e move foco para TransacoesDoMes", async () => {
    const anoAtual = new Date().getFullYear();
    let pendentes = [itemRevisao("r-1", `${anoAtual}-10-15`, "PADARIA DO BAIRRO", "ALIMENTACAO", -2350)];
    apiComRevisao(() => pendentes, {
      "PATCH /transacoes/r-1/categoria": () => {
        pendentes = [];
        return json({ ...TRANSACOES[0], id: "r-1", categoria: "ALIMENTACAO", origem_categoria: "pessoa" });
      },
    });
    await renderizar();

    const botaoConfirmar = await screen.findByRole("button", {
      name: /Confirmar Alimentação para PADARIA DO BAIRRO, 15\/10, -R\$\s23,50/,
    });
    await userEvent.click(botaoConfirmar);

    await waitFor(() => expect(screen.queryByRole("heading", { name: "Para revisar" })).not.toBeInTheDocument());
    expect(screen.getByText("PADARIA DO BAIRRO: confirmada em Alimentação. Tudo revisado por aqui.")).toBeInTheDocument();

    const tituloMes = screen.getByRole("heading", { name: "Alguma categoria errada?" });
    const containerMes = tituloMes.closest("[tabindex='-1']") as HTMLElement;
    expect(containerMes).toHaveFocus();
  });
});
