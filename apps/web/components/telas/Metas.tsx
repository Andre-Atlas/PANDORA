"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { CabecalhoMitoVoltar } from "@/components/Controlados";
import { voltarParaPaiOuHistorico } from "@/lib/navegacao";
import { MeusCartoes } from "@/components/metas/MeusCartoes";
import { MinhasMetas } from "@/components/metas/MinhasMetas";
import { PainelDoCasal } from "@/components/metas/PainelDoCasal";
import { PerfilDeInvestidor } from "@/components/metas/PerfilDeInvestidor";
import { PisoDeRenda } from "@/components/metas/PisoDeRenda";
import { PrevisaoDeCaixa } from "@/components/metas/PrevisaoDeCaixa";
import { Reserva } from "@/components/metas/Reserva";
import { Simulacao } from "@/components/metas/Simulacao";

/** Tela 7 da galeria: reserva, previsão, metas e simulador. Abre a partir do Início. */
export function Metas() {
  const router = useRouter();
  const [guardado, setGuardado] = useState<string | null>(null);
  const [versaoDosCartoes, setVersaoDosCartoes] = useState(0);

  return (
    <>
      <CabecalhoMitoVoltar titulo="Metas e previsão" onVoltar={() => voltarParaPaiOuHistorico(router, "/inicio")}>
        {guardado ? (
          <>
            <p className="pd-mito-sub" style={{ fontWeight: 700 }}>
              Sua reserva hoje
            </p>
            <p className="pd-valor-xl">{guardado}</p>
          </>
        ) : (
          <p className="pd-mito-sub">Um passo de cada vez, começando pelo primeiro degrau.</p>
        )}
      </CabecalhoMitoVoltar>

      <div className="pd-corpo">
        <Reserva onGuardado={setGuardado} />
        <PrevisaoDeCaixa versao={versaoDosCartoes} />
        <MeusCartoes onMudou={() => setVersaoDosCartoes((v) => v + 1)} />
        <PisoDeRenda />
        <MinhasMetas />
        <PainelDoCasal />
        <Simulacao />
        <PerfilDeInvestidor />
      </div>
    </>
  );
}
