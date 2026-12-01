"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { AvisosRecebidos } from "@/components/apoio/AvisosRecebidos";
import { CampoPerguntaApp } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { CartaoDoRepasse } from "@/components/guardiao/AvisoDoRepasse";
import { CartaoOpenFinance } from "@/components/openFinance/CartaoOpenFinance";
import { comoErroApi, useCarregar } from "@/components/useCarregar";
import { CATEGORIAS, NOME_DA_CATEGORIA } from "@/lib/api/categorias";
import {
  corrigirCategoria,
  enviarExtrato,
  listarTransacoes,
  listarTravas,
  obterAvisoDoRepasse,
  obterRaioX,
  obterScore,
  situacaoExtrato,
} from "@/lib/api/cliente";
import type { Categoria, Extrato, RaioX, Score, Transacao } from "@/lib/api/tipos";
import { retirarPedidoDeBanco } from "@/lib/conta/sessao";
import { entregarAElpis } from "@/lib/elpis/entrega";
import { diaEMes, mesDaData, nomeDoMes, reais } from "@/lib/formato";
import { ROTA_CONTA, ROTA_METAS } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

type Mes = { tipo: "vazio" } | { tipo: "pronto"; raioX: RaioX; transacoes: Transacao[] };

const mensagem = (erro: unknown) => comoErroApi(erro).message;

/**
 * O mês mostrado é o da transação mais recente, não o do relógio: quem envia
 * o extrato de outubro em novembro quer ver outubro.
 */
async function carregarMes(sinal: AbortSignal): Promise<Mes> {
  const recente = await listarTransacoes({ porPagina: 1 }, sinal);
  if (recente.itens.length === 0) return { tipo: "vazio" };
  const mes = mesDaData(recente.itens[0].data_hora);
  const [raioX, doMes] = await Promise.all([obterRaioX(mes, sinal), listarTransacoes({ mes, porPagina: 200 }, sinal)]);
  return { tipo: "pronto", raioX, transacoes: doMes.itens };
}

export { ROTA_METAS };

/**
 * Tela 2 da galeria: Início com o Raio-X do mês, a entrada de dados (extrato ou
 * Open Finance) e a correção de categoria. Tudo vem da API; o que ela ainda não
 * tem dados para calcular mostra o que falta, nunca um valor fixo.
 */
