"use client";

import { CartoesDeFonte, TextoComCitacoes } from "@/components/CitacoesResposta";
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
      <TextoComCitacoes texto={resposta.texto} citacoes={resposta.citacoes} base={base} />
      {resposta.audio_wav_base64 ? (
        // Sem legenda à parte: o texto inteiro da resposta está logo acima.
        // eslint-disable-next-line jsx-a11y/media-has-caption
        <audio
          className="app-audio"
          controls
          autoPlay={falar}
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
      <CartoesDeFonte citacoes={resposta.citacoes} base={base} />
    </Balao>
  );
}
