"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CabecalhoMitoVoltar } from "@/components/Controlados";
import { voltarParaPaiOuHistorico } from "@/lib/navegacao";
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
  const { Segmento } = usePandora();
  const router = useRouter();
  const [aba, setAba] = useState(ABAS[0]);

  return (
    <>
      <CabecalhoMitoVoltar titulo="Cuidar de alguém" onVoltar={() => voltarParaPaiOuHistorico(router, "/inicio")}>
        <p className="pd-mito-sub">O custo, o que se mostra e a quem.</p>
      </CabecalhoMitoVoltar>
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
