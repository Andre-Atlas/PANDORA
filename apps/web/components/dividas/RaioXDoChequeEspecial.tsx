"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { GraficoDoSaldo } from "@/components/dividas/GraficoDoSaldo";
import { Erro, Falha } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useCarregar } from "@/components/useCarregar";
import { analisarChequeEspecial } from "@/lib/api/cliente";
import type { PedidoDoCheque, RaioXDoCheque } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, nomeDoMes, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const PERIODOS: Record<string, 3 | 12> = { "12 meses": 12, "3 meses": 3 };

/** O texto em destaque e lido em voz alta: só repete os números da API. */
export function frasesDoCheque(a: RaioXDoCheque): string[] {
  const mes = a.mes_de_referencia;
  const dias = mes
    ? `Em ${nomeDoMes(mes.mes)}, sua conta ficou ${mes.dias_no_vermelho} de ${mes.dias} dias no vermelho.`
    : `Sua conta ficou ${a.dias_no_vermelho} de ${a.dias.length} dias no vermelho.`;
  const custo = a.custo
    ? a.custo.por_ano_centavos > 0
      ? `Os juros custam cerca de ${reais(a.custo.por_ano_centavos)} por ano, ` +
        `${reais(a.custo.por_mes_centavos)} por mês, e o IOF soma cerca de ${reais(a.custo.iof_por_ano_centavos)} ` +
        "por ano (estimativa)."
      : "No período, a conta não pagou juros do limite."
    : "";
  const cobrado = a.cobrado_no_extrato_centavos
    ? `No extrato aparecem ${reais(a.cobrado_no_extrato_centavos)} de juros, IOF e tarifas do cheque especial ` +
      `entre ${dataCurta(a.desde)} e ${dataCurta(a.ate)}.`
    : "";
  const virada =
    a.volta_ao_azul_dia && a.volta_ao_vermelho_dia
      ? `A conta costuma voltar ao azul no dia ${a.volta_ao_azul_dia} e ficar negativa de novo no dia ` +
        `${a.volta_ao_vermelho_dia}.`
      : "";
  return [dias, custo, cobrado, virada].filter(Boolean);
}

function comparacao(a: RaioXDoCheque): string {
  const partes: string[] = [];
  if (a.taxa?.origem === "sua_divida") partes.push(`Sua taxa: ${porcento(a.taxa.mensal_percentual)} ao mês.`);
  if (a.media_bcb?.referencia) {
    const [ano, mes] = a.media_bcb.referencia.split("-");
    partes.push(
      `Média do Banco Central (SGS 25463, ${mes}/${ano}): ${porcento(a.media_bcb.mensal_percentual)} ao mês.`,
    );
  }
  partes.push(`Teto do cheque especial: ${porcento(a.teto_mensal_percentual)} ao mês (Resolução CMN 4.765/2019).`);
  return partes.join(" ");
}

interface Props {
  temDivida: boolean;
  /** Muda quando uma dívida muda: a taxa usada na conta pode ter mudado. */
  versao: number;
}

/**
 * Raio-x do cheque especial: o saldo de cada dia sem o limite e quanto o vermelho custa. Só aparece para quem tem
 * essa dívida ou cobrança dela no extrato. O saldo informado não é guardado.
 */
export function RaioXDoChequeEspecial({ temDivida, versao }: Props) {
  const [pedido, setPedido] = useState<PedidoDoCheque>({ meses: 12 });
  const buscar = useCallback((sinal: AbortSignal) => analisarChequeEspecial(pedido, sinal), [pedido]);
  const { carga, recarregar, tentarDeNovo } = useCarregar(buscar);
  const [trocandoSaldo, setTrocandoSaldo] = useState(false);
  const { Cartao, Segmento, Botao } = usePandora();

  const vista = useRef(versao);
  useEffect(() => {
    if (vista.current === versao) return;
    vista.current = versao;
    recarregar();
  }, [versao, recarregar]);

  if (carga.tipo === "carregando") return null;
  if (carga.tipo === "erro") {
    // Quem não pediu nada nem tem a dívida não precisa saber que o raio-x falhou.
    const pediu = pedido.conta_id !== undefined || pedido.saldo_centavos !== undefined;
    if (!temDivida && !pediu) return null;
    return (
      <Falha
        erro={carga.erro}
        titulo="Não consegui fazer o raio-x do cheque especial"
        onTentar={() => {
          // Um pedido que não dá certo (conta com pouco extrato) volta para a conta inicial.
          setPedido({ meses: 12 });
          tentarDeNovo();
        }}
      />
    );
  }
  const { contas, conta_id, analise, saldo_do_perfil } = carga.dados;
  if (!temDivida && !contas.some((c) => c.cobrancas_do_cheque > 0)) return null;

  const periodo = Object.keys(PERIODOS).find((nome) => PERIODOS[nome] === pedido.meses) ?? "12 meses";
  // Enquanto a conta escolhida não chega, os números na tela são de outra.
  const atrasada = pedido.conta_id !== undefined && pedido.conta_id !== conta_id;

  return (
    <Cartao sobre="Cheque especial" titulo="Raio-x do cheque especial">
      {contas.length > 1 ? (
        <Selecao
          rotulo="Conta"
          value={pedido.conta_id ?? conta_id}
          onChange={(e) => {
            // O saldo informado é de uma conta: ao trocar, ele não vale mais.
            setPedido({ meses: pedido.meses, conta_id: e.target.value });
            setTrocandoSaldo(false);
          }}
        >
          {contas.map((c) => (
            <option key={c.conta_id} value={c.conta_id}>
              {c.nome}
            </option>
          ))}
        </Selecao>
      ) : null}

      {atrasada ? <p role="status">Calculando…</p> : null}

      {!atrasada && (!analise || trocandoSaldo) ? (
        <FormularioDoSaldo
          onInformado={(saldo_centavos) => {
            setPedido({ ...pedido, conta_id, saldo_centavos });
            setTrocandoSaldo(false);
          }}
        />
      ) : null}

      {!atrasada && analise ? (
        <>
          <Segmento
            rotulo="Período do raio-x"
            opcoes={Object.keys(PERIODOS)}
            valor={periodo}
            onChange={(nome) => setPedido({ ...pedido, meses: PERIODOS[nome] })}
          />
          <Resultado analise={analise} />
          {saldo_do_perfil ? <p className="pd-apoio">Usei o saldo que está no seu perfil.</p> : null}
          {trocandoSaldo ? null : (
            <Botao variante="fantasma" onClick={() => setTrocandoSaldo(true)}>
              Mudar o saldo informado
            </Botao>
          )}
        </>
      ) : null}
    </Cartao>
  );
}

