"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { obterDadosDaTransicao } from "@/lib/api/cliente";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { Decisoes } from "./Decisoes";
import { Folego } from "./Folego";
import { Rescisao } from "./Rescisao";
import { completar, SITUACAO_VAZIA, textoDeReais, type Situacao } from "./situacao";

const ABAS = ["Rescisão", "Fôlego", "Decisões"];

/**
 * Para quem saiu do emprego: conferir o que foi pago, ver quanto o dinheiro dura e comparar o que fazer
 * com ele (RF08, RF13, RF14). Todas as contas são da API.
 */
export function Transicao() {
  const { CabecalhoMito, Segmento } = usePandora();
  const [aba, setAba] = useState(ABAS[0]);
  const [situacao, setSituacao] = useState<Situacao>(SITUACAO_VAZIA);

  useEffect(() => {
    const cancelar = new AbortController();
    // Sem extrato, perfil ou autorização, os campos ficam em branco para a pessoa preencher.
    obterDadosDaTransicao(cancelar.signal).then(
      (dados) => setSituacao((atual) => completar(atual, dados)),
      () => undefined,
    );
    return () => cancelar.abort();
  }, []);

  return (
    <>
      <CabecalhoMito titulo="Saí do emprego" subtitulo="Primeiro entender, depois decidir." />
      <div className="pd-corpo">
        <Segmento rotulo="Etapa" opcoes={ABAS} valor={aba} onChange={setAba} />
        {/* As três ficam montadas: trocar de aba não apaga o que foi digitado. */}
        <div hidden={aba !== "Rescisão"} className="app-painel">
          <Rescisao
            onUsarNoFolego={(caixa, saida) => {
              setSituacao((atual) => ({
                ...atual,
                caixa: atual.caixa || (caixa ? textoDeReais(caixa) : ""),
                saida: saida || atual.saida,
              }));
              setAba("Fôlego");
            }}
          />
        </div>
        <div hidden={aba !== "Fôlego"} className="app-painel">
          <Folego situacao={situacao} onSituacao={setSituacao} />
        </div>
        <div hidden={aba !== "Decisões"} className="app-painel">
          <Decisoes situacao={situacao} onSituacao={setSituacao} />
        </div>
        <Link href="/inicio" className="pd-botao pd-botao-fantasma">
          Voltar ao Início
        </Link>
      </div>
    </>
  );
}
