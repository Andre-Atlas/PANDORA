"use client";

import { useState } from "react";
import { Carregando, Falha } from "@/components/Estados";
import { useCarregar } from "@/components/useCarregar";
import { obterDadosDoMed } from "@/lib/api/cliente";
import type { PixParaContestar } from "@/lib/api/tipos";
import { dataCurta, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/**
 * Os dados que o banco pede para a devolução de um Pix (MED, RF08), prontos para copiar. O PANDORA
 * não envia o pedido. Só busca os lançamentos quando a pessoa abre.
 */
export function DadosDoMed({ idFimAFim }: { idFimAFim?: string | null }) {
  const [aberto, setAberto] = useState(false);
  return (
    <details className="app-detalhes" onToggle={(e) => setAberto(e.currentTarget.open)}>
      <summary>Dados do Pix para pedir a devolução</summary>
      {aberto ? (
        <div className="app-med">
          <p>
            Copie e cole no pedido de devolução, no aplicativo do seu banco. Guarde o comprovante e as mensagens e
            registre um boletim de ocorrência. O PANDORA não envia o pedido.
          </p>
          {idFimAFim ? (
            <div>
              <p>
                Identificador lido no comprovante: <span className="app-codigo">{idFimAFim}</span>
              </p>
              <Copiar texto={idFimAFim} rotulo="Copiar identificador" />
            </div>
          ) : null}
          <PixNoPrazo />
        </div>
      ) : null}
    </details>
  );
}

const descrever = (p: PixParaContestar) =>
  `Pix de ${reais(p.valor_centavos)} em ${dataCurta(p.data)}${p.hora ? ` às ${p.hora.slice(0, 5)}` : ""}, ` +
  `para ${p.destino}`;

function PixNoPrazo() {
  const { carga, tentarDeNovo } = useCarregar(obterDadosDoMed);
  if (carga.tipo === "carregando") return <Carregando texto="Procurando nos seus extratos…" />;
  if (carga.tipo === "erro")
    return <Falha erro={carga.erro} titulo="Não consegui listar os Pix" onTentar={tentarDeNovo} />;
  const { pix, prazo_dias } = carga.dados;
  if (pix.length === 0)
    return (
      <p>
        Não achei Pix enviado nos últimos {prazo_dias} dias nos seus extratos. Os dados estão no comprovante, no
        aplicativo do banco.
      </p>
    );
  return (
    <>
      <p className="pd-apoio">Pix enviados nos últimos {prazo_dias} dias. Escolha o do golpe.</p>
      <ul className="pd-lista" aria-label="Pix enviados no prazo">
        {pix.map((p) => (
          <li key={p.transacao_id} className="app-conexao">
            <span className="pd-lista-texto">
              {descrever(p)}
              <span className="pd-apoio app-linha-propria">Pedir até {dataCurta(p.pedir_ate)}</span>
            </span>
            <Copiar texto={descrever(p)} rotulo="Copiar" />
          </li>
        ))}
      </ul>
    </>
  );
}

function Copiar({ texto, rotulo }: { texto: string; rotulo: string }) {
  const { Botao } = usePandora();
  const [aviso, setAviso] = useState<string | null>(null);
  async function copiar() {
    try {
      await navigator.clipboard.writeText(texto);
      setAviso("Copiado.");
    } catch {
      setAviso("Não consegui copiar. Selecione o texto e copie à mão.");
    }
  }
  return (
    <div className="app-acoes">
      <Botao variante="secundario" onClick={() => void copiar()}>
        {rotulo}
      </Botao>
      <span role="status">{aviso}</span>
    </div>
  );
}
