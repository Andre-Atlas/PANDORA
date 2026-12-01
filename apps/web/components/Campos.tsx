"use client";

import { useId, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/* O design system ainda não tem campo de texto nem seleção: estes usam as classes `app-campo`. */

type CampoProps = InputHTMLAttributes<HTMLInputElement> & { rotulo: string; dica?: string };

export function Campo({ rotulo, dica, ...entrada }: CampoProps) {
  const id = useId();
  const idDica = useId();
  return (
    <div className="app-campo-grupo">
      <label className="app-rotulo" htmlFor={id}>
        {rotulo}
      </label>
      <input id={id} className="app-campo" aria-describedby={dica ? idDica : undefined} {...entrada} />
      {dica ? (
        <p id={idDica} className="pd-apoio">
          {dica}
        </p>
      ) : null}
    </div>
  );
}

type SelecaoProps = SelectHTMLAttributes<HTMLSelectElement> & { rotulo: string; children: ReactNode };

export function Selecao({ rotulo, children, ...selecao }: SelecaoProps) {
  const id = useId();
  return (
    <div className="app-campo-grupo">
      <label className="app-rotulo" htmlFor={id}>
        {rotulo}
      </label>
      <select id={id} className="app-campo" {...selecao}>
        {children}
      </select>
    </div>
  );
}

interface BotaoConfirmadoProps {
  rotulo: string;
  /** A pergunta mostrada no segundo passo, dizendo o que será perdido. */
  pergunta: string;
  confirmar: string;
  desativado?: boolean;
  onConfirmar: () => void;
}

/** Ação que apaga algo: o primeiro toque pergunta, o segundo faz. */
export function BotaoConfirmado({ rotulo, pergunta, confirmar, desativado, onConfirmar }: BotaoConfirmadoProps) {
  const { Botao } = usePandora();
  const [perguntando, setPerguntando] = useState(false);

  if (!perguntando) {
    return (
      <Botao variante="fantasma" desativado={desativado} onClick={() => setPerguntando(true)}>
        {rotulo}
      </Botao>
    );
  }
  return (
    <div className="app-confirmacao" role="group" aria-label={pergunta}>
      <p>{pergunta}</p>
      <Botao
        variante="secundario"
        desativado={desativado}
        onClick={() => {
          setPerguntando(false);
          onConfirmar();
        }}
      >
        {confirmar}
      </Botao>
      <Botao variante="fantasma" onClick={() => setPerguntando(false)}>
        Cancelar
      </Botao>
    </div>
  );
}
