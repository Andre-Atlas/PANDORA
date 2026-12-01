"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LinkApoio } from "@/components/crise/LinkApoio";
import { ForaDoPadrao, RetratoDasApostas } from "@/components/guardiao/Apostas";
import { LinkGuiaAutoexclusao } from "@/components/guardiao/LinkGuiaAutoexclusao";
import { Travas } from "@/components/guardiao/Travas";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export const ROTA_VERIFICACAO = "/guardiao/verificacao";

const ABAS = ["Golpes", "Apostas"];

const PASSOS_MED = [
  ["Acione o MED no seu banco", "Quanto antes, melhor."],
  ["Tenha os dados à mão", "ID da transação, data, hora e valor."],
  ["Registre a ocorrência", "Boletim e registro no Banco Central."],
] as const;

/**
 * Telas 6a e 6b da galeria. Na aba Golpes, a conferência de documentos e o
 * roteiro do MED; na aba Apostas, os números da pessoa, as travas, o guia de
 * autoexclusão (MP nº 1.394/2026) e o apoio.
 */
export function Guardiao() {
  const { CabecalhoMito, Segmento } = usePandora();
  const [aba, setAba] = useState(ABAS[0]);

  return (
    <>
      <CabecalhoMito titulo="Guardião">
        <p className="pd-mito-sub">Confere antes de você decidir.</p>
      </CabecalhoMito>
      <div className="pd-corpo">
        <Segmento rotulo="Área do Guardião" opcoes={ABAS} valor={aba} onChange={setAba} />
        {aba === "Golpes" ? <Golpes /> : <Apostas />}
      </div>
    </>
  );
}

function Golpes() {
  const { Botao, Cartao, Selo } = usePandora();
  const router = useRouter();

  useEffect(() => {
    router.prefetch(ROTA_VERIFICACAO);
  }, [router]);

  return (
    <>
      <Botao bloco icone="camera" onClick={() => router.push(ROTA_VERIFICACAO)}>
        Verificar boleto, Pix ou print
      </Botao>

      <Cartao titulo="Já fez o Pix?">
        <p>Dá para pedir a devolução pelo MED em até 80 dias.</p>
        <ol className="pd-lista">
          {PASSOS_MED.map(([titulo, texto], i) => (
            <li key={titulo}>
              <span className="pd-divida-ordem app-ordem-pequena">{i + 1}</span>
              <span className="pd-lista-texto">
                <strong>{titulo}</strong>
                <br />
                <span className="pd-apoio">{texto}</span>
              </span>
            </li>
          ))}
        </ol>
        <div>
          <Selo tom="fonte">Res. BCB 147/2021</Selo>
        </div>
      </Cartao>
    </>
  );
}

function Apostas() {
  return (
    <>
      <RetratoDasApostas />
      <Travas />
      <ForaDoPadrao />
      <LinkGuiaAutoexclusao />
      <LinkApoio />
    </>
  );
}
