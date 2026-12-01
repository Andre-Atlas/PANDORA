"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/**
 * Só vozes que falam no próprio aparelho: as remotas de alguns navegadores enviam o texto para fora, e
 * aqui o texto traz valores e dados da pessoa.
 */
function vozLocal(): SpeechSynthesisVoice | null {
  if (typeof window === "undefined" || !window.speechSynthesis) return null;
  const vozes = window.speechSynthesis.getVoices().filter((v) => v.localService && v.lang.toLowerCase().startsWith("pt"));
  return vozes.find((v) => v.lang.toLowerCase().replace("_", "-") === "pt-br") ?? vozes[0] ?? null;
}

function assinar(mudou: () => void) {
  const sintese = typeof window === "undefined" ? undefined : window.speechSynthesis;
  // A lista de vozes chega depois da página em vários navegadores.
  sintese?.addEventListener?.("voiceschanged", mudou);
  return () => sintese?.removeEventListener?.("voiceschanged", mudou);
}

/** Botão que lê um texto em voz alta. Não aparece quando o aparelho não tem voz em português. */
export function Ouvir({ texto, rotulo = "Ouvir" }: { texto: string; rotulo?: string }) {
  const { Botao } = usePandora();
  const temVoz = useSyncExternalStore(
    assinar,
    () => vozLocal() !== null,
    () => false,
  );
  const [falando, setFalando] = useState(false);

  // Sair da tela cala a leitura.
  useEffect(() => () => window.speechSynthesis?.cancel(), []);

  if (!temVoz) return null;

  function alternar() {
    const sintese = window.speechSynthesis;
    sintese.cancel();
    if (falando) {
      setFalando(false);
      return;
    }
    const fala = new SpeechSynthesisUtterance(texto);
    fala.voice = vozLocal();
    fala.lang = "pt-BR";
    fala.onend = fala.onerror = () => setFalando(false);
    setFalando(true);
    sintese.speak(fala);
  }

  return (
    <Botao variante="secundario" onClick={alternar}>
      {falando ? "Parar de ouvir" : rotulo}
    </Botao>
  );
}
