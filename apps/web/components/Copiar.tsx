"use client";

import { useState } from "react";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Copia um texto pronto e diz o que aconteceu. */
export function Copiar({ texto, rotulo }: { texto: string; rotulo: string }) {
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
