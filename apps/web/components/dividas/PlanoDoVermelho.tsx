"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { GraficoDoSaldo } from "@/components/dividas/GraficoDoSaldo";
import { Erro, Falha } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { atualizarPerfil, montarCalendario } from "@/lib/api/cliente";
import type { Calendario, MudancaDeData, PedidoDoCalendario, SituacaoDoCalendario } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const diaDoMes = (data: string) => Number(data.slice(8));
const dias = (n: number) => `${n} ${n === 1 ? "dia" : "dias"}`;
const junta = (nomes: string[]) =>
  nomes.length > 1 ? `${nomes.slice(0, -1).join(", ")} e ${nomes[nomes.length - 1]}` : (nomes[0] ?? "");

/** Uma sugestão em uma frase. Só repete o que a API calculou. */
export function fraseDaMudanca(m: MudancaDeData): string {
  const o_que = `${m.descricao} (${reais(m.valor_centavos)})`;
  const acao =
    m.tipo === "adiar_compra"
      ? `Adiar a compra ${o_que} de ${dataCurta(m.de)} para ${dataCurta(m.para)}`
      : `Pedir que o vencimento de ${o_que} passe do dia ${diaDoMes(m.de)} para o dia ${diaDoMes(m.para)}`;
  const ganho =
    m.economia_centavos != null
      ? `cerca de ${reais(m.economia_centavos)} de juros a menos`
      : `menos saldo negativo no período`;
  return `${acao}, quando entra ${m.entrada}: ${ganho}.`;
}

/** O texto em destaque e lido em voz alta. */
export function frasesDoCalendario(k: Calendario): string[] {
  const frases: string[] = [];
  if (k.saldo_inicial_centavos < 0) {
    frases.push(
      k.volta_ao_azul
        ? `Hoje você está no vermelho. Pela previsão, volta ao azul em ${dataCurta(k.volta_ao_azul)}.`
        : `Hoje você está no vermelho e a previsão não mostra volta ao azul nos próximos ${k.dias.length} dias.`,
    );
  }
  const v = k.proximo_vermelho;
  if (v) {
    const quando = v.em_dias === 0 ? "Hoje" : `Em ${dataCurta(v.data)}`;
    frases.push(
      `${quando} o saldo deve ficar negativo${k.saldo_inicial_centavos < 0 ? " de novo" : ""}, ` +
        `faltando até ${reais(v.falta_centavos)}.`,
    );
  } else if (k.saldo_inicial_centavos >= 0) {
    frases.push(`Nos próximos ${k.dias.length} dias a previsão não mostra saldo negativo.`);
  }
  const depois = k.com_as_mudancas;
  if (depois?.juros_centavos != null && k.situacao.juros_centavos != null) {
    frases.push(
      `Com as mudanças abaixo, os juros em ${k.dias.length} dias caem de ${reais(k.situacao.juros_centavos)} para ` +
        `${reais(depois.juros_centavos)}, e o saldo fica negativo em ${dias(depois.dias_no_vermelho)}, ` +
        `em vez de ${k.situacao.dias_no_vermelho}.`,
    );
  }
  return frases;
}

export function fraseDaAntecipacao(k: Calendario): string | null {
  const a = k.antecipacao;
  if (!a) return null;
  const custo =
    a.juros_a_mais_centavos != null
      ? `custaria cerca de ${reais(a.juros_a_mais_centavos)} a mais em juros`
      : "deixaria o saldo mais negativo";
  return (
    `Pagar ${junta(a.descricoes)} até o dia ${a.ate_dia}, logo depois do salário, ${custo} nos próximos ` +
    `${k.dias.length} dias: o dinheiro sai antes e o limite fica usado por mais tempo.`
  );
}

interface Props {
  temDivida: boolean;
  /** Muda quando uma dívida muda: a taxa usada na conta pode ter mudado. */
  versao: number;
}

/**
 * Plano de Saída do Vermelho (RF13): o saldo previsto dia a dia, o aviso de quando fica negativo e as mudanças de
 * data que diminuem os juros. O saldo só é guardado se a pessoa pedir o aviso no Início.
 */
