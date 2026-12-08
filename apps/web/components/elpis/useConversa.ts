"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useCrise } from "@/components/crise/CriseProvider";
import { comoErroApi } from "@/components/useCarregar";
import { ErroApi, perguntarComArquivo, perguntarElpisEmFluxo } from "@/lib/api/cliente";
import type { RespostaChat } from "@/lib/api/tipos";

/** O que a pessoa mandou: texto, arquivo (com ou sem texto) ou a pergunta falada. */
export interface Pedido {
  texto?: string;
  arquivo?: File;
  /** A gravação que acompanha a foto ou o PDF de `arquivo`. */
  audio?: File;
  /** Pergunta gravada no modo voz: a resposta também vem em áudio. */
  voz?: boolean;
}

export type Mensagem =
  | { id: number; autor: "voce"; pedido: Pedido }
  /** `rascunho`: o texto que a Elpis já escreveu, antes da conferência final das fontes. */
  | { id: number; autor: "elpis"; estado: "enviando"; rascunho?: string }
  | { id: number; autor: "elpis"; estado: "erro"; erro: string; status: number | null; pedido: Pedido }
  | { id: number; autor: "elpis"; estado: "ok"; resposta: RespostaChat; pedido: Pedido };

/**
 * A conversa com a Elpis. Vive na tela: nada é guardado, e cada pergunta é
 * independente (o servidor não recebe as anteriores).
 */
export function useConversa() {
  const { abrirCrise } = useCrise();
  const [mensagens, setMensagens] = useState<Mensagem[]>([]);
  const proximoId = useRef(0);
  const cancelar = useRef(new AbortController());
  const emCurso = useRef(false);

  const ocupada = mensagens.some((m) => m.autor === "elpis" && m.estado === "enviando");

  useEffect(() => {
    // novo controlador a cada montagem: o StrictMode monta, desmonta e monta de novo,
    // e um controlador já abortado engoliria os erros como se fossem cancelamento
    const controle = new AbortController();
    cancelar.current = controle;
    return () => controle.abort();
  }, []);

  const responder = useCallback(
    async (idElpis: number, pedido: Pedido) => {
      const sinal = cancelar.current.signal;
      const trocar = (nova: Mensagem) => setMensagens((lista) => lista.map((m) => (m.id === idElpis ? nova : m)));
      emCurso.current = true;
      try {
        const resposta = pedido.arquivo
          ? await perguntarComArquivo(
              { arquivo: pedido.arquivo, pergunta: pedido.texto, gerarAudio: pedido.voz, audio: pedido.audio },
              sinal,
            )
          : await perguntarElpisEmFluxo(
              pedido.texto ?? "",
              (rascunho) => trocar({ id: idElpis, autor: "elpis", estado: "enviando", rascunho }),
              sinal,
            );
        trocar({ id: idElpis, autor: "elpis", estado: "ok", resposta, pedido });
        if (resposta.crise) abrirCrise();
      } catch (falha) {
        // Interrompida quando a tela de apoio esconde a conversa: na volta, dá para tentar de novo.
        const erro = sinal.aborted
          ? new ErroApi("Essa pergunta foi interrompida.", null)
          : comoErroApi(falha);
        trocar({ id: idElpis, autor: "elpis", estado: "erro", erro: erro.message, status: erro.status, pedido });
      } finally {
        emCurso.current = false;
      }
    },
    [abrirCrise],
  );

  const perguntar = useCallback(
    (pedido: Pedido) => {
      if (emCurso.current) return;
      const idVoce = proximoId.current++;
      const idElpis = proximoId.current++;
      setMensagens((lista) => [
        ...lista,
        { id: idVoce, autor: "voce", pedido },
        { id: idElpis, autor: "elpis", estado: "enviando" },
      ]);
      void responder(idElpis, pedido);
    },
    [responder],
  );

  const tentarDeNovo = useCallback(
    (id: number, pedido: Pedido) => {
      if (emCurso.current) return;
      setMensagens((lista) => lista.map((m) => (m.id === id ? { id, autor: "elpis", estado: "enviando" } : m)));
      void responder(id, pedido);
    },
    [responder],
  );

  return { mensagens, ocupada, perguntar, tentarDeNovo };
}
