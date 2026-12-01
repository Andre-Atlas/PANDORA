"use client";

import { useCallback, useEffect, useRef } from "react";
import { prepararResposta } from "@/lib/api/cliente";
import { lerToken } from "@/lib/conta/sessao";

/** Pausa na digitação que dispara o adiantamento. */
export const PAUSA_MS = 600;
/** Intervalo mínimo entre dois adiantamentos: a API aceita até 60 por minuto. */
export const INTERVALO_MS = 2_000;
/** Menos que isso ainda não diz sobre o que é a pergunta. */
export const MINIMO_DE_LETRAS = 12;

/**
 * Enquanto a pessoa digita, avisa o servidor para já procurar as fontes. A
 * resposta só é pedida no envio; aqui nada volta para a tela, e uma falha não
 * muda o que a pessoa vê.
 */
export function usePreparo() {
  const espera = useRef<ReturnType<typeof setTimeout>>(undefined);
  const ultimo = useRef({ texto: "", quando: 0 });

  useEffect(() => () => clearTimeout(espera.current), []);

  return useCallback((digitado: string) => {
    clearTimeout(espera.current);
    const texto = digitado.trim();
    if (texto.length < MINIMO_DE_LETRAS || texto === ultimo.current.texto || !lerToken()) return;
    const falta = ultimo.current.quando + INTERVALO_MS - Date.now();
    espera.current = setTimeout(
      () => {
        ultimo.current = { texto, quando: Date.now() };
        prepararResposta(texto).catch(() => {});
      },
      Math.max(PAUSA_MS, falta),
    );
  }, []);
}
