"use client";

import { useEffect, useRef } from "react";
import { ContatosAvisados } from "@/components/apoio/ContatosAvisados";
import { CartoesDeFonte, TextoComCitacoes } from "@/components/CitacoesResposta";
import { useCrise } from "@/components/crise/CriseProvider";
import { DadosDoMed } from "@/components/DadosDoMed";
import { GraficoDaSimulacao } from "@/components/elpis/GraficoDaSimulacao";
import { LinkTroca } from "@/components/elpis/LinkTroca";
import type { RespostaChat, Verificacao } from "@/lib/api/tipos";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const VEREDITOS: Record<Verificacao["veredito"], { tom: "alerta" | "neutro"; texto: string }> = {
  pare: { tom: "alerta", texto: "Pare: não pague nem transfira" },
  sem_indicios: { tom: "neutro", texto: "Sem sinais de golpe nesta leitura" },
  nao_lido: { tom: "neutro", texto: "Não consegui ler o documento" },
};

/** A resposta da Elpis: o texto com as fontes, o veredito de um documento e o áudio. */
export function RespostaElpis({
  id,
  resposta,
  falar,
}: {
  id: number;
  resposta: RespostaChat;
  /** Toca o áudio assim que chega (pergunta feita por voz). */
  falar: boolean;
}) {
  const { Balao, Selo } = usePandora();
  const { ativa: emCrise } = useCrise();
  const audio = useRef<HTMLAudioElement>(null);
  // A conversa escondida pela tela de apoio continua montada: o áudio não pode seguir tocando por trás.
  useEffect(() => {
    const tocando = audio.current;
    return () => tocando?.pause();
  }, []);
  const base = `elpis-${id}`;
  const veredito = resposta.verificacao ? VEREDITOS[resposta.verificacao.veredito] : null;
  return (
    <Balao>
      {resposta.transcricao ? <p className="pd-apoio">Ouvi: “{resposta.transcricao}”</p> : null}
      {resposta.crise ? (
        <div>
          <Selo tom="alerta" icone="info">
            Apoio agora
          </Selo>
        </div>
      ) : veredito ? (
        <div>
          <Selo tom={veredito.tom} icone={veredito.tom === "alerta" ? "alerta" : "lupa"}>
            {veredito.texto}
          </Selo>
        </div>
      ) : resposta.bloqueio_cvm ? (
        <div>
          <Selo tom="neutro" icone="info">
            Só conteúdo educativo
          </Selo>
        </div>
      ) : resposta.abstencao ? (
        <div>
          <Selo tom="neutro" icone="lupa">
            Sem fonte suficiente
          </Selo>
        </div>
      ) : null}
      <TextoComCitacoes texto={resposta.texto} citacoes={resposta.citacoes} base={base} semAvisoRepetido />
      {resposta.audio_wav_base64 ? (
        // Sem legenda à parte: o texto inteiro da resposta está logo acima.
        // eslint-disable-next-line jsx-a11y/media-has-caption
        <audio
          ref={audio}
          className="app-audio"
          controls
          autoPlay={falar && !emCrise}
          aria-label="Resposta em áudio"
          src={`data:audio/wav;base64,${resposta.audio_wav_base64}`}
        />
      ) : null}
      {resposta.aviso ? (
        <p className="app-aviso-web" role="note">
          <Selo tom="alerta" icone="info">
            Consulta na web
          </Selo>{" "}
          {resposta.aviso}
        </p>
      ) : null}
      <ContatosAvisados quantos={resposta.verificacao?.contatos_avisados} />
      {resposta.simulacao ? <GraficoDaSimulacao simulacao={resposta.simulacao} /> : null}
      {resposta.simulou_troca ? <LinkTroca /> : null}
      <CartoesDeFonte citacoes={resposta.citacoes} base={base} />
      {resposta.pode_contestar_pix ? <DadosDoMed idFimAFim={resposta.verificacao?.id_fim_a_fim} /> : null}
    </Balao>
  );
}