export function PlanoDoVermelho({ temDivida, versao }: Props) {
  const [pedido, setPedido] = useState<PedidoDoCalendario>({});
  const buscar = useCallback((sinal: AbortSignal) => montarCalendario(pedido, sinal), [pedido]);
  const { carga, recarregar, tentarDeNovo } = useCarregar(buscar);
  const [mudando, setMudando] = useState(false);
  const { Cartao, Botao } = usePandora();

  const vista = useRef(versao);
  useEffect(() => {
    if (vista.current === versao) return;
    vista.current = versao;
    recarregar();
  }, [versao, recarregar]);

  if (carga.tipo === "carregando") return null;
  if (carga.tipo === "erro") {
    // Sem pedido da pessoa, o raio-x acima já mostra o que falta.
    if (pedido.saldo_centavos === undefined) return null;
    return (
      <Falha
        erro={carga.erro}
        titulo="Não consegui montar o calendário"
        onTentar={() => {
          setPedido({});
          tentarDeNovo();
        }}
      />
    );
  }
  const { contas, calendario, saldo_do_perfil } = carga.dados;
  if (!temDivida && !contas.some((c) => c.cobrancas_do_cheque > 0)) return null;

  return (
    <Cartao sobre="Cheque especial" titulo="Plano de saída do vermelho">
      {!calendario || mudando ? (
        <details className="app-detalhes" open={mudando || undefined}>
          <summary>Ativar o plano</summary>
          <FormularioDoPlano
            contas={contas}
            onPedir={(novo) => {
              setPedido(novo);
              setMudando(false);
            }}
          />
        </details>
      ) : null}

      {calendario && !mudando ? (
        <>
          <Resultado k={calendario} />
          <Aviso k={calendario} doPerfil={saldo_do_perfil} todas={calendario.contas.length === contas.length} />
          <Botao variante="fantasma" onClick={() => setMudando(true)}>
            Mudar o saldo ou as contas
          </Botao>
        </>
      ) : null}
    </Cartao>
  );
}

function FormularioDoPlano({
  contas,
  onPedir,
}: {
  contas: SituacaoDoCalendario["contas"];
  onPedir: (pedido: PedidoDoCalendario) => void;
}) {
  const [fora, setFora] = useState<ReadonlySet<string>>(new Set());
  const [situacao, setSituacao] = useState("vermelho");
  const [valor, setValor] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const escolhidas = contas.filter((c) => !fora.has(c.conta_id));

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    const centavos = centavosDeTexto(valor);
    if (escolhidas.length === 0) return setErro("Marque ao menos uma conta.");
    if (centavos === null || centavos < 0) return setErro("Informe o valor sem sinal. Exemplo: 2700,00.");
    setErro(null);
    onPedir({
      saldo_centavos: situacao === "vermelho" ? -centavos : centavos,
      ...(escolhidas.length < contas.length ? { contas: escolhidas.map((c) => c.conta_id) } : {}),
    });
  }

  return (
    <form className="app-formulario" onSubmit={enviar} aria-label="Plano de saída do vermelho" noValidate>
      <p>Para prever o saldo dia a dia, preciso saber quanto há hoje, sem somar o limite.</p>
      {contas.length > 1 ? (
        <fieldset className="app-pergunta">
          <legend className="app-rotulo">Contas que entram</legend>
          {contas.map((c) => (
            <ConsentimentoControlado
              key={c.conta_id}
              marcado={!fora.has(c.conta_id)}
              onChange={(marcado) => {
                const nova = new Set(fora);
                if (marcado) nova.delete(c.conta_id);
                else nova.add(c.conta_id);
                setFora(nova);
              }}
            >
              {c.nome}
            </ConsentimentoControlado>
          ))}
        </fieldset>
      ) : null}
      <Selecao rotulo="Somando essas contas, hoje está" value={situacao} onChange={(e) => setSituacao(e.target.value)}>
        <option value="vermelho">No vermelho, usando o limite</option>
        <option value="azul">No azul</option>
      </Selecao>
      <Campo rotulo="Valor (R$)" inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} />
      <Erro>{erro}</Erro>
      <BotaoEnviar>Ver o calendário</BotaoEnviar>
    </form>
  );
}

