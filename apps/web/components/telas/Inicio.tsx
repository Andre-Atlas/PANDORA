"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { AvisosRecebidos } from "@/components/apoio/AvisosRecebidos";
import { CampoPerguntaApp } from "@/components/Controlados";
import { Carregando, Falha } from "@/components/Estados";
import { fraseDaMudanca, frasesDoCalendario } from "@/components/dividas/PlanoDoVermelho";
import { CartaoDoRepasse } from "@/components/guardiao/AvisoDoRepasse";
import { CartaoDoCofre } from "@/components/guardiao/CofreDoBeneficio";
import { CartaoOpenFinance } from "@/components/openFinance/CartaoOpenFinance";
import { ResumoDaSemana } from "@/components/ResumoDaSemana";
import { EnvioExtrato } from "@/components/telas/EnvioExtrato";
import { ParaRevisar } from "@/components/telas/ParaRevisar";
import { LinkCuidado } from "@/components/cuidado/LinkCuidado";
import { LinkTransicao } from "@/components/transicao/LinkTransicao";
import { comoErroApi, useCarregar } from "@/components/useCarregar";
import { CATEGORIAS, NOME_DA_CATEGORIA } from "@/lib/api/categorias";
import {
  corrigirCategoria,
  listarTransacoes,
  listarTravas,
  montarCalendario,
  obterAvisoDoRepasse,
  obterCofre,
  obterRaioX,
  obterScore,
} from "@/lib/api/cliente";
import type { Categoria, RaioX, Score, Transacao } from "@/lib/api/tipos";
import { retirarPedidoDeBanco } from "@/lib/conta/sessao";
import { entregarAElpis } from "@/lib/elpis/entrega";
import { diaEMes, mesAtual, mesDaData, nomeDoMes, reais } from "@/lib/formato";
import { ROTA_CONTA, ROTA_DIVIDAS, ROTA_METAS } from "@/lib/navegacao";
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
  const [anuncioRevisao, setAnuncioRevisao] = useState("");
  const transacoesRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const espera = setTimeout(() => {
      if (retirarPedidoDeBanco()) setBancoPrimeiro(true);
    });
    return () => clearTimeout(espera);
  }, []);

  const atualizar = useCallback(() => {
    setAnuncioRevisao("");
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
              O essencial que aparece neste mês: aluguel, mercado, contas e transporte. Nenhum plano mexe no essencial.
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
        <p role="status" className="pd-oculto">
          {anuncioRevisao}
        </p>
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
            <ResumoDaSemana key={`semana-${dados}`} />
            <CartaoScore key={`score-${dados}`} />
            <div className="app-largura-toda">
              <CartaoRaioX raioX={mes.raioX} transacoes={mes.transacoes} />
            </div>
            <div className="app-largura-toda">
              <ParaRevisar
                atualizacao={dados}
                onCorrigida={atualizar}
                onCarregada={(total) => {
                  if (total > 0) setAnuncioRevisao("");
                }}
                onZerada={(anuncio) => {
                  setAnuncioRevisao(anuncio);
                  transacoesRef.current?.focus();
                }}
              />
              <TransacoesDoMes
                mes={mes.raioX.mes}
                transacoes={mes.transacoes}
                tituloRef={transacoesRef}
                onCorrigida={atualizar}
              />
            </div>
          </>
        ) : mes ? (
          <div className="app-largura-toda">
            <CartaoScore key={`score-${dados}`} />
          </div>
        ) : null}

        <div className="app-links-grade">
          <LinkCartao
            icone="alvo"
            titulo="Metas e previsão"
            descricao="Próximos 30, 60 e 90 dias"
            onClick={() => router.push(ROTA_METAS)}
          />
          <LinkTransicao />
          <LinkCuidado />
          <LinkCartao
            icone="pessoas"
            titulo="Minha conta e dados"
            descricao="Seus números, autorização, tema e saída"
            onClick={() => router.push(ROTA_CONTA)}
          />
        </div>
      </div>
    </>
  );
}