export function Inicio() {
  const { CabecalhoMito, LinkCartao } = usePandora();
  const router = useRouter();
  const { carga, recarregar, tentarDeNovo } = useCarregar(carregarMes);
  // Muda quando chegam dados novos, para o score ser calculado de novo.
  const [dados, setDados] = useState(0);
  // Quem escolheu "Conectar pelo Open Finance" nas perguntas vê esse cartão primeiro.
  const [bancoPrimeiro, setBancoPrimeiro] = useState(false);

  useEffect(() => {
    const espera = setTimeout(() => {
      if (retirarPedidoDeBanco()) setBancoPrimeiro(true);
    });
    return () => clearTimeout(espera);
  }, []);

  const atualizar = useCallback(() => {
    recarregar();
    setDados((n) => n + 1);
  }, [recarregar]);

  const mes = carga.tipo === "pronto" ? carga.dados : null;
  const raioX = mes?.tipo === "pronto" ? mes.raioX : null;
  const levarAElpis = (texto?: string) => {
    entregarAElpis(texto === undefined ? { tipo: "voz" } : { tipo: "pergunta", texto });
    router.push("/elpis");
  };
  const openFinance = <CartaoOpenFinance onMudanca={atualizar} />;

  return (
    <>
      <CabecalhoMito titulo="Olá">
        {raioX && raioX.minimo_existencial_centavos > 0 ? (
          <>
            <p className="pd-mito-sub" style={{ fontWeight: 700 }}>
              Protegido em {nomeDoMes(raioX.mes)}
            </p>
            <p className="pd-valor-xl">{reais(raioX.minimo_existencial_centavos)}</p>
            <p className="pd-mito-sub">
              Seu mínimo existencial: aluguel, mercado, contas e transporte. Nenhum plano mexe nesse valor.
            </p>
          </>
        ) : raioX ? (
          // Mês que acabou de começar: um "R$ 0,00 protegido" diria que não há nada a proteger.
          <>
            <p className="pd-mito-sub" style={{ fontWeight: 700 }}>
              Ainda sem gasto essencial em {nomeDoMes(raioX.mes)}
            </p>
            <p className="pd-mito-sub">
              O seu mínimo existencial aparece aqui quando aluguel, mercado, contas ou transporte entrarem no extrato.
            </p>
          </>
        ) : (
          <p className="pd-mito-sub">O seu Raio-X aparece aqui depois do primeiro extrato.</p>
        )}
      </CabecalhoMito>

      <div className="pd-corpo">
        <AvisosRecebidos />
        <Lembretes key={`lembretes-${dados}`} />

        {carga.tipo === "carregando" ? <Carregando texto="Carregando o seu mês…" /> : null}
        {carga.tipo === "erro" ? (
          <Falha erro={carga.erro} titulo="Não consegui abrir o seu mês" onTentar={tentarDeNovo} />
        ) : null}

        {carga.tipo !== "erro" ? (
          <CampoPerguntaApp anexo={false} onEnviar={levarAElpis} onVoz={() => levarAElpis()} />
        ) : null}

        {mes && bancoPrimeiro ? openFinance : null}
        {mes ? <EnvioExtrato primeiro={mes.tipo === "vazio"} onConcluido={atualizar} /> : null}
        {mes && !bancoPrimeiro ? openFinance : null}

        {mes?.tipo === "pronto" ? (
          <>
            <CartaoRaioX raioX={mes.raioX} />
            <TransacoesDoMes mes={mes.raioX.mes} transacoes={mes.transacoes} onCorrigida={atualizar} />
          </>
        ) : null}
        {mes ? <CartaoScore key={`score-${dados}`} /> : null}

        <LinkCartao
          icone="alvo"
          titulo="Metas e previsão"
          descricao="Próximos 30, 60 e 90 dias"
          onClick={() => router.push(ROTA_METAS)}
        />
        <LinkCartao
          icone="pessoas"
          titulo="Minha conta e dados"
          descricao="Seus números, autorização, tema e saída"
          onClick={() => router.push(ROTA_CONTA)}
        />
      </div>
    </>
  );
}

/** Lembretes do momento: a trava que está valendo e o aviso de quando o dinheiro entra (RF11). */
function Lembretes() {
  const { Cartao } = usePandora();
  const travas = useCarregar(listarTravas);
  const repasse = useCarregar(obterAvisoDoRepasse);

  // Sem resposta, o lembrete não aparece: a tela do Guardião mostra o erro.
  const valendo = travas.carga.tipo === "pronto" ? travas.carga.dados.filter((t) => t.valendo_agora) : [];
  const noturna = valendo.some((t) => t.tipo === "pausa_noturna");
  const aviso = repasse.carga.tipo === "pronto" ? repasse.carga.dados.aviso : null;
  // Se o aviso detalhado falhar, o lembrete do dia escolhido continua aparecendo.
  const soODia = repasse.carga.tipo === "erro" && valendo.some((t) => t.tipo === "aviso_pos_renda");

  return (
    <>
      {noturna || soODia ? (
        <Cartao tom="alerta" titulo={noturna ? "Sua pausa noturna está valendo" : "Hoje é dia de entrar dinheiro"}>
          <p>
            Você pediu este lembrete. Se for decidir algo sobre dinheiro agora, dá para esperar e olhar de novo com
            calma.
          </p>
        </Cartao>
      ) : null}
      {aviso ? (
        <CartaoDoRepasse
          aviso={aviso}
          onPausaLigada={() => {
            travas.recarregar();
            repasse.recarregar();
          }}
        />
      ) : null}
    </>
  );
}

