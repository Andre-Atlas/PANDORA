"use client";

import { useEffect, useRef, useState } from "react";
import { PedirContato } from "@/components/apoio/PedirContato";
import { BotaoConfirmado, Selecao } from "@/components/Campos";
import { useCrise } from "@/components/crise/CriseProvider";
import { LinkApoio } from "@/components/crise/LinkApoio";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { useGravador } from "@/components/useGravador";
import {
  apagarDiario,
  apagarRegistroDeHumor,
  autorizarDiario,
  listarConsentimentos,
  obterDiario,
  registrarConsentimento,
  registrarHumor,
  revogarConsentimento,
  sugerirPelaVoz,
} from "@/lib/api/cliente";
import type { CausaDoHumor, Diario, HumorEntrada, SugestaoDeHumor } from "@/lib/api/tipos";
import { dataCurta, dataEHora, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const HUMORES = [
  { nivel: 1, mascara: "mascara-1", nome: "No limite" },
  { nivel: 2, mascara: "mascara-2", nome: "Triste" },
  { nivel: 3, mascara: "mascara-3", nome: "Sereno" },
  { nivel: 4, mascara: "mascara-4", nome: "Tranquilo" },
  { nivel: 5, mascara: "mascara-5", nome: "Alegre" },
] as const;

function MascaraHumor({ mascara }: { mascara: (typeof HUMORES)[number]["mascara"] }) {
  return (
    <span className="app-humor-medalhao" aria-hidden="true">
      {/* eslint-disable-next-line @next/next/no-img-element -- ícones estáticos 64×64 com troca claro/escuro via CSS */}
      <img
        src={`/humores/${mascara}-claro.png`}
        alt=""
        width={64}
        height={64}
        loading="lazy"
        className="app-humor-icone app-humor-icone-claro"
      />
      {/* eslint-disable-next-line @next/next/no-img-element -- versão em figura vermelha para [data-theme="dark"] */}
      <img
        src={`/humores/${mascara}-escuro.png`}
        alt=""
        width={64}
        height={64}
        loading="lazy"
        className="app-humor-icone app-humor-icone-escuro"
      />
    </span>
  );
}

const CAUSAS: Record<CausaDoHumor, string> = {
  trabalho: "Trabalho",
  dinheiro: "Dinheiro",
  familia: "Família",
  saude: "Saúde",
  outro: "Outra coisa",
};

const nomeDoHumor = (nivel: number) => HUMORES.find((h) => h.nivel === nivel)?.nome ?? String(nivel);

/**
 * Diário de humor (RF15): como a pessoa se sentiu, por toque ou pela voz, e o que aconteceu junto
 * nas noites. Não há texto livre. O diário não vai à Elpis nem ao contato de confiança.
 */
export function DiarioDeHumor() {
  const { carga, recarregar, tentarDeNovo } = useCarregar(obterDiario);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Diário" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") return <Carregando texto="Abrindo o seu diário…" />;
  const diario = carga.dados;
  return (
    <>
      {diario.consentimento_ativo ? <ComoEstou onGuardado={recarregar} /> : <Autorizar onAutorizado={recarregar} />}
      {diario.consentimento_ativo ? <ANoite diario={diario} onAutorizado={recarregar} /> : null}
      {diario.registros.length > 0 || diario.consentimento_ativo ? (
        <Registros diario={diario} onMudou={recarregar} />
      ) : null}
      <div className="app-largura-toda">
        <LinkApoio />
      </div>
    </>
  );
}

function Autorizar({ onAutorizado }: { onAutorizado: () => void }) {
  const { Botao, Cartao } = usePandora();
  const acao = useAcao();
  return (
    <div className="app-largura-toda">
      <Cartao titulo="Como você está?">
      <p>
        Anote como você se sentiu, com um toque ou falando. Com alguns dias, o PANDORA compara os dias difíceis com os
        gastos da noite.
      </p>
      <p className="pd-apoio">
        É um dado sensível: fica só com você, não vai para a Elpis nem para o contato de confiança, e dá para apagar
        quando quiser.
      </p>
      <Erro>{acao.erro}</Erro>
      <Botao
        variante="secundario"
        desativado={acao.enviando}
        onClick={() =>
          void acao.executar(async () => {
            await autorizarDiario();
            onAutorizado();
          })
        }
      >
        Autorizar o diário
      </Botao>
      </Cartao>
    </div>
  );
}

