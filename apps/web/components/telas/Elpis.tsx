"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { CampoPerguntaApp } from "@/components/Controlados";
import { ModoVoz } from "@/components/elpis/ModoVoz";
import { RespostaElpis } from "@/components/elpis/Resposta";
import { useConversa, type Pedido } from "@/components/elpis/useConversa";
import { usePreparo } from "@/components/elpis/usePreparo";
import { Erro } from "@/components/Estados";
import { TAMANHO_MAXIMO_DO_ANEXO } from "@/lib/anexos";
import { retirarEntrega } from "@/lib/elpis/entrega";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Perguntas que mostram o que a Elpis sabe responder com fonte. */
export const SUGESTOES = [
  "Podem bloquear meu salário por dívida de cartão?",
  "O que é o mínimo existencial?",
  "Existe limite para os juros do rotativo?",
];

/**
 * Tela 4 da galeria. A pergunta, a foto, o PDF ou a gravação vão pela API aos
 * agentes e ao RAG; a resposta volta com os números da pessoa, as fontes
 * oficiais ou a abstenção "Sem fonte suficiente". O microfone abre o modo voz (4c).
 */
export function Elpis() {
  const conversa = useConversa();
  const [ouvindo, setOuvindo] = useState(false);
  // Fica aqui, e não na conversa, para o arquivo escolhido não se perder no modo voz.
  const [anexo, setAnexo] = useState<File | null>(null);
  const { perguntar } = conversa;
  const documento = anexo && !ehAudio(anexo) ? anexo : null;

  // O que a pessoa começou no Início (pergunta digitada ou toque no microfone).
  useEffect(() => {
    const espera = setTimeout(() => {
      const entrega = retirarEntrega();
      if (entrega?.tipo === "pergunta") perguntar({ texto: entrega.texto });
      else if (entrega?.tipo === "voz") setOuvindo(true);
    });
    return () => clearTimeout(espera);
  }, [perguntar]);

  return ouvindo ? (
    <ModoVoz
      junto={documento?.name}
      onCancelar={() => setOuvindo(false)}
      onGravado={(audio) => {
        setOuvindo(false);
        if (documento) {
          setAnexo(null);
          perguntar({ arquivo: documento, audio, voz: true });
        } else perguntar({ arquivo: audio, voz: true });
      }}
    />
  ) : (
    <Conversa {...conversa} anexo={anexo} setAnexo={setAnexo} onVoz={() => setOuvindo(true)} />
  );
}

const ehAudio = (arquivo: File) =>
  arquivo.type.startsWith("audio/") || /\.(wav|ogg|webm|m4a|mp3)$/i.test(arquivo.name);

type ConversaProps = ReturnType<typeof useConversa> & {
  anexo: File | null;
  setAnexo: (arquivo: File | null) => void;
  onVoz: () => void;
};

