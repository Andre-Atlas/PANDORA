"use client";

import { useCallback, useState } from "react";
import { Carregando, Falha } from "@/components/Estados";
import { SepararValor } from "@/components/SepararValor";
import { useCarregar } from "@/components/useCarregar";
import { obterPrevisao } from "@/lib/api/cliente";
import type { Horizonte, Previsao } from "@/lib/api/tipos";
import { dataCurta, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const HORIZONTES: Record<string, Horizonte> = { "30 dias": 30, "60 dias": 60, "90 dias": 90 };

/** Previsão de caixa (RF13). Os saldos, a faixa e o risco vêm do modelo da API. */
export function PrevisaoDeCaixa({ versao = 0 }: { versao?: number }) {
  const { Cartao, Segmento } = usePandora();
  const [horizonte, setHorizonte] = useState<Horizonte>(30);

  return (
    <Cartao titulo="Previsão de caixa">
      <Segmento
        rotulo="Horizonte da previsão"
        opcoes={Object.keys(HORIZONTES)}
        valor={`${horizonte} dias`}
        onChange={(nome) => setHorizonte(HORIZONTES[nome])}
      />
      <Pontos key={`${horizonte}-${versao}`} horizonte={horizonte} />
    </Cartao>
  );
}

function Pontos({ horizonte }: { horizonte: Horizonte }) {
  const buscar = useCallback((sinal: AbortSignal) => obterPrevisao(horizonte, sinal), [horizonte]);
  const { carga, tentarDeNovo } = useCarregar(buscar);
  if (carga.tipo === "carregando") return <Carregando texto="Calculando a previsão…" />;
  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Previsão" onTentar={tentarDeNovo} />;
  return <Resultado previsao={carga.dados} />;
}

function Furo({ furo }: { furo: NonNullable<Previsao["furo"]> }) {
  const dias = furo.dias_de_antecedencia;
  return (
    <>
      <p>
        Falta cerca de <strong>{reais(furo.falta_centavos)}</strong> em {dataCurta(furo.data)}
        {dias > 0 ? `, daqui a ${dias} ${dias === 1 ? "dia" : "dias"}` : ""}.
      </p>
      {furo.causas.length > 0 ? (
        <ul className="pd-lista">
          {furo.causas.map((c) => (
            <li key={`${c.descricao}-${c.data}`}>
              <span className="pd-lista-texto">
                {c.descricao}
                <span className="pd-apoio app-linha-propria">vence por volta de {dataCurta(c.data)}</span>
              </span>
              <strong className="pd-num">{reais(c.valor_centavos)}</strong>
            </li>
          ))}
        </ul>
      ) : null}
      <SepararValor centavos={furo.falta_centavos} para={`furo de ${dataCurta(furo.data)}`} />
    </>
  );
}

function Resultado({ previsao }: { previsao: Previsao }) {
  const { Selo, SeloCalculado, BlocoCalculado } = usePandora();
  const furo = previsao.dia_do_furo;
  const faturas = previsao.faturas ?? [];
  // Um ponto a cada 30 dias, mais o último: são os marcos que a pessoa compara.
  const marcos = previsao.pontos.filter((_, i) => (i + 1) % 30 === 0 || i === previsao.pontos.length - 1);

  return (
    <>
      <div>
        {furo ? (
          <Selo tom="alerta">Atenção em {dataCurta(furo)}</Selo>
        ) : (
          <Selo tom="ok">Sem furo de caixa previsto</Selo>
        )}
      </div>
      {previsao.alerta_furo ? <p>{previsao.alerta_furo}</p> : null}
      {previsao.furo ? <Furo furo={previsao.furo} /> : null}
      <p className="pd-apoio">
        Chance estimada de o saldo ficar negativo: {Math.round(previsao.probabilidade_furo * 100)}%.
        {previsao.saldo_informado
          ? ""
          : " Sem o saldo de hoje, a previsão parte de zero: informe em “Minha conta”."}
      </p>
      <ul className="pd-lista">
        {marcos.map((p) => (
          <li key={p.data}>
            <span className="pd-lista-texto">
              Em {dataCurta(p.data)}
              <span className="pd-apoio app-linha-propria">
                entre {reais(p.faixa_inferior_centavos)} e {reais(p.faixa_superior_centavos)}
              </span>
            </span>
            <strong className="pd-num">{reais(p.saldo_previsto_centavos)}</strong>
          </li>
        ))}
      </ul>
      {previsao.recorrentes.length > 0 ? (
        <details className="app-detalhes">
          <summary>Lançamentos que se repetem ({previsao.recorrentes.length})</summary>
          <ul className="pd-lista">
            {previsao.recorrentes.map((r) => (
              <li key={`${r.descricao}-${r.valor_centavos}-${r.proximas[0]}`}>
                <span className="pd-lista-texto">
                  {r.descricao}
                  <span className="pd-apoio app-linha-propria">
                    {r.intervalo}
                    {r.proximas[0] ? ` · próximo em ${dataCurta(r.proximas[0])}` : ""}
                  </span>
                </span>
                <strong className="pd-num">{reais(r.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {faturas.length > 0 ? (
        <details className="app-detalhes">
          <summary>Faturas de cartão na previsão ({faturas.length})</summary>
          <ul className="pd-lista">
            {faturas.map((f) => (
              <li key={`${f.cartao_id}-${f.vencimento}`}>
                <span className="pd-lista-texto">
                  {f.apelido}
                  <span className="pd-apoio app-linha-propria">
                    fecha em {dataCurta(f.fechamento)} · vence em {dataCurta(f.vencimento)}
                    {f.estimado_centavos > 0 ? ` · ${reais(f.estimado_centavos)} estimados até o fechamento` : ""}
                  </span>
                </span>
                <strong className="pd-num">{reais(f.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {previsao.observacoes.map((o) => (
        <p key={o} className="pd-apoio">
          {o}
        </p>
      ))}
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={previsao.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </>
  );
}
