"use client";

import { useEffect, useRef } from "react";
import { Erro } from "@/components/Estados";
import { DURACAO_MAXIMA_S, useGravador } from "@/components/useGravador";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export { DURACAO_MAXIMA_S };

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
  const titulo = useRef<HTMLHeadingElement>(null);
  const { gravando, erro, tempo, terminar } = useGravador({
    onGravado,
    nome: "pergunta",
    semGravacao: "Este navegador não grava áudio. Escreva a sua pergunta.",
    dicaSemEnderecoSeguro: "Ou escreva a sua pergunta.",
  });

  useEffect(() => {
    titulo.current?.focus();
  }, []);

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
