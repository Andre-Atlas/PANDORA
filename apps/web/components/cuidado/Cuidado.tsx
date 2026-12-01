"use client";

import Link from "next/link";
import { useState } from "react";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { Custos } from "./Custos";
import { QuemCuidaDeMim } from "./QuemCuidaDeMim";
import { QuemEuCuido } from "./QuemEuCuido";

const ABAS = ["Custos", "Quem cuida de mim", "Quem eu cuido"];

/**
 * Cuidar de uma pessoa idosa (RF16, persona 10). Três lados da mesma situação: quem paga o cuidado, quem é
 * cuidada e escolhe o que mostrar, e quem cuida e vê só o que foi mostrado. Nada se move em nome de ninguém.
 */
export function Cuidado() {
  const { CabecalhoMito, Segmento } = usePandora();
  const [aba, setAba] = useState(ABAS[0]);

  return (
    <>
      <CabecalhoMito titulo="Cuidar de alguém" subtitulo="O custo, o que se mostra e a quem." />
      <div className="pd-corpo">
        <Segmento rotulo="Lado" opcoes={ABAS} valor={aba} onChange={setAba} />
        {/* As três ficam montadas: trocar de aba não apaga o que foi digitado. */}
        <div hidden={aba !== ABAS[0]} className="app-painel">
          <Custos />
        </div>
        <div hidden={aba !== ABAS[1]} className="app-painel">
          <QuemCuidaDeMim />
        </div>
        <div hidden={aba !== ABAS[2]} className="app-painel">
          <QuemEuCuido />
        </div>
        <Link href="/inicio" className="pd-botao pd-botao-fantasma">
          Voltar ao Início
        </Link>
      </div>
    </>
  );
}