function FormularioDoSaldo({ onInformado }: { onInformado: (centavos: number) => void }) {
  const [situacao, setSituacao] = useState("vermelho");
  const [valor, setValor] = useState("");
  const [erro, setErro] = useState<string | null>(null);

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    const centavos = centavosDeTexto(valor);
    if (centavos === null || centavos < 0) {
      setErro("Informe o valor sem sinal. Exemplo: 2600,00.");
      return;
    }
    setErro(null);
    onInformado(situacao === "vermelho" ? -centavos : centavos);
  }

  return (
    <form className="app-formulario" onSubmit={enviar} noValidate>
      <p>Para refazer o saldo de cada dia, preciso saber quanto a conta tem hoje, sem somar o limite.</p>
      <Selecao rotulo="Hoje a conta está" value={situacao} onChange={(e) => setSituacao(e.target.value)}>
        <option value="vermelho">No vermelho, usando o limite</option>
        <option value="azul">No azul</option>
      </Selecao>
      <Campo
        rotulo={situacao === "vermelho" ? "Quanto do limite está usado (R$)" : "Quanto há na conta (R$)"}
        inputMode="decimal"
        value={valor}
        onChange={(e) => setValor(e.target.value)}
      />
      <Erro>{erro}</Erro>
      <BotaoEnviar>Ver o saldo dia a dia</BotaoEnviar>
    </form>
  );
}

function Resultado({ analise: a }: { analise: RaioXDoCheque }) {
  const { SeloCalculado, BlocoCalculado } = usePandora();
  const frases = frasesDoCheque(a);
  return (
    <>
      <div role="status">
        {frases.map((f, i) => (
          <p key={f}>{i < 2 ? <strong>{f}</strong> : f}</p>
        ))}
      </div>
      <Ouvir texto={frases.join(" ")} />
      <p className="pd-apoio">{comparacao(a)}</p>
      {a.acima_do_teto ? (
        <p role="alert">
          <strong>A taxa usada passa do teto. Confira o contrato e peça a revisão ao banco.</strong>
        </p>
      ) : null}
      <GraficoDoSaldo key={`${a.desde}${a.ate}`} dias={a.dias} />
      <details className="app-detalhes">
        <summary>Mês a mês</summary>
        <table className="app-tabela">
          <thead>
            <tr>
              <th scope="col">Mês</th>
              <th scope="col">Dias no vermelho</th>
              <th scope="col">Pior saldo</th>
              <th scope="col">Juros</th>
            </tr>
          </thead>
          <tbody>
            {[...a.meses].reverse().map((m) => (
              <tr key={m.mes}>
                <th scope="row">
                  {m.mes.slice(5)}/{m.mes.slice(0, 4)}
                  {m.completo ? "" : " *"}
                </th>
                <td className="pd-num">
                  {m.dias_no_vermelho} de {m.dias}
                </td>
                <td className="pd-num">{reais(m.pior_saldo_centavos)}</td>
                <td className="pd-num">{m.juros_centavos == null ? "sem taxa" : reais(m.juros_centavos)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {a.meses.some((m) => !m.completo) ? <p className="pd-apoio">* O extrato não cobre o mês inteiro.</p> : null}
      </details>
      {a.observacoes.map((o) => (
        <p key={o} className="pd-apoio">
          {o}
        </p>
      ))}
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={a.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </>
  );
}