function ComoEstou({ onGuardado }: { onGuardado: () => void }) {
  const { Botao, Cartao } = usePandora();
  const acao = useAcao();
  const { abrirCrise } = useCrise();
  const [humor, setHumor] = useState<number | null>(null);
  const [causa, setCausa] = useState<CausaDoHumor | "">("");
  const [pelaVoz, setPelaVoz] = useState(false);
  const [falando, setFalando] = useState(false);
  const [ouvido, setOuvido] = useState<SugestaoDeHumor | null>(null);
  const [guardado, setGuardado] = useState<number | null>(null);

  function escolher(nivel: number) {
    setHumor(nivel);
    setGuardado(null);
    acao.setErro(null);
  }

  const guardar = (registro: HumorEntrada) =>
    void acao.executar(async () => {
      await registrarHumor(registro);
      setGuardado(registro.humor);
      setHumor(null);
      setCausa("");
      setPelaVoz(false);
      setOuvido(null);
      onGuardado();
    });

  function ouvir(audio: File) {
    setFalando(false);
    void acao.executar(async () => {
      const sugestao = await sugerirPelaVoz(audio);
      if (sugestao.crise) {
        setOuvido(null);
        abrirCrise();
        return;
      }
      setOuvido(sugestao);
      setHumor(sugestao.humor ?? null);
      setCausa(sugestao.causa ?? "");
      setPelaVoz(true);
      setGuardado(null);
    });
  }

  return (
    <div className="app-largura-toda">
      <Cartao titulo="Como você está?">
      <div className="app-humores" role="group" aria-label="Como você está">
        {HUMORES.map((h) => (
          <button
            key={h.nivel}
            type="button"
            disabled={acao.enviando}
            aria-pressed={humor === h.nivel}
            className="app-humor"
            onClick={() => escolher(h.nivel)}
          >
            <MascaraHumor mascara={h.mascara} />
            {h.nome}
          </button>
        ))}
      </div>

      {ouvido ? (
        <p role="status">
          <span className="app-linha-propria">Ouvi: “{ouvido.transcricao}”</span>
          {ouvido.humor
            ? "Confira a opção marcada e toque em Guardar."
            : "Não entendi como você está: toque em uma opção."}
        </p>
      ) : null}

      {falando ? (
        <Gravacao onGravado={ouvir} onCancelar={() => setFalando(false)} />
      ) : (
        <Botao
          variante="fantasma"
          desativado={acao.enviando}
          onClick={() => {
            setOuvido(null);
            setGuardado(null);
            acao.setErro(null);
            setFalando(true);
          }}
        >
          Dizer em voz alta
        </Botao>
      )}

      {humor ? (
        <>
          <Selecao
            rotulo="O que pesou? (se quiser)"
            disabled={acao.enviando}
            value={causa}
            onChange={(e) => setCausa(e.target.value as CausaDoHumor | "")}
          >
            <option value="">Prefiro não marcar</option>
            {Object.entries(CAUSAS).map(([valor, nome]) => (
              <option key={valor} value={valor}>
                {nome}
              </option>
            ))}
          </Selecao>
          <Botao
            variante="secundario"
            desativado={acao.enviando}
            onClick={() => guardar({ humor, causa: causa || null, origem: pelaVoz ? "voz" : "toque" })}
          >
            Guardar
          </Botao>
        </>
      ) : null}

      <Erro>{acao.erro}</Erro>
      {acao.enviando ? <Carregando texto="Um instante…" /> : null}
      {guardado ? (
        <p role="status">
          Anotado: {nomeDoHumor(guardado).toLowerCase()}.
          {guardado === 1 ? " Se quiser conversar com alguém agora, há apoio aqui." : ""}
        </p>
      ) : null}
      {guardado === 1 ? (
        <>
          <LinkApoio />
          <PedirContato />
        </>
      ) : null}
      </Cartao>
    </div>
  );
}

function Gravacao({ onGravado, onCancelar }: { onGravado: (audio: File) => void; onCancelar: () => void }) {
  const { Botao, BotaoVoz } = usePandora();
  const caixa = useRef<HTMLDivElement>(null);
  const { gravando, erro, tempo, terminar } = useGravador({
    onGravado,
    nome: "diario",
    semGravacao: "Este navegador não grava áudio. Toque em uma das opções.",
    dicaSemEnderecoSeguro: "Ou toque em uma das opções.",
  });

  useEffect(() => {
    caixa.current?.focus();
  }, []);

  return (
    <div className="app-gravacao" role="group" aria-label="Gravação do diário" ref={caixa} tabIndex={-1}>
      <p role="status">{erro ? "Não deu para gravar" : gravando ? "Estou ouvindo." : "Preparando o microfone…"}</p>
      <Erro>{erro}</Erro>
      {gravando ? (
        <>
          <p className="pd-apoio">Ouvindo · {tempo}. Toque no botão para terminar. A gravação não é guardada.</p>
          <BotaoVoz ativo onClick={terminar} />
        </>
      ) : null}
      <Botao variante="fantasma" onClick={onCancelar}>
        Cancelar
      </Botao>
    </div>
  );
}

