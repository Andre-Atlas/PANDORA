"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { BotaoLink } from "@/components/BotaoLink";
import { aprenderMais, ErroApi, listarCiclos, listarEtapas } from "@/lib/api/cliente";
import type { CicloTrilha, EtapaTrilha } from "@/lib/api/tipos";
import { lerToken } from "@/lib/conta/sessao";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { comEstado, lerConcluidas, type EtapaComEstado } from "@/lib/trilha/progresso";
import { chaveDaLicao, licoesRespondidas } from "@/lib/trilha/respostas";

export const ROTA_LICAO = "/trilha/licao";

interface OpcoesDaRota {
  /** Lição de um ciclo do "Aprender mais". */
  ciclo?: string;
  /** Abre com as respostas guardadas, para rever. */
  rever?: boolean;
}

/** Endereço da lição de uma etapa. O id vai na query: a tela da lição busca o conteúdo na API. */
export function rotaDaLicao(licaoId: string, { ciclo, rever }: OpcoesDaRota = {}): string {
  const busca = new URLSearchParams({ id: licaoId });
  if (ciclo) busca.set("ciclo", ciclo);
  if (rever) busca.set("rever", "1");
  return `${ROTA_LICAO}?${busca.toString()}`;
}

/** Uma trilha na tela: a fixa (sem `ciclo`) ou um ciclo do "Aprender mais". */
interface Percurso {
  titulo: string;
  ciclo?: CicloTrilha;
  etapas: EtapaComEstado[];
}

type Situacao = { tipo: "carregando" } | { tipo: "erro"; mensagem: string } | { tipo: "pronta"; percursos: Percurso[] };

type Geracao = { tipo: "parada" } | { tipo: "gerando" } | { tipo: "erro"; mensagem: string };

const mensagemDe = (erro: unknown) => (erro instanceof ErroApi ? erro.message : "Algo deu errado. Tente de novo.");

const dataCurta = (iso: string) =>
  new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(iso));

/** As concluídas de um ciclo ficam guardadas como `ciclo/lição`. */
function percursoDoCiclo(ciclo: CicloTrilha, concluidas: string[]): Percurso {
  const doCiclo = concluidas.filter((c) => c.startsWith(`${ciclo.id}/`)).map((c) => c.slice(ciclo.id.length + 1));
  return { titulo: `Ciclo ${ciclo.numero} · ${dataCurta(ciclo.criado_em)}`, ciclo, etapas: comEstado(ciclo.etapas, doCiclo) };
}

function percursos(etapas: EtapaTrilha[], ciclos: CicloTrilha[]): Percurso[] {
  const concluidas = lerConcluidas();
  return [
    { titulo: "Trilha inicial", etapas: comEstado(etapas, concluidas) },
    ...ciclos.map((ciclo) => percursoDoCiclo(ciclo, concluidas)),
  ];
}

/**
 * Tela 5a da galeria. As etapas vêm da API (conteúdo gerado pelo RAG, com fontes).
 * O progresso e as respostas ficam neste navegador. Ao fim de um ciclo, "Aprender mais" pede lições novas,
 * escolhidas pelos dados da pessoa; os ciclos antigos continuam aqui para rever.
 */