function Resultado({ k }: { k: Calendario }) {
  const { Selo, SeloCalculado, BlocoCalculado } = usePandora();
  const frases = frasesDoCalendario(k);
  const antecipacao = fraseDaAntecipacao(k);
  const comMovimento = k.dias.filter((d) => d.movimentos.length > 0);
  return (
    <div className="app-resultado">
      <div role="status" className="app-resultado">
        {frases.map((f, i) => (
          <p key={f}>{i < 2 ? <strong>{f}</strong> : f}</p>
        ))}
      </div>
      <Ouvir texto={[...frases, ...k.mudancas.map(fraseDaMudanca)].join(" ")} />
      {k.proximo_vermelho?.avisar ? (
        <Selo tom="alerta" icone="alerta">
          {k.proximo_vermelho.em_dias === 0 ? "É hoje" : `Faltam ${dias(k.proximo_vermelho.em_dias)}`}
        </Selo>
      ) : null}

      <h3 className="app-rotulo">O que diminui os juros</h3>
      {k.mudancas.length > 0 ? (
        <ul className="pd-lista">
          {k.mudancas.map((m) => (
            <li key={`${m.descricao}-${m.de}`}>
              <span className="pd-lista-texto">{fraseDaMudanca(m)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>Nenhuma mudança de data diminui os juros nesse período.</p>
      )}
      {antecipacao ? (
        <div role="note" aria-label="Logo depois do salário" className="app-resultado">
          <Selo tom="alerta" icone="alerta">
            Logo depois do salário
          </Selo>
          <p>{antecipacao}</p>
        </div>
      ) : null}

      <GraficoDoSaldo
        key={k.dias[0].data + k.saldo_inicial_centavos}
        dias={k.dias}
        titulo="Saldo previsto no fim de cada dia, sem o limite"
      />
      <details className="app-detalhes">
        <summary>Dia a dia</summary>
        <table className="app-tabela">
          <thead>
            <tr>
              <th scope="col">Dia</th>
              <th scope="col">O que se repete</th>
              <th scope="col">Saldo</th>
            </tr>
          </thead>
          <tbody>
            {comMovimento.map((d) => (
              <tr key={d.data}>
                <th scope="row">{dataCurta(d.data)}</th>
                <td>
                  {d.movimentos.map((m, i) => (
                    <span key={`${m.descricao}-${i}`} className="app-linha-propria">
                      {m.descricao}: {reais(m.valor_centavos)}
                    </span>
                  ))}
                </td>
                <td className="pd-num">{reais(d.saldo_centavos)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      {k.observacoes.map((o) => (
        <p key={o} className="pd-apoio">
          {o}
        </p>
      ))}
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={k.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </div>
  );
}

/** O aviso no Início usa o saldo do perfil: guardar é escolha da pessoa e só vale com todas as contas. */
function Aviso({ k, doPerfil, todas }: { k: Calendario; doPerfil: boolean; todas: boolean }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [guardado, setGuardado] = useState(false);

  if (doPerfil || guardado) {
    return (
      <p className="pd-apoio" role="status">
        Aviso ligado: o Início avisa 5 dias antes de o saldo ficar negativo, pelo saldo guardado no seu perfil.
        Atualize o valor quando ele mudar.
      </p>
    );
  }
  if (!todas) return <p className="pd-apoio">O aviso no Início vale para o plano com todas as contas.</p>;
  return (
    <>
      <Botao
        variante="secundario"
        onClick={() =>
          void acao.executar(async () => {
            await atualizarPerfil({ saldo_atual_centavos: k.saldo_inicial_centavos });
            setGuardado(true);
          })
        }
      >
        Avisar no Início 5 dias antes
      </Botao>
      <p className="pd-apoio">Guarda este saldo no seu perfil.</p>
      <Erro>{acao.erro}</Erro>
    </>
  );
}