function ANoite({ diario, onAutorizado }: { diario: Diario; onAutorizado: () => void }) {
  const { Botao, Cartao, BlocoCalculado } = usePandora();
  const acao = useAcao();
  const c = diario.comparacao;

  return (
    <Cartao titulo="O que aconteceu junto">
      {c ? (
        <>
          <p>
            Nos dias difíceis, você gastou em média <strong>{reais(c.dificeis.media_centavos)}</strong> à noite (
            {c.dificeis.dias_com_gasto} de {c.dificeis.dias} noites com gasto). Nos outros dias, a média foi{" "}
            <strong>{reais(c.outros.media_centavos)}</strong> ({c.outros.dias_com_gasto} de {c.outros.dias}).
          </p>
          {c.causas.length > 0 ? (
            <p>
              O que você mais marcou nos dias difíceis:{" "}
              {c.causas.map((i) => `${CAUSAS[i.causa].toLowerCase()} (${i.dias})`).join(", ")}.
            </p>
          ) : null}
          <p className="pd-apoio">
            De {dataCurta(c.desde)} a {dataCurta(c.ate)}. Isso mostra o que aconteceu junto, não prova que uma coisa
            causa a outra.
          </p>
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={c.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </>
      ) : diario.falta_autorizar_extratos ? (
        <>
          <p>Para comparar com os gastos da noite, o PANDORA precisa da sua autorização para usar os seus extratos.</p>
          <Erro>{acao.erro}</Erro>
          <Botao
            variante="secundario"
            desativado={acao.enviando}
            onClick={() =>
              void acao.executar(async () => {
                await registrarConsentimento();
                onAutorizado();
              })
            }
          >
            Autorizar o uso dos meus dados
          </Botao>
        </>
      ) : (
        <p className="pd-apoio">
          A comparação aparece com {diario.dias_minimos} dias difíceis e {diario.dias_minimos} dos outros, em datas que
          estejam no extrato com hora. Até agora: {diario.dias_dificeis ?? 0} e {diario.outros_dias ?? 0}.
        </p>
      )}
    </Cartao>
  );
}

function Registros({ diario, onMudou }: { diario: Diario; onMudou: () => void }) {
  const { Cartao } = usePandora();
  const acao = useAcao();
  const agir = (pedido: () => Promise<unknown>) =>
    void acao.executar(async () => {
      await pedido();
      onMudou();
    });

  return (
    <Cartao titulo="Seus registros">
      <Erro>{acao.erro}</Erro>
      {diario.registros.length === 0 ? <p className="pd-apoio">Nada anotado ainda.</p> : null}
      {diario.registros.length > 0 ? (
        <details className="app-detalhes">
          <summary>Ver os registros ({diario.registros.length})</summary>
          <ul className="app-contatos">
            {diario.registros.map((r) => (
              <li key={r.id}>
                <p>
                  <strong>{nomeDoHumor(r.humor)}</strong>
                  {r.causa ? ` · ${CAUSAS[r.causa]}` : ""}
                  <span className="pd-apoio app-linha-propria">
                    {dataEHora(r.registrado_em)}
                    {r.origem === "voz" ? ", pela voz" : ""}
                  </span>
                </p>
                <BotaoConfirmado
                  rotulo={`Apagar o registro de ${dataEHora(r.registrado_em)}`}
                  pergunta="Apagar este registro?"
                  confirmar="Apagar"
                  desativado={acao.enviando}
                  onConfirmar={() => agir(() => apagarRegistroDeHumor(r.id))}
                />
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {diario.registros.length > 0 ? (
        <BotaoConfirmado
          rotulo="Apagar o diário inteiro"
          pergunta="Apagar todos os registros? Não dá para desfazer."
          confirmar="Apagar tudo"
          desativado={acao.enviando}
          onConfirmar={() => agir(apagarDiario)}
        />
      ) : null}
      {diario.consentimento_ativo ? (
        <BotaoConfirmado
          rotulo="Parar de usar o diário"
          pergunta="Parar agora? Nada novo é anotado nem comparado. O que já existe continua aqui até você apagar."
          confirmar="Parar"
          desativado={acao.enviando}
          onConfirmar={() =>
            agir(async () => {
              const todos = await listarConsentimentos();
              for (const c of todos.filter((x) => x.ativo && x.finalidade === "diario_de_humor")) {
                await revogarConsentimento(c.id);
              }
            })
          }
        />
      ) : null}
    </Cartao>
  );
}
