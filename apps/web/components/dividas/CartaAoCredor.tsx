"use client";

import { useCallback, useId, useState } from "react";
import { Copiar } from "@/components/Copiar";
import { Carregando, Falha } from "@/components/Estados";
import { useCarregar } from "@/components/useCarregar";
import { obterContraproposta } from "@/lib/api/cliente";
import type { Contraproposta, Divida } from "@/lib/api/tipos";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const CONSUMIDOR = "https://www.consumidor.gov.br/";

/**
 * A mensagem de contraproposta para um credor (RF17), com os valores do método Avalanche. A pessoa
 * completa os dados dela, copia e envia por onde quiser: nada daqui é guardado nem enviado.
 */
export function CartaAoCredor({ divida }: { divida: Divida }) {
  const [aberta, setAberta] = useState(false);
  return (
    <details className="app-detalhes" onToggle={(e) => setAberta(e.currentTarget.open)}>
      <summary>Escrever mensagem para {divida.credor}</summary>
      {aberta ? <Carregada dividaId={divida.id} credor={divida.credor} /> : null}
    </details>
  );
}

function Carregada({ dividaId, credor }: { dividaId: string; credor: string }) {
  const buscar = useCallback((sinal: AbortSignal) => obterContraproposta(dividaId, sinal), [dividaId]);
  const { carga, tentarDeNovo } = useCarregar(buscar);
  if (carga.tipo === "carregando") return <Carregando texto="Escrevendo a mensagem…" />;
  if (carga.tipo === "erro")
    return <Falha erro={carga.erro} titulo="Não consegui escrever a mensagem" onTentar={tentarDeNovo} />;
  return <Mensagem carta={carga.dados} credor={credor} />;
}

function Mensagem({ carta, credor }: { carta: Contraproposta; credor: string }) {
  const { SeloCalculado, BlocoCalculado } = usePandora();
  const [texto, setTexto] = useState(carta.texto);
  const campo = useId();
  return (
    <div className="app-formulario">
      <label className="app-rotulo" htmlFor={campo}>
        Mensagem para {credor}
      </label>
      <textarea
        id={campo}
        className="app-campo app-carta"
        rows={16}
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
      />
      <p className="pd-apoio">Complete o que está entre colchetes. O que você escrever aqui não é guardado.</p>
      <Copiar texto={texto} rotulo="Copiar mensagem" />
      <ul className="pd-apoio">
        {carta.observacoes.map((o) => (
          <li key={o}>{o}</li>
        ))}
      </ul>
      <p>
        <a href={CONSUMIDOR} target="_blank" rel="noreferrer">
          Abrir o consumidor.gov.br
        </a>
      </p>
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={carta.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </div>
  );
}
