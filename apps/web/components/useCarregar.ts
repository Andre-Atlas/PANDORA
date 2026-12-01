"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ErroApi } from "@/lib/api/cliente";

export type Carga<T> = { tipo: "carregando" } | { tipo: "erro"; erro: ErroApi } | { tipo: "pronto"; dados: T };

export const comoErroApi = (erro: unknown) =>
  erro instanceof ErroApi ? erro : new ErroApi("Algo deu errado. Tente de novo.", null);

/**
 * Busca dados ao montar a tela e quando `recarregar` é chamado. `buscar` precisa
 * ser estável: uma função de módulo ou um `useCallback`.
 *
 * `recarregar` mantém o que está na tela até os dados novos chegarem;
 * `tentarDeNovo` volta ao estado de carregando.
 */
export function useCarregar<T>(buscar: (sinal: AbortSignal) => Promise<T>) {
  const [carga, setCarga] = useState<Carga<T>>({ tipo: "carregando" });
  const [versao, setVersao] = useState(0);

  useEffect(() => {
    const controle = new AbortController();
    buscar(controle.signal).then(
      (dados) => {
        if (!controle.signal.aborted) setCarga({ tipo: "pronto", dados });
      },
      (erro: unknown) => {
        if (!controle.signal.aborted) setCarga({ tipo: "erro", erro: comoErroApi(erro) });
      },
    );
    return () => controle.abort();
  }, [buscar, versao]);

  const recarregar = useCallback(() => setVersao((n) => n + 1), []);
  const tentarDeNovo = useCallback(() => {
    setCarga({ tipo: "carregando" });
    setVersao((n) => n + 1);
  }, []);

  return { carga, recarregar, tentarDeNovo };
}

/** Uma ação que grava algo: ignora o segundo toque enquanto roda e guarda a mensagem de erro. */
export function useAcao() {
  const emCurso = useRef(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const executar = useCallback(async (acao: () => Promise<unknown>) => {
    if (emCurso.current) return false;
    emCurso.current = true;
    setEnviando(true);
    setErro(null);
    try {
      await acao();
      return true;
    } catch (falha) {
      setErro(comoErroApi(falha).message);
      return false;
    } finally {
      emCurso.current = false;
      setEnviando(false);
    }
  }, []);

  return { enviando, erro, setErro, executar };
}
