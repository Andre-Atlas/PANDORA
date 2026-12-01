"use client";

import { Carregando, Falha } from "@/components/Estados";
import { useCarregar } from "@/components/useCarregar";
import { listarAtipicos, obterApostas } from "@/lib/api/cliente";
import { dataCurta, DIAS_DA_SEMANA, nomeDoMes, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** O retrato das apostas (RF04), calculado pela API a partir das transações da pessoa. */
export function RetratoDasApostas() {
  const { Cartao, SeloCalculado, BlocoCalculado } = usePandora();
  const { carga, tentarDeNovo } = useCarregar(obterApostas);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Apostas" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") {
    return (
      <Cartao titulo="Apostas">
        <Carregando texto="Olhando os seus lançamentos…" />
      </Cartao>
    );
  }

  const r = carga.dados;
  const periodo = `De ${dataCurta(r.desde)} a ${dataCurta(r.ate)}`;
  if (r.quantidade === 0) {
    return (
      <Cartao sobre={periodo} titulo="Nenhuma aposta encontrada">
        <p>Não achei lançamentos de apostas no que você enviou. Extratos de outros bancos podem mudar esse retrato.</p>
      </Cartao>
    );
  }

  const linhas: [string, string][] = [
    ["Enviado para apostas", reais(r.apostado_centavos)],
    ["Voltou em prêmios", reais(r.premios_centavos)],
    ["Lançamentos", String(r.quantidade)],
    ["Entre 23h e 6h", `${r.noturnas} (${reais(r.noturnas_centavos)})`],
    ["Logo depois de receber", `${r.apos_receber} (${reais(r.apos_receber_centavos)})`],
  ];
  if (r.percentual_da_renda != null) linhas.push(["Parte da renda", porcento(r.percentual_da_renda)]);
  if (r.dias_desde_a_ultima != null) linhas.push(["Dias desde a última", String(r.dias_desde_a_ultima)]);

  return (
    <Cartao sobre={periodo} titulo="Quanto saiu, descontados os prêmios">
      <p className="pd-valor-xl">{reais(r.perda_liquida_centavos)}</p>
      <SeloCalculado />
      <ul className="pd-lista">
        {linhas.map(([rotulo, valor]) => (
          <li key={rotulo}>
            <span className="pd-lista-texto">{rotulo}</span>
            <strong className="pd-num">{valor}</strong>
          </li>
        ))}
      </ul>
      {r.meses.length > 1 ? (
        <>
          <h3 className="app-subtitulo">Mês a mês</h3>
          <ul className="pd-lista">
            {r.meses.map((m) => (
              <li key={m.mes}>
                <span className="pd-lista-texto">{nomeDoMes(m.mes)}</span>
                <strong className="pd-num">{reais(m.perda_centavos)}</strong>
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {r.dias_da_semana.length > 0 ? (
        <>
          <h3 className="app-subtitulo">Dias da semana</h3>
          <p>
            O dia em que mais saiu: <strong>{DIAS_DA_SEMANA[r.dias_da_semana[0].dia]}</strong> (
            {porcento(r.dias_da_semana[0].percentual)} do total).
          </p>
          <ul className="pd-lista">
            {r.dias_da_semana.map((d) => (
              <li key={d.dia}>
                <span className="pd-lista-texto">
                  {DIAS_DA_SEMANA[d.dia]}
                  <span className="pd-apoio">
                    {" "}
                    · {d.quantidade} {d.quantidade === 1 ? "vez" : "vezes"}
                  </span>
                </span>
                <strong className="pd-num">{reais(d.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {r.depois_da_proibicao > 0 ? (
        <p>
          <strong>
            Desde a proibição (25/09/2026): {r.depois_da_proibicao}{" "}
            {r.depois_da_proibicao === 1 ? "envio" : "envios"}, {reais(r.depois_da_proibicao_centavos)}.
          </strong>
        </p>
      ) : null}
      {r.operadoras.length > 0 ? <p className="pd-apoio">Aparecem: {r.operadoras.join(", ")}.</p> : null}
      <p className="pd-apoio">{r.aviso_legal}</p>
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={r.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </Cartao>
  );
}

/** Lançamentos fora do padrão da pessoa (RF11). É um convite a conferir, não uma acusação. */
export function ForaDoPadrao() {
  const { Cartao } = usePandora();
  const { carga, tentarDeNovo } = useCarregar(listarAtipicos);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Fora do padrão" onTentar={tentarDeNovo} />;
  return (
    <Cartao titulo="Fora do seu padrão">
      {carga.tipo === "carregando" ? <Carregando texto="Comparando com os seus hábitos…" /> : null}
      {carga.tipo === "pronto" && carga.dados.length === 0 ? (
        <p>Nada fora do comum nos lançamentos recentes.</p>
      ) : null}
      {carga.tipo === "pronto" && carga.dados.length > 0 ? (
        <>
          <p className="pd-apoio">Vale conferir se foi você e se foi do jeito que queria.</p>
          <ul className="pd-lista">
            {carga.dados.map(({ transacao, motivos }) => (
              <li key={transacao.id}>
                <span className="pd-lista-texto">
                  {transacao.descricao_mascarada}
                  <span className="pd-apoio app-linha-propria">
                    {dataCurta(transacao.data_hora)} · {motivos.join("; ")}
                  </span>
                </span>
                <strong className="pd-num">{reais(transacao.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </Cartao>
  );
}
