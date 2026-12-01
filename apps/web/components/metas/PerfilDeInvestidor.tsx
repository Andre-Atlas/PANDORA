"use client";

import { useState, type FormEvent } from "react";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { listarPerguntasDePerfil, obterSuitability, responderSuitability } from "@/lib/api/cliente";
import type { PerguntaSuitability, Suitability } from "@/lib/api/tipos";
import { dataCurta } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const NOMES: Record<Suitability["perfil"], string> = {
  conservador: "Conservador",
  moderado: "Moderado",
  arrojado: "Arrojado",
};

const buscar = async (sinal: AbortSignal) => {
  const [perguntas, ultimo] = await Promise.all([listarPerguntasDePerfil(sinal), obterSuitability(sinal)]);
  return { perguntas, ultimo };
};

/** Questionário educativo de perfil (RF14, Res. CVM 30). Serve para aprender, não indica produto. */
export function PerfilDeInvestidor() {
  const { Cartao, Botao } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(buscar);
  const [respondendo, setRespondendo] = useState(false);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Perfil de investidor" onTentar={tentarDeNovo} />;

  return (
    <Cartao titulo="Perfil de investidor">
      {carga.tipo === "carregando" ? <Carregando texto="Abrindo o questionário…" /> : null}
      {carga.tipo === "pronto" && !respondendo ? (
        <>
          {carga.dados.ultimo ? (
            <ResultadoDoPerfil resultado={carga.dados.ultimo} />
          ) : (
            <p>
              {carga.dados.perguntas.length} perguntas para entender o que estudar antes de investir. Não é
              recomendação.
            </p>
          )}
          <Botao variante="secundario" onClick={() => setRespondendo(true)}>
            {carga.dados.ultimo ? "Responder de novo" : "Responder"}
          </Botao>
        </>
      ) : null}
      {carga.tipo === "pronto" && respondendo ? (
        <Questionario
          perguntas={carga.dados.perguntas}
          onCancelar={() => setRespondendo(false)}
          onRespondido={() => {
            setRespondendo(false);
            recarregar();
          }}
        />
      ) : null}
    </Cartao>
  );
}

function ResultadoDoPerfil({ resultado }: { resultado: Suitability }) {
  return (
    <>
      <p className="pd-valor-lg">{NOMES[resultado.perfil]}</p>
      <p>{resultado.explicacao}</p>
      {resultado.motivos.map((m) => (
        <p key={m} className="pd-apoio">
          {m}
        </p>
      ))}
      <p className="pd-apoio">{resultado.aviso}</p>
      <p className="pd-apoio">Respondido em {dataCurta(resultado.respondido_em)}.</p>
    </>
  );
}

interface QuestionarioProps {
  perguntas: PerguntaSuitability[];
  onRespondido: () => void;
  onCancelar: () => void;
}

function Questionario({ perguntas, onRespondido, onCancelar }: QuestionarioProps) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [respostas, setRespostas] = useState<Record<string, string>>({});

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (perguntas.some((p) => !respostas[p.id])) {
      acao.setErro("Responda a todas as perguntas.");
      return;
    }
    void acao.executar(async () => {
      await responderSuitability(respostas);
      onRespondido();
    });
  }

  return (
    <form className="app-formulario" onSubmit={enviar} aria-label="Questionário de perfil" noValidate>
      {perguntas.map((p) => (
        <fieldset key={p.id} className="app-pergunta">
          <legend>{p.enunciado}</legend>
          {p.opcoes.map((o) => (
            <label key={o.id} className="app-escolha">
              <input
                type="radio"
                name={p.id}
                value={o.id}
                checked={respostas[p.id] === o.id}
                onChange={() => setRespostas((atual) => ({ ...atual, [p.id]: o.id }))}
              />
              <span>{o.texto}</span>
            </label>
          ))}
        </fieldset>
      ))}
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>Ver meu perfil</BotaoEnviar>
      <Botao variante="fantasma" onClick={onCancelar}>
        Cancelar
      </Botao>
    </form>
  );
}