/** Com o saldo guardado no perfil, avisa 5 dias antes de ele ficar negativo (RF13). */
function AvisoDoVermelho() {
  const { Cartao, LinkCartao } = usePandora();
  const router = useRouter();
  const buscar = useCallback((sinal: AbortSignal) => montarCalendario({}, sinal), []);
  const { carga } = useCarregar(buscar);
  // Sem extrato, sem saldo ou longe do vermelho, não há o que avisar.
  const k = carga.tipo === "pronto" ? carga.dados.calendario : null;
  if (!k?.proximo_vermelho?.avisar) return null;
  const sugestao = k.mudancas[0];
  return (
    <>
      <Cartao tom="alerta" titulo="Seu saldo deve ficar negativo em breve">
        {frasesDoCalendario(k)
          .slice(0, 2)
          .map((f) => (
            <p key={f}>{f}</p>
          ))}
        {sugestao ? <p>{fraseDaMudanca(sugestao)}</p> : null}
        <p className="pd-apoio">Pelo saldo guardado no seu perfil.</p>
      </Cartao>
      <LinkCartao
        icone="balanca"
        titulo="Ver o plano em Dívidas"
        descricao="O saldo dia a dia e o que adiar"
        onClick={() => router.push(ROTA_DIVIDAS)}
      />
    </>
  );
}

