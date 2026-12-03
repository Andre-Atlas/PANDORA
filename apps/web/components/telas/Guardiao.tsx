"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LinkApoio } from "@/components/crise/LinkApoio";
import { ForaDoPadrao, RetratoDasApostas } from "@/components/guardiao/Apostas";
import { ComprasDaSemana, Esperas } from "@/components/guardiao/Compras";
import { DiarioDeHumor } from "@/components/guardiao/Diario";
import { LinkGuiaAutoexclusao } from "@/components/guardiao/LinkGuiaAutoexclusao";
import { LinkConferirLoja } from "@/components/guardiao/LinkConferirLoja";
import { LinkProtegerConta } from "@/components/guardiao/LinkProtegerConta";
import { Travas } from "@/components/guardiao/Travas";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export const ROTA_VERIFICACAO = "/guardiao/verificacao";

const ABAS = ["Golpes", "Apostas", "Compras", "Diário"];

const PASSOS_MED = [
  ["Acione o MED no seu banco", "Quanto antes, melhor."],
  ["Tenha os dados à mão", "ID da transação, data, hora e valor."],
  ["Registre a ocorrência", "Boletim e registro no Banco Central."],
] as const;

/**
 * Telas 6a e 6b da galeria. Na aba Golpes, a conferência de documentos e o
 * roteiro do MED; na aba Apostas, os números da pessoa, as travas, o guia de
 * autoexclusão (MP nº 1.394/2026) e o apoio; na aba Compras, a Regra das 48
 * Horas, a espera de 24 horas antes de crédito novo, o resumo da semana e o
 * que saiu do padrão; na aba Diário, como a pessoa se sentiu (RF15).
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
        {aba === "Golpes" ? <Golpes /> : null}
        {aba === "Apostas" ? <Apostas /> : null}
        {aba === "Compras" ? <Compras /> : null}
        {aba === "Diário" ? <DiarioDeHumor /> : null}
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

      <div className="app-largura-toda">
        <LinkConferirLoja />
      </div>

      <div className="app-largura-toda">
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
      </div>
    </>
  );
}

function Compras() {
  return (
    <>
      <div className="app-largura-toda">
        <Esperas />
      </div>
      <ComprasDaSemana />
      <ForaDoPadrao />
    </>
  );
}

function Apostas() {
  return (
    <>
      <RetratoDasApostas />
      <Travas />
      <div className="app-links-grade">
        <LinkGuiaAutoexclusao />
        <LinkProtegerConta />
        <LinkApoio />
      </div>
    </>
  );
}
