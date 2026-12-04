"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { CartoesDeFonte, TextoComCitacoes } from "@/components/CitacoesResposta";
import { ProgressoFluxo } from "@/components/Controlados";
import { ErroApi, explicarResposta, listarCiclos, listarEtapas, obterLicao, obterLicaoDoCiclo } from "@/lib/api/cliente";
import type { EtapaTrilha, LicaoTrilha, RespostaChat } from "@/lib/api/tipos";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { concluirLicao, emblemaOuPadrao } from "@/lib/trilha/progresso";
import { chaveDaLicao, embaralhar, guardarResposta, lerRespostas } from "@/lib/trilha/respostas";

type Carga =
  | { tipo: "carregando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "pronta"; licao: LicaoTrilha; etapa: EtapaTrilha | undefined };

type Porque = { tipo: "inicial" } | { tipo: "carregando" } | { tipo: "erro"; mensagem: string } | { tipo: "ok"; resposta: RespostaChat };

const LETRAS = ["A", "B", "C", "D", "E"];

const mensagemDe = (erro: unknown) => (erro instanceof ErroApi ? erro.message : "Algo deu errado. Tente de novo.");

async function carregar(id: string, ciclo: string | null, sinal: AbortSignal) {
  if (!ciclo) {
    const [licao, etapas] = await Promise.all([
      obterLicao(id, sinal),
      listarEtapas(sinal).catch(() => [] as EtapaTrilha[]),
    ]);
    return { licao, etapa: etapas.find((e) => e.licao_id === licao.id) };
  }
  const [licao, ciclos] = await Promise.all([obterLicaoDoCiclo(ciclo, id, sinal), listarCiclos(sinal).catch(() => [])]);
  return { licao, etapa: ciclos.find((c) => c.id === ciclo)?.etapas.find((e) => e.licao_id === licao.id) };
}

/**
 * Tela 5b da galeria. Passo 1: a explicação com fontes. Depois, uma pergunta por passo.
 * As cinco alternativas mudam de ordem a cada exibição. Nada aparece marcado antes da escolha; depois dela,
 * cada alternativa mostra por que está certa ou errada (texto que já veio com a lição).
 * Cada resposta fica guardada neste navegador para a pessoa rever a lição depois (`?rever=1`).
 */
export function Licao() {
  const { Brasao, QuizOpcao, Cartao, Botao } = usePandora();
  const router = useRouter();
  const busca = useSearchParams();
  const id = busca.get("id");
  const ciclo = busca.get("ciclo");
  const revisao = busca.get("rever") === "1";
  const chave = id ? chaveDaLicao(id, ciclo) : "";
  const [carga, setCarga] = useState<Carga>({ tipo: "carregando" });
  const [passo, setPasso] = useState(0); // 0 = explicação; 1.. = perguntas
  // Resposta de cada pergunta (índices da API). Uma por pergunta: voltar não leva a resposta de uma para outra.
  const [respostas, setRespostas] = useState<Record<number, number>>({});
  const [ordem, setOrdem] = useState<number[]>([]);
  const [porque, setPorque] = useState<Porque>({ tipo: "inicial" });
  const cancelarPorque = useRef<AbortController | null>(null);

  const [tentativa, setTentativa] = useState(0);
  const tentarDeNovo = () => {
    setCarga({ tipo: "carregando" });
    setTentativa((n) => n + 1);
  };

  useEffect(() => {
    if (!id) return;
    const controle = new AbortController();
    carregar(id, ciclo, controle.signal)
      .then(({ licao, etapa }) => {
        setRespostas(revisao ? lerRespostas(chaveDaLicao(id, ciclo)) : {});
        setCarga({ tipo: "pronta", licao, etapa });
      })
      .catch((erro: unknown) => {
        if (!controle.signal.aborted) setCarga({ tipo: "erro", mensagem: mensagemDe(erro) });
      });
    return () => controle.abort();
  }, [id, ciclo, revisao, tentativa]);
  useEffect(() => () => cancelarPorque.current?.abort(), []);

  const voltar = () => router.push("/trilha");

  const situacao: Carga = id ? carga : { tipo: "erro", mensagem: "Escolha uma lição na trilha." };
  if (situacao.tipo !== "pronta") {
    return (
      <div className="pd-pergunta-tela">
        {situacao.tipo === "carregando" ? (
          <p className="pd-apoio app-consultando" role="status">
            Carregando a lição…
          </p>
        ) : (
          <Cartao tom="alerta" titulo="Não consegui abrir a lição">
            <p role="alert">{situacao.mensagem}</p>
            <Botao variante="secundario" onClick={tentarDeNovo}>
              Tentar de novo
            </Botao>
          </Cartao>
        )}
        <div className="pd-empurra" />
        <Botao bloco variante="fantasma" onClick={voltar}>
          Voltar à trilha
        </Botao>
      </div>
    );
  }

  const { licao, etapa } = situacao;
  const total = 1 + licao.perguntas.length;
  const indice = passo - 1;
  const pergunta = passo > 0 ? licao.perguntas[indice] : undefined;
  const resposta = pergunta ? respostas[indice] : undefined;
  const respondida = resposta !== undefined;
  const cabecalho = `${revisao ? "Revisão · " : ""}Etapa ${etapa?.n ?? ""}${etapa ? " · " : ""}${licao.titulo}`;
  const fontesDe = (numeros: number[]) => licao.fontes.filter((f) => numeros.includes(f.n));
  // A ordem vale para a exibição atual; se ainda não houver uma do tamanho certo, a da API.
  const ordemAtual = pergunta && ordem.length === pergunta.opcoes.length ? ordem : (pergunta?.opcoes.map((_, i) => i) ?? []);

  /** Mostra um passo. Cada vez que uma pergunta aparece, as alternativas ganham uma ordem nova. */
  function mostrar(novo: number) {
    cancelarPorque.current?.abort();
    setPorque({ tipo: "inicial" });
    setPasso(novo);
    const p = novo > 0 ? licao.perguntas[novo - 1] : undefined;
    setOrdem(p ? embaralhar(p.opcoes.length) : []);
  }

  function escolher(opcao: number) {
    // A primeira escolha vale: depois dela as explicações já estão na tela.
    if (respondida) return;
    setRespostas((atuais) => ({ ...atuais, [indice]: opcao }));
    guardarResposta(chave, indice, opcao);
  }

  function perguntarPorque() {
    if (resposta === undefined) return;
    cancelarPorque.current?.abort();
    const controle = new AbortController();
    cancelarPorque.current = controle;
    setPorque({ tipo: "carregando" });
    explicarResposta(licao.id, indice, resposta, controle.signal)
      .then((r) => setPorque({ tipo: "ok", resposta: r }))
      .catch((erro: unknown) => {
        if (!controle.signal.aborted) setPorque({ tipo: "erro", mensagem: mensagemDe(erro) });
      });
  }

  function seguir() {
    if (passo < licao.perguntas.length) {
      mostrar(passo + 1);
      return;
    }
    if (!revisao) concluirLicao(chave);
    voltar();
  }

  function estado(i: number): "neutra" | "certa" | "revisar" {
    if (!respondida || !pergunta) return "neutra";
    if (i === pergunta.certa) return "certa";
    return i === resposta ? "revisar" : "neutra";
  }

  return (
    <div className="pd-pergunta-tela">
      <ProgressoFluxo passo={passo + 1} total={total} onVoltar={passo === 0 ? voltar : () => mostrar(passo - 1)} />
      <div className="pd-linha" style={{ justifyContent: "flex-start" }}>
        <Brasao emblema={emblemaOuPadrao(etapa?.emblema)} estado="atual" tamanho={44} />
        <p className="pd-apoio" style={{ fontWeight: 700 }}>
          {cabecalho}
        </p>
      </div>

      {!pergunta ? (
        <>
          <h1 className="pd-cartao-titulo" style={{ fontSize: 24, lineHeight: "30px" }}>
            {licao.titulo}
          </h1>
          <TextoComCitacoes texto={licao.explicacao} citacoes={licao.fontes} base="licao" />
          <CartoesDeFonte citacoes={fontesDe(licao.citacoes_explicacao)} base="licao" />
          <div className="pd-empurra" />
          <Botao bloco seta onClick={seguir}>
            {revisao ? "Rever as perguntas" : "Começar as perguntas"}
          </Botao>
        </>
      ) : (
        <>
          <h1 className="pd-cartao-titulo" style={{ fontSize: 24, lineHeight: "30px" }}>
            {pergunta.enunciado}
          </h1>
          {ordemAtual.map((i, posicao) => {
            const opcao = pergunta.opcoes[i];
            return (
              <div key={`${passo}-${i}`} className="app-quiz-alternativa">
                <QuizOpcao
                  letra={LETRAS[posicao] ?? String(posicao + 1)}
                  estado={estado(i)}
                  escolhida={resposta === i}
                  onClick={() => escolher(i)}
                >
                  {opcao.texto}
                </QuizOpcao>
                {respondida ? (
                  <div className="app-quiz-explicacao" data-estado={estado(i)}>
                    <TextoComCitacoes texto={opcao.explicacao} citacoes={licao.fontes} base={`p${passo}o${i}`} />
                  </div>
                ) : null}
              </div>
            );
          })}
          <div aria-live="polite">
            {respondida ? (
              <Cartao
                tom={resposta === pergunta.certa ? "ok" : "apoio"}
                titulo={resposta === pergunta.certa ? "Isso mesmo" : "Vale rever este ponto"}
              >
                <TextoComCitacoes texto={pergunta.feedback} citacoes={licao.fontes} base={`p${passo}`} />
                <CartoesDeFonte citacoes={fontesDe(pergunta.citacoes)} base={`p${passo}`} />
                {porque.tipo === "inicial" && !ciclo ? (
                  <Botao variante="secundario" onClick={perguntarPorque}>
                    Por quê?
                  </Botao>
                ) : null}
              </Cartao>
            ) : null}
            {porque.tipo === "carregando" ? (
              <p className="pd-apoio app-consultando" role="status">
                A Elpis está consultando as fontes…
              </p>
            ) : null}
            {porque.tipo === "erro" ? (
              <Cartao tom="alerta" titulo="Não consegui explicar agora">
                <p role="alert">{porque.mensagem}</p>
                <Botao variante="secundario" onClick={perguntarPorque}>
                  Tentar de novo
                </Botao>
              </Cartao>
            ) : null}
            {porque.tipo === "ok" ? (
              <Cartao titulo="A Elpis explica">
                <TextoComCitacoes texto={porque.resposta.texto} citacoes={porque.resposta.citacoes} base={`porque${passo}`} />
                <CartoesDeFonte citacoes={porque.resposta.citacoes} base={`porque${passo}`} />
              </Cartao>
            ) : null}
          </div>
          <div className="pd-empurra" />
          <Botao bloco seta desativado={!respondida && !revisao} onClick={seguir}>
            {passo < licao.perguntas.length ? "Seguir" : revisao ? "Voltar à trilha" : "Concluir lição"}
          </Botao>
        </>
      )}
    </div>
  );
}