/** Lembretes do momento: a trava que está valendo e o aviso de quando o dinheiro entra (RF11). */
function Lembretes() {
  const { Cartao } = usePandora();
  const travas = useCarregar(listarTravas);
  const repasse = useCarregar(obterAvisoDoRepasse);
  const cofre = useCarregar(obterCofre);

  // Sem resposta, o lembrete não aparece: a tela do Guardião mostra o erro.
  const valendo = travas.carga.tipo === "pronto" ? travas.carga.dados.filter((t) => t.valendo_agora) : [];
  const noturna = valendo.some((t) => t.tipo === "pausa_noturna");
  const aviso = repasse.carga.tipo === "pronto" ? repasse.carga.dados.aviso : null;
  // O cofre só aparece para quem ligou o aviso e teve saída depois do último benefício.
  const beneficio =
    cofre.carga.tipo === "pronto" && cofre.carga.dados.ligado && cofre.carga.dados.creditos[0]?.saidas.length
      ? cofre.carga.dados
      : null;
  // Se o aviso detalhado falhar, o lembrete do dia escolhido continua aparecendo.
  const soODia = repasse.carga.tipo === "erro" && valendo.some((t) => t.tipo === "aviso_pos_renda");

  return (
    <>
      <AvisoDoVermelho />
      {noturna || soODia ? (
        <Cartao tom="alerta" titulo={noturna ? "Sua pausa noturna está valendo" : "Hoje é dia de entrar dinheiro"}>
          <p>
            Você pediu este lembrete. Se for decidir algo sobre dinheiro agora, dá para esperar e olhar de novo com
            calma.
          </p>
        </Cartao>
      ) : null}
      {beneficio ? (
        <CartaoDoCofre credito={beneficio.creditos[0]} horas={beneficio.horas} limite={beneficio.limite_centavos} />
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

/** O que ficou depois de todos os gastos do mês, não só do essencial. */
function SobraDoMes({ sobra }: { sobra: number }) {
  return (
    <p className="pd-apoio">
      Folga é o que fica depois do essencial, antes dos outros gastos.{" "}
      {sobra >= 0 ? (
        <>
          Depois de todos os gastos do mês, sobraram <strong className="pd-num">{reais(sobra)}</strong>.
        </>
      ) : (
        <>
          Somando todos os gastos, o mês fechou <strong className="pd-num">{reais(-sobra)}</strong> no vermelho.
        </>
      )}
    </p>
  );
}

/**
 * Mês em andamento com salário esperado: do salário sai tudo o que já foi gasto e o que guardar para o essencial
 * que ainda vem; o resto é a margem de folga. O essencial já pago entra no gasto, não no que guardar.
 */
function PlanoDoMes({
  raioX,
  esperado,
  ate,
  transacoes,
}: {
  raioX: RaioX;
  esperado: number;
  ate: string | null;
  transacoes: Transacao[];
}) {
  const { Trilho } = usePandora();
  const gasto = raioX.gastos_centavos;
  const essencialPago = raioX.minimo_existencial_centavos;
  const guardar = raioX.a_guardar_centavos ?? 0;
  const margem = raioX.margem_folga_centavos ?? esperado - gasto;
  const essencialEsperado = raioX.essencial_esperado_centavos ?? null;
  const essenciais = transacoes.filter((t) => t.essencial && t.valor_centavos < 0);
  const item = (marca: string, nome: string, valor: number) => (
    <div className="pd-legenda-item">
      <span className="pd-apoio">
        <i
          className={`pd-legenda-marca ${marca}`}
          style={marca ? undefined : { background: "var(--superficie-2)", boxShadow: "inset 0 0 0 1px var(--linha)" }}
        />
        {nome}
      </span>
      <strong className="pd-num">{reais(valor)}</strong>
    </div>
  );

  return (
    <>
      <p className="pd-apoio">
        O mês ainda está correndo{ate ? `: os lançamentos vão até ${ate}` : ""}. O salário deste mês ainda não entrou; o
        valor esperado vem dos meses anteriores. Recebido até agora: {reais(raioX.renda_centavos)}.
      </p>

      <h3 className="app-subtitulo">Para onde vai o salário</h3>
      <Trilho
        partes={[
          // A margem é o trilho que sobra, sem cor: o que ainda não tem destino.
          { valor: gasto / 100, tom: "vaso" },
          { valor: guardar / 100, tom: "ok" },
        ]}
        total={Math.max(esperado, gasto + guardar) / 100}
        rotulo={`De ${reais(esperado)}: ${reais(gasto)} já gastos, ${reais(guardar)} a guardar para o essencial e ${reais(
          margem,
        )} de margem de folga`}
      />
      <div className="pd-legenda">
        {item("pd-tom-vaso", "Já gasto no mês", gasto)}
        {essencialEsperado !== null ? item("pd-tom-ok", "A guardar para o essencial", guardar) : null}
        {item("", "Margem de folga", margem)}
      </div>
      {margem < 0 ? (
        <p className="pd-apoio">
          Faltam {reais(-margem)}: o que já saiu e o essencial que ainda vem passam do salário esperado.
        </p>
      ) : null}

      {essencialEsperado !== null ? (
        <>
          <h3 className="app-subtitulo">O essencial do mês</h3>
          <Trilho
            partes={[{ valor: essencialPago / 100, tom: "ok" }]}
            total={Math.max(essencialEsperado, essencialPago) / 100}
            rotulo={`${reais(essencialPago)} já pagos de ${reais(essencialEsperado)} esperados`}
          />
          <p className="pd-apoio">
            {reais(essencialPago)} já pagos de {reais(essencialEsperado)} esperados, pela média dos meses anteriores.{" "}
            {guardar > 0 ? `Guarde ${reais(guardar)} para o essencial que ainda vem.` : "O essencial esperado já foi pago."}
          </p>
        </>
      ) : null}
      {essenciais.length > 0 ? (
        <>
          <h3 className="app-subtitulo">Essenciais deste mês</h3>
          <ul className="pd-lista">
            {essenciais.map((t) => (
              <li key={t.id}>
                <span className="pd-lista-texto">
                  {t.descricao_mascarada}
                  <span className="pd-apoio">
                    {" "}
                    · {diaEMes(t.data_hora)} · {NOME_DA_CATEGORIA[t.categoria]}
                  </span>
                </span>
                <strong className="pd-num">{reais(-t.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </>
  );
}

/**
 * `ultimoLancamento` é o mais recente do mês. No mês que ainda corre, o salário pode não ter entrado: a renda e
 * a folga valem só até esse dia, e uma folga negativa não é o retrato do mês.
 */
function CartaoRaioX({ raioX, transacoes }: { raioX: RaioX; transacoes: Transacao[] }) {
  const ultimoLancamento = transacoes[0]?.data_hora;
  const emAndamento = raioX.mes === mesAtual();
  const ate = emAndamento && ultimoLancamento ? diaEMes(ultimoLancamento) : null;
  const { Cartao, Trilho, SeloCalculado, BlocoCalculado } = usePandora();
  const protegido = raioX.minimo_existencial_centavos;
  // Salário que o histórico diz que ainda vai entrar neste mês; a API só manda no mês em andamento.
  const esperado = emAndamento ? (raioX.salario_esperado_centavos ?? null) : null;
  const folga = raioX.folga_centavos;
  const nomeDaFolga = emAndamento ? "Folga até agora" : "Folga real";

  return (
    <Cartao
      sobre={`Raio-X de ${nomeDoMes(raioX.mes)}`}
      titulo={
        esperado !== null
          ? `Salário esperado: ${reais(esperado)}`
          : emAndamento
            ? `Renda até agora: ${reais(raioX.renda_centavos)}`
            : `Renda de ${reais(raioX.renda_centavos)}`
      }
    >
      <SeloCalculado />
      {esperado !== null ? (
        <PlanoDoMes raioX={raioX} esperado={esperado} ate={ate} transacoes={transacoes} />
      ) : emAndamento ? (
        <p className="pd-apoio">
          O mês ainda está correndo{ate ? `: os lançamentos vão até ${ate}` : ""}. A conta fecha quando o salário e o
          resto do mês entrarem.
        </p>
      ) : null}
      {raioX.salario_centavos > 0 && raioX.outras_entradas_centavos > 0 ? (
        <p className="pd-apoio">
          {reais(raioX.salario_centavos)} de salário e {reais(raioX.outras_entradas_centavos)} de outras entradas. A
          folga conta só com o salário, que é o que se repete todo mês.
        </p>
      ) : null}
      {esperado !== null ? null : protegido > 0 ? (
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
                {nomeDaFolga}
              </span>
              <strong className="pd-num">{reais(folga)}</strong>
            </div>
          </div>
          {/* A folga só desconta o essencial: sem esta linha, "folga real" parecia o que sobrou no fim do mês
              (teste de uso de 04/12/2026). A conta é a mesma "O que de fato sobrou" da Elpis; no mês que ainda
              corre ela não fecha, então só aparece no mês encerrado. */}
          {!emAndamento && raioX.gastos_centavos > 0 ? (
            <SobraDoMes sobra={raioX.renda_centavos - raioX.gastos_centavos} />
          ) : null}
        </>
      ) : (
        // Sem o essencial, a "folga" seria a renda inteira, e parte dela já tem destino.
        <p className="pd-apoio">
          Nenhum gasto essencial identificado neste mês, então ainda não dá para dizer quanto é folga. Se algum já está
          na lista, corrija a categoria.
        </p>
      )}
      {folga < 0 && !emAndamento ? (
        <p className="pd-apoio">
          O essencial passou da renda em {reais(-folga)}. Não é falha sua: é o ponto de partida do plano.
        </p>
      ) : null}

      {raioX.gastos.length > 0 || raioX.fatura_sem_detalhe_centavos > 0 ? (
        <>
          <h3 className="app-subtitulo">Para onde foi o dinheiro</h3>
          <ul className="pd-lista">
            {raioX.fatura_sem_detalhe_centavos > 0 ? (
              <li>
                <span className="pd-lista-texto">
                  Fatura do cartão
                  <span className="pd-apoio"> · sem o detalhe das compras</span>
                </span>
                <strong className="pd-num">{reais(raioX.fatura_sem_detalhe_centavos)}</strong>
              </li>
            ) : null}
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
      {raioX.fatura_sem_detalhe_centavos > 0 ? (
        <p className="pd-apoio">
          A fatura paga entrou nos gastos porque as compras do cartão deste mês não estão no app. Envie a fatura para
          ver em que o dinheiro foi gasto.
        </p>
      ) : null}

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

/** Quantas transações aparecem antes de "Ver todas". */
const VISIVEIS = 8;

function TransacoesDoMes({
  mes,
  transacoes,
  tituloRef,
  onCorrigida,
}: {
  mes: string;
  transacoes: Transacao[];
  tituloRef?: RefObject<HTMLHeadingElement | null>;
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
    <Cartao sobre={`Transações de ${nomeDoMes(mes)}`}>
      <h2 ref={tituloRef} tabIndex={-1} className="pd-cartao-titulo">
        Alguma categoria errada?
      </h2>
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
