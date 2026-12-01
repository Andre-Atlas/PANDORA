"use client";

import { useState } from "react";
import { Carregando, Falha } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useCarregar } from "@/components/useCarregar";
import { obterResumoSemanal } from "@/lib/api/cliente";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** A semana numa mensagem só. Só é buscada quando a pessoa abre, para gastar poucos dados. */
export function ResumoDaSemana() {
  const { Cartao } = usePandora();
  const [aberto, setAberto] = useState(false);
  return (
    <Cartao titulo="Sua semana">
      <details className="app-detalhes" onToggle={(e) => setAberto(e.currentTarget.open)}>
        <summary>Ver o resumo da semana</summary>
        {aberto ? <Mensagem /> : null}
      </details>
    </Cartao>
  );
}

function Mensagem() {
  const { carga, tentarDeNovo } = useCarregar(obterResumoSemanal);
  if (carga.tipo === "carregando") return <Carregando texto="Somando a semana…" />;
  if (carga.tipo === "erro")
    return <Falha erro={carga.erro} titulo="Não consegui fazer o resumo" onTentar={tentarDeNovo} />;
  return (
    <div role="status">
      <p>{carga.dados.texto}</p>
      <Ouvir texto={carga.dados.texto} />
    </div>
  );
}
