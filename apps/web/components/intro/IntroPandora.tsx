"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { useCrise } from "@/components/crise/CriseProvider";
import {
  economizaDados,
  introVista,
  marcarIntroVista,
  prefereMovimentoReduzido,
} from "@/lib/intro/sessao";
import estilos from "./IntroPandora.module.css";

/** Duração do vídeo (7 s) mais folga para buffer lento. */
export const LIMITE_INTRO_MS = 8500;
/** Se o vídeo não começar a tocar nesse prazo, a abertura entra direto. */
export const PRAZO_PARA_TOCAR_MS = 2500;
/** Esmaecimento do fim do vídeo para a abertura. */
export const SAIDA_MS = 450;

const assinarNada = () => () => {};
const obterVerdadeiro = () => true;
const obterFalso = () => false;

interface IntroPandoraProps {
  children: ReactNode;
}

/**
 * Vídeo curto (7 s, ~1 MB) antes da Abertura: a luz da caixa revela a cena,
 * os males saem e fica a esperança. Roda só na primeira visita da sessão,
 * não roda com `prefers-reduced-motion`, com economia de dados nem no fluxo de crise,
 * e pode ser pulado por clique, toque, Esc, Enter ou pelo botão "Pular".
 * Se o vídeo falhar, não tocar ou travar, a Abertura entra direto.
 */
export function IntroPandora({ children }: IntroPandoraProps) {
  const { ativa: emCrise } = useCrise();
  const montado = useSyncExternalStore(assinarNada, obterVerdadeiro, obterFalso);
  const [estado, setEstado] = useState<"inicial" | "ativa" | "dispensada">("inicial");
  const [saindo, setSaindo] = useState(false);
  const palcoRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const botaoPularRef = useRef<HTMLButtonElement>(null);
  const rafRef = useRef<number | null>(null);
  const prazoTocarRef = useRef<number | null>(null);

  const mostrando =
    montado &&
    !emCrise &&
    estado !== "dispensada" &&
    (estado === "ativa" || (!introVista() && !prefereMovimentoReduzido() && !economizaDados()));

  const encerrar = useCallback((forcarFocoNaAbertura = false) => {
    const focoEstavaNaIntro =
      typeof document !== "undefined" &&
      Boolean(palcoRef.current?.contains(document.activeElement));

    marcarIntroVista();
    setEstado("dispensada");

    if ((forcarFocoNaAbertura || focoEstavaNaIntro) && typeof document !== "undefined") {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
      }
      rafRef.current = requestAnimationFrame(() => {
        rafRef.current = null;
        const alvo = document.querySelector<HTMLElement>(".abertura a, .abertura button");
        alvo?.focus({ preventScroll: true });
      });
    }
  }, []);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!montado) return;

    let cancelado = false;

    if (emCrise) {
      if (estado === "ativa") {
        queueMicrotask(() => {
          if (!cancelado) setEstado("dispensada");
        });
      }
      return () => {
        cancelado = true;
      };
    }

    if (estado !== "inicial") return;

    if (prefereMovimentoReduzido() || economizaDados()) {
      marcarIntroVista();
      return;
    }

    if (!introVista()) {
      queueMicrotask(() => {
        if (cancelado) return;
        marcarIntroVista();
        setEstado((atual) => (atual === "inicial" ? "ativa" : atual));
      });
    }

    return () => {
      cancelado = true;
    };
  }, [montado, emCrise, estado]);

  useEffect(() => {
    if (!mostrando) return;

    botaoPularRef.current?.focus({ preventScroll: true });

    const video = videoRef.current;
    const tentativa = video?.play();
    if (tentativa && typeof tentativa.catch === "function") {
      // Autoplay recusado pelo navegador: não prende a pessoa numa tela parada.
      tentativa.catch(() => encerrar(false));
    }

    prazoTocarRef.current = window.setTimeout(() => encerrar(false), PRAZO_PARA_TOCAR_MS);
    const limite = window.setTimeout(() => encerrar(false), LIMITE_INTRO_MS);

    const aoPressionarTecla = (evento: KeyboardEvent) => {
      if (evento.ctrlKey || evento.altKey || evento.metaKey) return;

      if (evento.key === "Escape" || evento.key === "Enter") {
        evento.preventDefault();
        encerrar(true);
        return;
      }
      if (evento.key === "Tab") {
        evento.preventDefault();
        botaoPularRef.current?.focus({ preventScroll: true });
      }
    };

    window.addEventListener("keydown", aoPressionarTecla);
    return () => {
      if (prazoTocarRef.current !== null) window.clearTimeout(prazoTocarRef.current);
      window.clearTimeout(limite);
      window.removeEventListener("keydown", aoPressionarTecla);
    };
  }, [mostrando, encerrar]);

  useEffect(() => {
    if (!saindo) return;
    const temporizador = window.setTimeout(() => encerrar(false), SAIDA_MS);
    return () => window.clearTimeout(temporizador);
  }, [saindo, encerrar]);

  const aoTocar = () => {
    if (prazoTocarRef.current !== null) {
      window.clearTimeout(prazoTocarRef.current);
      prazoTocarRef.current = null;
    }
  };

  return (
    <>
      {children}
      {mostrando ? (
        <div
          ref={palcoRef}
          data-testid="intro-pandora"
          data-saindo={saindo ? "true" : undefined}
          className={estilos.palco}
          role="presentation"
          onClick={() => encerrar(false)}
        >
          <video
            ref={videoRef}
            className={estilos.video}
            aria-hidden="true"
            tabIndex={-1}
            muted
            playsInline
            autoPlay
            preload="auto"
            disablePictureInPicture
            disableRemotePlayback
            onPlaying={aoTocar}
            onEnded={() => setSaindo(true)}
            onError={() => encerrar(false)}
          >
            <source src="/intro/pandora-intro.webm" type="video/webm" />
            <source src="/intro/pandora-intro.mp4" type="video/mp4" onError={() => encerrar(false)} />
          </video>

          <div className={estilos.acoes}>
            <button
              ref={botaoPularRef}
              type="button"
              aria-label="Pular introdução"
              className={estilos.botaoPular}
              onClick={(evento) => {
                evento.stopPropagation();
                encerrar(true);
              }}
            >
              Pular
            </button>
          </div>
        </div>
      ) : null}
    </>
  );
}
