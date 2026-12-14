"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type AnimationEvent,
  type ReactNode,
} from "react";
import { useCrise } from "@/components/crise/CriseProvider";
import {
  introVista,
  marcarIntroVista,
  prefereMovimentoReduzido,
} from "@/lib/intro/sessao";
import { CaixaPandoraSvg } from "./CaixaPandoraSvg";
import estilos from "./IntroPandora.module.css";

const DURACAO_INTRO_MS = 4150;

const assinarNada = () => () => {};
const obterVerdadeiro = () => true;
const obterFalso = () => false;

interface IntroPandoraProps {
  children: ReactNode;
}

/**
 * Envolve a Abertura com a animação inicial da caixa de Pandora (~4s).
 * Só roda na primeira visita da sessão (`sessionStorage`), respeita
 * `prefers-reduced-motion: reduce`, cede lugar imediatamente ao fluxo de crise
 * e pode ser pulada a qualquer instante por clique, toque, Esc, Enter ou botão "Pular".
 */
export function IntroPandora({ children }: IntroPandoraProps) {
  const { ativa: emCrise } = useCrise();
  const montado = useSyncExternalStore(assinarNada, obterVerdadeiro, obterFalso);
  const [estado, setEstado] = useState<"inicial" | "ativa" | "dispensada">("inicial");
  const palcoRef = useRef<HTMLDivElement>(null);
  const camadaVisualRef = useRef<HTMLDivElement>(null);
  const botaoPularRef = useRef<HTMLButtonElement>(null);
  const rafRef = useRef<number | null>(null);

  const mostrando =
    montado &&
    !emCrise &&
    estado !== "dispensada" &&
    (estado === "ativa" || (!introVista() && !prefereMovimentoReduzido()));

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

    if (prefereMovimentoReduzido()) {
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

    const temporizador = window.setTimeout(() => {
      encerrar(false);
    }, DURACAO_INTRO_MS);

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
      window.clearTimeout(temporizador);
      window.removeEventListener("keydown", aoPressionarTecla);
    };
  }, [mostrando, encerrar]);

  const aoTerminarAnimacao = (evento: AnimationEvent<HTMLDivElement>) => {
    if (evento.target === camadaVisualRef.current) {
      encerrar(false);
    }
  };

  return (
    <>
      {children}
      {mostrando ? (
        <div
          ref={palcoRef}
          data-testid="intro-pandora"
          className={estilos.palco}
          role="presentation"
          onClick={() => encerrar(false)}
        >
          <div
            ref={camadaVisualRef}
            className={estilos.camadaVisual}
            onAnimationEnd={aoTerminarAnimacao}
          >
            <div className={estilos.faixaTopo} aria-hidden="true" />

            <div className={estilos.quadro}>
              <div className={estilos.colunaEsquerda} aria-hidden="true">
                <div className={estilos.capitel} />
                <div className={estilos.fuste} />
                <div className={estilos.baseColuna} />
              </div>
              <div className={estilos.colunaDireita} aria-hidden="true">
                <div className={estilos.capitel} />
                <div className={estilos.fuste} />
                <div className={estilos.baseColuna} />
              </div>

              <div className={estilos.volutaEsquerda} aria-hidden="true" />
              <div className={estilos.volutaDireita} aria-hidden="true" />

              <p className={estilos.titulo} aria-hidden="true">
                PANDORA
              </p>

              <div className={estilos.palcoCena}>
                <CaixaPandoraSvg
                  className={estilos.svg}
                  tampaClassName={estilos.tampa}
                  fendaClassName={estilos.fenda}
                  espiritosClassName={estilos.espiritos}
                />
              </div>
            </div>

            <div className={estilos.faixaBase} aria-hidden="true" />
            <div className={estilos.clarao} aria-hidden="true" />
            <div className={estilos.veuClarao} aria-hidden="true" />
          </div>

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
