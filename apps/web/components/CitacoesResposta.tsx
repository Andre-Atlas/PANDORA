"use client";

import type { ReactNode } from "react";
import {
  dataCurta,
  linkSeguro,
  resumoDoTrecho,
  rotuloDoLink,
  rotuloNorma,
  seloConsultaWeb,
  semAvisoRepetido,
} from "@/lib/api/citacoes";
import type { Citacao } from "@/lib/api/tipos";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function idDaFonte(base: string, n: number): string {
  return `${base}-fonte-${n}`;
}

/** Troca cada `[n]` por um link para o cartão da fonte. Marcador sem fonte correspondente some. */
function marcar(paragrafo: string, validas: Set<number>, base: string): ReactNode[] {
  return paragrafo.split(/(\[\d+\])/g).map((parte, i) => {
    const m = /^\[(\d+)\]$/.exec(parte);
    if (!m) return parte;
    const n = Number(m[1]);
    return validas.has(n) ? (
      <a key={i} className="app-ref" href={`#${idDaFonte(base, n)}`} aria-label={`Ver a fonte ${n}`}>
        [{n}]
      </a>
    ) : null;
  });
}

interface TextoProps {
  texto: string;
  citacoes: Citacao[];
  /** Prefixo único da mensagem, para os links não colidirem entre respostas. */
  base: string;
  /** Use quando os cartões de `citacoes` aparecem junto: o aviso de vigência fica só neles ("Atenção"). */
  semAvisoRepetido?: boolean;
}

export function TextoComCitacoes({ texto, citacoes, base, semAvisoRepetido: tirarAviso }: TextoProps) {
  const validas = new Set(citacoes.map((c) => c.n));
  return (
    <>
      {(tirarAviso ? semAvisoRepetido(texto, citacoes) : texto)
        .split(/\n{2,}/)
        .filter((p) => p.trim())
        .map((paragrafo, i) => (
          <p key={i} className="app-texto-resposta">
            {marcar(paragrafo.trim(), validas, base)}
          </p>
        ))}
    </>
  );
}

interface CartoesProps {
  citacoes: Citacao[];
  base: string;
}

/**
 * Uma fonte oficial por cartão: norma, artigo, trecho e link. O aviso de vigência vai junto.
 * Página consultada agora na web (ainda sem curadoria) ganha um selo com ícone e texto, nunca só cor.
 */
export function CartoesDeFonte({ citacoes, base }: CartoesProps) {
  const { CitacaoCartao, Selo } = usePandora();
  return (
    <>
      {citacoes.map((c) => {
        const dataColeta = c.origem !== "web" ? dataCurta(c.data_coleta) : "";
        return (
          <div key={c.n} id={idDaFonte(base, c.n)} className="app-fonte">
            <CitacaoCartao norma={rotuloNorma(c)} href={linkSeguro(c.link)} rotuloLink={rotuloDoLink(c.link)}>
              {c.origem === "web" ? (
                <span className="app-selo-web">
                  <Selo tom="alerta" icone="relogio">
                    {seloConsultaWeb(c)}
                  </Selo>
                </span>
              ) : null}
              <span className="app-trecho">“{resumoDoTrecho(c.trecho)}”</span>
              {dataColeta ? (
                <>
                  <span className="app-data-fonte">
                    Coletado em <time dateTime={c.data_coleta ?? undefined}>{dataColeta}</time>
                  </span>
                  {c.ressalva ? <span className="pd-oculto">. </span> : null}
                </>
              ) : null}
              {c.ressalva ? (
                <span className="app-ressalva">
                  <strong>Atenção:</strong> {c.ressalva}
                </span>
              ) : null}
            </CitacaoCartao>
          </div>
        );
      })}
    </>
  );
}