export function Trilha() {
  const { CabecalhoMito, TrilhaCaminho, Cartao, Botao } = usePandora();
  const router = useRouter();
  const [situacao, setSituacao] = useState<Situacao>({ tipo: "carregando" });
  const [geracao, setGeracao] = useState<Geracao>({ tipo: "parada" });
  const [respondidas, setRespondidas] = useState<string[]>([]);
  const comConta = Boolean(lerToken());

  const [tentativa, setTentativa] = useState(0);
  const tentarDeNovo = () => {
    setSituacao({ tipo: "carregando" });
    setTentativa((n) => n + 1);
  };

  useEffect(() => {
    router.prefetch(ROTA_LICAO);
  }, [router]);

  useEffect(() => {
    const controle = new AbortController();
    // Sem conta, não há ciclos; se a lista falhar, a trilha fixa continua de pé.
    const ciclos = lerToken() ? listarCiclos(controle.signal).catch(() => [] as CicloTrilha[]) : Promise.resolve([]);
    Promise.all([listarEtapas(controle.signal), ciclos])
      .then(([etapas, doUsuario]) => {
        setRespondidas(licoesRespondidas());
        setSituacao({ tipo: "pronta", percursos: percursos(etapas, doUsuario) });
      })
      .catch((erro: unknown) => {
        if (controle.signal.aborted) return;
        setSituacao({ tipo: "erro", mensagem: mensagemDe(erro) });
      });
    return () => controle.abort();
  }, [tentativa]);

  if (situacao.tipo !== "pronta") {
    return (
      <>
        <CabecalhoMito titulo="Da caixa à esperança">
          <p className="pd-mito-sub">Sem prazo, no seu ritmo</p>
        </CabecalhoMito>
        <div className="pd-corpo">
          {situacao.tipo === "carregando" ? (
            <p className="pd-apoio app-consultando" role="status">
              Carregando a trilha…
            </p>
          ) : (
            <Cartao tom="alerta" titulo="Não consegui abrir a trilha">
              <p role="alert">{situacao.mensagem}</p>
              <Botao variante="secundario" onClick={tentarDeNovo}>
                Tentar de novo
              </Botao>
            </Cartao>
          )}
        </div>
      </>
    );
  }

  const todos = situacao.percursos;
  const atual = todos[todos.length - 1];
  const { etapas, ciclo } = atual;
  const feitas = etapas.filter((e) => e.estado === "feito").length;
  const proxima = etapas.find((e) => e.estado === "atual");
  const marco = etapas.find((e) => e.estado === "proximo" && e.marco);
  const opcoesDe = (p: Percurso) => ({ ciclo: p.ciclo?.id });

  function gerar() {
    setGeracao({ tipo: "gerando" });
    aprenderMais()
      .then((novo) => {
        setGeracao({ tipo: "parada" });
        setSituacao((s) =>
          s.tipo === "pronta" ? { tipo: "pronta", percursos: [...s.percursos, percursoDoCiclo(novo, [])] } : s,
        );
      })
      .catch((erro: unknown) => setGeracao({ tipo: "erro", mensagem: mensagemDe(erro) }));
  }

  // Lições que dá para rever: concluídas ou com alguma resposta guardada.
  const paraRever = todos
    .map((p) => ({
      percurso: p,
      etapas: p.etapas.filter(
        (e) => e.estado === "feito" || respondidas.includes(chaveDaLicao(e.licao_id, p.ciclo?.id)),
      ),
    }))
    .filter((g) => g.etapas.length > 0);

  return (
    <>
      <CabecalhoMito titulo="Da caixa à esperança">
        <p className="pd-mito-sub">
          {ciclo ? `${atual.titulo} · ` : ""}
          {feitas} de {etapas.length} etapas concluídas · sem prazo, no seu ritmo
        </p>
      </CabecalhoMito>
      <div className="pd-corpo pd-corpo-trilha">
        <TrilhaCaminho etapas={etapas} />
        {proxima ? (
          <Cartao sobre={`Etapa ${proxima.n} · cerca de 4 minutos`} titulo={proxima.t}>
            <p>Cada resposta vem com a fonte oficial. Você pode refazer qualquer lição quando quiser.</p>
            <Botao bloco seta onClick={() => router.push(rotaDaLicao(proxima.licao_id, opcoesDe(atual)))}>
              {feitas ? "Continuar lição" : "Começar lição"}
            </Botao>
          </Cartao>
        ) : (
          <Cartao tom="ok" titulo={ciclo ? "Ciclo concluído" : "Trilha concluída"}>
            <p>
              Você passou pelas {etapas.length} etapas. Pode rever qualquer lição quando quiser, com as suas respostas
              e as explicações.
            </p>
            {comConta ? (
              <>
                <p>Quer continuar? A Elpis monta lições novas pensando nas suas dívidas e nos seus gastos.</p>
                {geracao.tipo === "gerando" ? (
                  <p className="pd-apoio app-consultando" role="status">
                    Montando lições novas com as fontes oficiais… isso pode levar alguns minutos.
                  </p>
                ) : (
                  <Botao bloco seta onClick={gerar}>
                    Aprender mais
                  </Botao>
                )}
                {geracao.tipo === "erro" ? <p role="alert">{geracao.mensagem}</p> : null}
              </>
            ) : (
              <>
                <p>Entre na sua conta para receber lições novas pensadas para a sua situação.</p>
                <BotaoLink href="/entrar" seta>
                  Entrar para aprender mais
                </BotaoLink>
              </>
            )}
          </Cartao>
        )}
        {marco?.marco ? (
          <Cartao tom="apoio" marco sobre="Próximo marco" titulo={marco.marco.replace(/^Marco:\s*/, "")}>
            <p>
              Chega com a etapa {marco.n}, {marco.t}. Fica com você depois de conquistado.
            </p>
          </Cartao>
        ) : null}
        {paraRever.length ? (
          <Cartao titulo="Rever o que já respondi">
            {paraRever.map(({ percurso, etapas: daqui }) => (
              <section key={percurso.ciclo?.id ?? "inicial"} className="app-rever-grupo" aria-label={percurso.titulo}>
                <p className="pd-apoio" style={{ fontWeight: 700 }}>
                  {percurso.titulo}
                </p>
                {daqui.map((e) => (
                  <BotaoLink
                    key={e.licao_id}
                    variante="fantasma"
                    href={rotaDaLicao(e.licao_id, { ...opcoesDe(percurso), rever: true })}
                  >
                    {`Rever ${e.t}`}
                  </BotaoLink>
                ))}
              </section>
            ))}
          </Cartao>
        ) : null}
      </div>
    </>
  );
}