function Conversa({ mensagens, ocupada, perguntar, tentarDeNovo, anexo, setAnexo, onVoz }: ConversaProps) {
  const { CabecalhoElpis, Balao, Friso, Botao } = usePandora();
  const router = useRouter();
  const preparar = usePreparo();
  const fim = useRef<HTMLDivElement>(null);
  const seletor = useRef<HTMLInputElement>(null);
  const [erroDoAnexo, setErroDoAnexo] = useState<string | null>(null);

  useEffect(() => {
    if (mensagens.length) fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [mensagens]);

  function escolher(arquivo: File | undefined) {
    // Permite escolher o mesmo arquivo de novo.
    if (seletor.current) seletor.current.value = "";
    if (!arquivo) return;
    const grande = arquivo.size > TAMANHO_MAXIMO_DO_ANEXO;
    setErroDoAnexo(grande ? "O arquivo passa de 5 MB. Envie um menor." : null);
    setAnexo(grande ? null : arquivo);
  }

  function enviar(pedido: Pedido) {
    if (ocupada) return;
    perguntar(pedido);
    setAnexo(null);
  }

  return (
    <>
      <CabecalhoElpis />
      <div className="pd-corpo pd-conversa" aria-live="polite">
        <Balao>
          <p>
            Oi! Eu sou a Elpis. Respondo com base em fontes oficiais, como a Lei do Superendividamento e as normas do
            Banco Central, e mostro de onde veio cada resposta.
          </p>
          <p>Não sou advogada nem consultora de investimentos. Quando eu não achar uma fonte, vou dizer.</p>
          <p>Enquanto você escreve, eu já vou procurando as fontes. O que for digitado não é guardado.</p>
        </Balao>

        {mensagens.map((m) => (
          <div key={m.id} className="app-mensagem">
            <Friso tipo="onda" curto />
            {m.autor === "voce" ? (
              <Balao autor="voce">
                {m.pedido.voz ? "Pergunta falada" : m.pedido.texto}
                {m.pedido.arquivo && (!m.pedido.voz || m.pedido.audio) ? (
                  <span className="app-linha-propria">Arquivo: {m.pedido.arquivo.name}</span>
                ) : null}
              </Balao>
            ) : m.estado === "enviando" && m.rascunho ? (
              <Balao>
                <p className="app-rascunho">{m.rascunho}</p>
                <p className="app-consultando" role="status">
                  Escrevendo e conferindo as fontes…
                </p>
              </Balao>
            ) : m.estado === "enviando" ? (
              <Balao>
                <p className="app-consultando" role="status">
                  Consultando as fontes oficiais…
                </p>
              </Balao>
            ) : m.estado === "erro" ? (
              <Balao>
                <p role="alert">{m.erro}</p>
                {m.status === 401 ? (
                  <Botao variante="secundario" onClick={() => router.push(ROTA_ENTRAR)}>
                    Entrar
                  </Botao>
                ) : (
                  <Botao variante="secundario" onClick={() => tentarDeNovo(m.id, m.pedido)}>
                    Tentar de novo
                  </Botao>
                )}
              </Balao>
            ) : (
              <RespostaElpis id={m.id} resposta={m.resposta} falar={Boolean(m.pedido.voz)} />
            )}
          </div>
        ))}

        <div className="pd-sugestoes" ref={fim}>
          {SUGESTOES.map((s) => (
            <button
              key={s}
              type="button"
              className="pd-sugestao"
              disabled={ocupada}
              onClick={() => enviar({ texto: s })}
            >
              {s}
            </button>
          ))}
        </div>
      </div>
      <div className="pd-chat-rodape">
        <input
          ref={seletor}
          className="pd-oculto"
          type="file"
          accept="image/png,image/jpeg,image/webp,application/pdf,audio/*"
          aria-label="Foto, PDF ou áudio para a Elpis"
          tabIndex={-1}
          onChange={(e) => escolher(e.target.files?.[0])}
        />
        <Erro>{erroDoAnexo}</Erro>
        {anexo ? (
          <div className="app-anexo" role="group" aria-label="Arquivo anexado">
            <p>
              {anexo.name}: {ehAudio(anexo) ? "escreva a pergunta" : "escreva ou fale a pergunta"} e envie, ou mande só
              o arquivo.
            </p>
            <div className="app-acoes">
              <Botao variante="secundario" desativado={ocupada} onClick={() => enviar({ arquivo: anexo })}>
                Enviar arquivo
              </Botao>
              <Botao variante="fantasma" onClick={() => setAnexo(null)}>
                Remover
              </Botao>
            </div>
          </div>
        ) : null}
        <CampoPerguntaApp
          onEnviar={(texto) => enviar({ texto, arquivo: anexo ?? undefined })}
          onVoz={ocupada ? undefined : onVoz}
          onAnexo={() => seletor.current?.click()}
          onDigitar={anexo ? undefined : preparar}
          desativado={ocupada}
        />
      </div>
    </>
  );
}
