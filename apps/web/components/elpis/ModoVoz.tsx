"use client";

import { useEffect, useRef, useState } from "react";
import { Erro } from "@/components/Estados";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Formatos que a API aceita, na ordem de preferência (o Safari só grava MP4). */
const FORMATOS = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
const EXTENSAO: Record<string, string> = { "audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg" };

/** Passado este tempo, a gravação é enviada sozinha: mantém o arquivo pequeno. */
export const DURACAO_MAXIMA_S = 60;

interface Props {
  onGravado: (audio: File) => void;
  onCancelar: () => void;
  /** Nome da foto ou do PDF que vai junto com a gravação. */
  junto?: string;
}

/**
 * Tela 4c: grava a pergunta pelo microfone. O áudio só sai do aparelho quando a
 * pessoa toca para terminar; cancelar descarta tudo.
 */
export function ModoVoz({ onGravado, onCancelar, junto }: Props) {
  const { CabecalhoElpis, Elpis: Medalhao, BotaoVoz, Botao } = usePandora();
  const [gravando, setGravando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [segundos, setSegundos] = useState(0);
  const titulo = useRef<HTMLHeadingElement>(null);
  const gravador = useRef<MediaRecorder | null>(null);
  const entregar = useRef(onGravado);

  useEffect(() => {
    entregar.current = onGravado;
  }, [onGravado]);

  useEffect(() => {
    titulo.current?.focus();
    let descartado = false;
    let fluxo: MediaStream | null = null;
    let atual: MediaRecorder | null = null;
    const soltarMicrofone = () => fluxo?.getTracks().forEach((trilha) => trilha.stop());

    async function comecar() {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        setErro("Este navegador não grava áudio. Escreva a sua pergunta.");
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
        const audio = new File(partes, `pergunta.${EXTENSAO[tipo] ?? "webm"}`, { type: tipo });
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

  return (
    <>
      <CabecalhoElpis nota={gravando ? `Ouvindo · ${tempo}` : "Microfone"} />
      <div className="pd-voz">
        <h1 className="pd-pergunta-titulo" style={{ padding: 0 }} ref={titulo} tabIndex={-1}>
          {erro ? "Não deu para gravar" : gravando ? "Pode falar. Estou ouvindo." : "Preparando o microfone…"}
        </h1>
        <Medalhao tamanho={248} estado={gravando ? "ouvindo" : undefined} />
        <Erro>{erro}</Erro>
        {junto ? <p className="pd-apoio">A sua pergunta vai junto com o arquivo {junto}.</p> : null}
        {gravando ? (
          <>
            <p className="pd-apoio">
              Toque no botão para terminar e enviar. A gravação vai até {DURACAO_MAXIMA_S} segundos e não é guardada.
            </p>
            <BotaoVoz ativo onClick={terminar} />
          </>
        ) : null}
        <Botao variante="fantasma" onClick={onCancelar}>
          Cancelar
        </Botao>
      </div>
    </>
  );
}