function CartaoRaioX({ raioX }: { raioX: RaioX }) {
  const { Cartao, Trilho, SeloCalculado, BlocoCalculado } = usePandora();
  const protegido = raioX.minimo_existencial_centavos;
  const folga = raioX.folga_centavos;

  return (
    <Cartao sobre={`Raio-X de ${nomeDoMes(raioX.mes)}`} titulo={`Renda de ${reais(raioX.renda_centavos)}`}>
      <SeloCalculado />
      {protegido > 0 ? (
        <>
          <Trilho
            partes={[
              { valor: protegido / 100, tom: "ok" },
              { valor: Math.max(folga, 0) / 100, tom: "vaso" },
            ]}
            rotulo={`${reais(protegido)} protegidos e ${reais(Math.max(folga, 0))} de folga real`}
          />
          <div className="pd-legenda">
            <div className="pd-legenda-item">
              <span className="pd-apoio">
                <i className="pd-legenda-marca pd-tom-ok" />
                Protegido
              </span>
              <strong className="pd-num">{reais(protegido)}</strong>
            </div>
            <div className="pd-legenda-item">
              <span className="pd-apoio">
                <i className="pd-legenda-marca pd-tom-vaso" />
                Folga real
              </span>
              <strong className="pd-num">{reais(folga)}</strong>
            </div>
          </div>
        </>
      ) : (
        // Sem o essencial, a "folga" seria a renda inteira, e parte dela já tem destino.
        <p className="pd-apoio">
          Nenhum gasto essencial identificado neste mês, então ainda não dá para dizer quanto é folga. Se algum já está
          na lista, corrija a categoria.
        </p>
      )}
      {folga < 0 ? (
        <p className="pd-apoio">
          O essencial passou da renda em {reais(-folga)}. Não é falha sua: é o ponto de partida do plano.
        </p>
      ) : null}

      {raioX.gastos.length > 0 ? (
        <>
          <h3 className="app-subtitulo">Para onde foi o dinheiro</h3>
          <ul className="pd-lista">
            {raioX.gastos.map((gasto) => (
              <li key={gasto.categoria}>
                <span className="pd-lista-texto">
                  {NOME_DA_CATEGORIA[gasto.categoria]}
                  {gasto.essencial_centavos > 0 ? (
                    <span className="pd-apoio"> · {reais(gasto.essencial_centavos)} essencial</span>
                  ) : null}
                </span>
                <strong className="pd-num">{reais(gasto.total_centavos)}</strong>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="pd-apoio">Nenhum gasto classificado neste mês.</p>
      )}

      {raioX.encargos_centavos > 0 ? (
        <p>
          <strong>{reais(raioX.encargos_centavos)}</strong> do que saiu no mês foi só encargo: juros, multa, IOF,
          anuidade e tarifas.
        </p>
      ) : null}

      {raioX.negocio ? (
        <>
          <h3 className="app-subtitulo">Seu MEI separado de você</h3>
          <ul className="pd-lista">
            {(
              [
                ["Entrou de clientes", raioX.negocio.entradas_centavos],
                ["Saiu pelo negócio (guia e insumos)", raioX.negocio.saidas_centavos],
                ["Sobrou no negócio", raioX.negocio.resultado_centavos],
                ["Outras entradas suas", raioX.negocio.entradas_pessoais_centavos],
                ["Seus gastos pessoais", raioX.negocio.gastos_pessoais_centavos],
              ] as const
            ).map(([nome, valor]) => (
              <li key={nome}>
                <span className="pd-lista-texto">{nome}</span>
                <strong className="pd-num">{reais(valor)}</strong>
              </li>
            ))}
          </ul>
          <p className="pd-apoio">Se algo caiu no lado errado, corrija a categoria: o app aprende para os próximos.</p>
        </>
      ) : null}

      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={raioX.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </Cartao>
  );
}

type EstadoEnvio =
  | { tipo: "parado" }
  | { tipo: "enviando"; nome: string }
  | { tipo: "pronto"; extrato: Extrato }
  | { tipo: "erro"; mensagem: string };

/** Quantas vezes perguntar pela situação de um extrato ainda em processamento, uma por segundo. */
const CONSULTAS_DO_EXTRATO = 10;
const esperar = (ms: number) => new Promise((pronto) => setTimeout(pronto, ms));

function EnvioExtrato({ primeiro, onConcluido }: { primeiro: boolean; onConcluido: () => void }) {
  const { Cartao, Botao } = usePandora();
  const entrada = useRef<HTMLInputElement>(null);
  const idEntrada = useId();
  const [estado, setEstado] = useState<EstadoEnvio>({ tipo: "parado" });

  async function enviar(arquivo: File) {
    setEstado({ tipo: "enviando", nome: arquivo.name });
    try {
      let extrato = await enviarExtrato(arquivo);
      for (let i = 0; i < CONSULTAS_DO_EXTRATO && (extrato.status === "recebido" || extrato.status === "processando"); i++) {
        await esperar(1000);
        extrato = await situacaoExtrato(extrato.id);
      }
      if (extrato.status === "falhou") {
        setEstado({ tipo: "erro", mensagem: extrato.avisos?.[0] ?? "Não consegui ler esse arquivo." });
        return;
      }
      setEstado({ tipo: "pronto", extrato });
      if (extrato.status === "concluido") onConcluido();
    } catch (erro) {
      setEstado({ tipo: "erro", mensagem: mensagem(erro) });
    } finally {
      // Permite enviar o mesmo arquivo de novo.
      if (entrada.current) entrada.current.value = "";
    }
  }

  return (
    <Cartao
      sobre={primeiro ? "Para começar" : "Mais um mês"}
      titulo={primeiro ? "Envie um extrato ou fatura" : "Enviar outro extrato"}
    >
      <p>Em CSV, OFX ou PDF. Nome, CPF e conta são mascarados antes de qualquer análise.</p>
      <label htmlFor={idEntrada} className="pd-oculto">
        Extrato ou fatura
      </label>
      <input
        id={idEntrada}
        ref={entrada}
        className="pd-oculto"
        type="file"
        accept=".csv,.ofx,.pdf,text/csv,application/pdf,application/x-ofx"
        tabIndex={-1}
        onChange={(e) => {
          const arquivo = e.target.files?.[0];
          if (arquivo) void enviar(arquivo);
        }}
      />
      <Botao
        variante={primeiro ? "primario" : "secundario"}
        icone="upload"
        desativado={estado.tipo === "enviando"}
        onClick={() => entrada.current?.click()}
      >
        {estado.tipo === "enviando" ? "Enviando…" : "Escolher arquivo"}
      </Botao>
      <div role="status" aria-live="polite">
        {estado.tipo === "enviando" ? <p className="pd-apoio app-consultando">Lendo {estado.nome}…</p> : null}
        {estado.tipo === "pronto" ? <ResultadoExtrato extrato={estado.extrato} /> : null}
      </div>
      <Erro>{estado.tipo === "erro" ? estado.mensagem : null}</Erro>
    </Cartao>
  );
}

function ResultadoExtrato({ extrato }: { extrato: Extrato }) {
  if (extrato.status !== "concluido") {
    return <p className="pd-apoio">{extrato.nome_arquivo} ainda está sendo lido. Volte em instantes.</p>;
  }
  const n = extrato.transacoes_importadas ?? 0;
  const avisos = extrato.avisos ?? [];
  return (
    <>
      <p className="pd-apoio">
        {extrato.nome_arquivo}: {n} {n === 1 ? "transação lida" : "transações lidas"}.
      </p>
      {avisos.length > 0 ? (
        <ul className="pd-lista">
          {avisos.map((aviso) => (
            <li key={aviso}>
              <span className="pd-lista-texto pd-apoio">{aviso}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

/** Quantas transações aparecem antes de "Ver todas". */
const VISIVEIS = 8;

function TransacoesDoMes({
  mes,
  transacoes,
  onCorrigida,
}: {
  mes: string;
  transacoes: Transacao[];
  onCorrigida: () => void;
}) {
  const { Cartao, Botao } = usePandora();
  const [todas, setTodas] = useState(false);
  // Escolha feita agora, mostrada antes de a API confirmar; some se a correção falhar.
  const [escolhas, setEscolhas] = useState<Record<string, Categoria>>({});
  const [aviso, setAviso] = useState<string | null>(null);
  const visiveis = todas ? transacoes : transacoes.slice(0, VISIVEIS);

  async function corrigir(transacao: Transacao, categoria: Categoria) {
    setEscolhas((atual) => ({ ...atual, [transacao.id]: categoria }));
    setAviso(null);
    try {
      await corrigirCategoria(transacao.id, categoria);
      setAviso(`${transacao.descricao_mascarada}: agora em ${NOME_DA_CATEGORIA[categoria]}.`);
      onCorrigida();
    } catch (erro) {
      setEscolhas((atual) => {
        const resto = { ...atual };
        delete resto[transacao.id];
        return resto;
      });
      setAviso(`Não consegui corrigir. ${mensagem(erro)}`);
    }
  }

  return (
    <Cartao sobre={`Transações de ${nomeDoMes(mes)}`} titulo="Alguma categoria errada?">
      <p className="pd-apoio">Troque a categoria e o Raio-X se refaz. A sua escolha vale mais que a do modelo.</p>
      <ul className="app-transacoes">
        {visiveis.map((t) => (
          <li key={t.id} className="app-transacao">
            <div className="app-transacao-texto">
              <span>{t.descricao_mascarada}</span>
              <span className="pd-apoio">
                {diaEMes(t.data_hora)}
                {t.origem_categoria === "pessoa" ? " · corrigida por você" : null}
              </span>
            </div>
            <strong className="pd-num app-transacao-valor">{reais(t.valor_centavos)}</strong>
            <select
              className="app-campo app-transacao-categoria"
              aria-label={`Categoria de ${t.descricao_mascarada}, ${diaEMes(t.data_hora)}`}
              value={escolhas[t.id] ?? t.categoria}
              onChange={(e) => void corrigir(t, e.target.value as Categoria)}
            >
              {CATEGORIAS.map((c) => (
                <option key={c} value={c}>
                  {NOME_DA_CATEGORIA[c]}
                </option>
              ))}
            </select>
          </li>
        ))}
      </ul>
      <p role="status" className="pd-apoio">
        {aviso}
      </p>
      {transacoes.length > VISIVEIS ? (
        <Botao variante="fantasma" onClick={() => setTodas((t) => !t)}>
          {todas ? "Mostrar menos" : `Ver todas as ${transacoes.length}`}
        </Botao>
      ) : null}
    </Cartao>
  );
}

const NOME_DO_COMPONENTE: Record<Score["componentes"][number]["nome"], string> = {
  comprometimento_renda: "Renda comprometida",
  custo_medio_divida: "Custo médio das dívidas",
  reserva: "Reserva",
  dias_sem_apostas: "Dias sem apostas",
};

/** Score de saúde financeira. Sem dados para calcular, a API diz o que falta e o cartão repete. */
function CartaoScore() {
  const { Cartao, Trilho, SeloCalculado } = usePandora();
  const { carga } = useCarregar(obterScore);

  if (carga.tipo !== "pronto") {
    return (
      <Cartao sobre="Saúde financeira">
        {carga.tipo === "carregando" ? (
          <Carregando texto="Calculando o score…" />
        ) : (
          <p className="pd-apoio" role="status">
            {carga.erro.message}
          </p>
        )}
      </Cartao>
    );
  }

  const score: Score = carga.dados;
  return (
    <Cartao sobre="Saúde financeira">
      <div className="pd-linha">
        <p className="pd-valor-lg">{score.valor} de 100</p>
        <SeloCalculado />
      </div>
      <Trilho total={100} partes={[{ valor: score.valor, tom: "acao" }]} rotulo={`Score de ${score.valor} em 100`} />
      <ul className="pd-lista">
        {score.componentes.map((c) => (
          <li key={c.nome}>
            <span className="pd-lista-texto">
              {NOME_DO_COMPONENTE[c.nome]}
              <span className="pd-apoio app-linha-propria">{c.detalhe}</span>
            </span>
            <strong>{c.valor} de 100</strong>
          </li>
        ))}
      </ul>
      {/* Cada item de `ausentes` já vem da API como uma frase, com ponto. */}
      {score.ausentes.length > 0 ? (
        <p className="pd-apoio">Fora da conta por falta de dados: {score.ausentes.join(" ")}</p>
      ) : null}
    </Cartao>
  );
}
