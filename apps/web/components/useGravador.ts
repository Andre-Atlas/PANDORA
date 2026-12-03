"use client";

import { useEffect, useRef, useState } from "react";

/** Formatos que a API aceita, na ordem de preferência (o Safari só grava MP4). */
const FORMATOS = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
const EXTENSAO: Record<string, string> = { "audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg" };

/** Passado este tempo, a gravação é enviada sozinha: mantém o arquivo pequeno. */
export const DURACAO_MAXIMA_S = 60;

interface Opcoes {
  onGravado: (audio: File) => void;
  /** Nome do arquivo, sem a extensão. */
  nome: string;
  /** O que fazer quando o aparelho não grava áudio. */
  semGravacao: string;
  /** O que fazer quando o endereço não é seguro (a frase vem depois do aviso, ex.: "Ou escreva a sua pergunta."). */
  dicaSemEnderecoSeguro?: string;
}

/** O Chrome e o Safari só liberam o microfone em HTTPS ou localhost: pelo IP da rede em HTTP ele nem aparece. */
export const AVISO_ENDERECO_INSEGURO =
  "Este endereço não é seguro, e o navegador bloqueia o microfone. Abra o PANDORA por https:// ou por localhost.";

/**
 * Grava pelo microfone desde que o componente aparece. O áudio só é entregue quando a pessoa toca
 * para terminar; sair da tela descarta tudo e solta o microfone.
 */
export function useGravador({ onGravado, nome, semGravacao, dicaSemEnderecoSeguro }: Opcoes) {
  const [gravando, setGravando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [segundos, setSegundos] = useState(0);
  const gravador = useRef<MediaRecorder | null>(null);
  const entregar = useRef(onGravado);
  const textos = useRef({ nome, semGravacao, dicaSemEnderecoSeguro });

  useEffect(() => {
    entregar.current = onGravado;
  }, [onGravado]);

  useEffect(() => {
    let descartado = false;
    let fluxo: MediaStream | null = null;
    let atual: MediaRecorder | null = null;
    const soltarMicrofone = () => fluxo?.getTracks().forEach((trilha) => trilha.stop());

    async function comecar() {
      if (typeof window !== "undefined" && window.isSecureContext === false) {
        setErro([AVISO_ENDERECO_INSEGURO, textos.current.dicaSemEnderecoSeguro].filter(Boolean).join(" "));
        return;
      }
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        setErro(textos.current.semGravacao);
        return;
      }
      try {
        fluxo = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch {
        if (!descartado) setErro("Não consegui usar o microfone. Libere o acesso nas permissões do navegador.");
        return;
      }
      if (descartado) {
        soltarMicrofone();
        return;
      }
      const formato = FORMATOS.find((f) => MediaRecorder.isTypeSupported?.(f));
      const novo = new MediaRecorder(fluxo, formato ? { mimeType: formato } : undefined);
      const partes: Blob[] = [];
      novo.ondataavailable = (e) => {
        if (e.data.size > 0) partes.push(e.data);
      };
      novo.onstop = () => {
        soltarMicrofone();
        if (descartado) return;
        const tipo = (novo.mimeType || formato || "audio/webm").split(";")[0];
        const audio = new File(partes, `${textos.current.nome}.${EXTENSAO[tipo] ?? "webm"}`, { type: tipo });
        if (audio.size === 0) {
          setGravando(false);
          setErro("Não ouvi nada. Tente de novo.");
          return;
        }
        entregar.current(audio);
      };
      novo.start();
      atual = novo;
      gravador.current = novo;
      setGravando(true);
    }
    void comecar();

    return () => {
      descartado = true;
      if (atual?.state === "recording") atual.stop();
      soltarMicrofone();
    };
  }, []);

  const terminar = () => {
    if (gravador.current?.state === "recording") gravador.current.stop();
  };

  useEffect(() => {
    if (!gravando) return;
    const relogio = setInterval(() => setSegundos((s) => s + 1), 1000);
    return () => clearInterval(relogio);
  }, [gravando]);

  useEffect(() => {
    if (segundos >= DURACAO_MAXIMA_S) terminar();
  }, [segundos]);

  const tempo = `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, "0")}`;

  return { gravando, erro, tempo, terminar };
}
