"use client";

/* eslint-disable jsx-a11y/no-static-element-interactions, jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/click-events-have-key-events -- diálogo modal: Esc, setas, Enter e Tab são tratados no contêiner, e a pessoa navega pelo campo */

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { listarEtapas, listarTransacoes } from "@/lib/api/cliente";
import { NOME_DA_CATEGORIA } from "@/lib/api/categorias";
import type { Transacao } from "@/lib/api/tipos";
import { DESTINOS_DO_APP, EVENTO_ABRIR_BUSCA, GRUPOS_DA_BUSCA, filtrarDestinos, type Destino } from "@/lib/busca";
import { entregarAElpis } from "@/lib/elpis/entrega";
import { diaEMes, reais } from "@/lib/formato";
import { rotaDaLicao } from "../telas/Trilha";

const ESPERA_DA_DIGITACAO_MS = 250;
const MINIMO_PARA_TRANSACOES = 2;
const MAXIMO_DE_TELAS = 6;
const MAXIMO_DE_LICOES = 5;
const TRANSACOES_NA_BUSCA = 5;

type Transacoes =
  { tipo: "nenhuma" } | { tipo: "buscando" } | { tipo: "erro" } | { tipo: "pronto"; itens: Transacao[]; total: number };

type Opcao = {
  id: string;
  rotulo: string;
  detalhe?: string;
  grupo?: string;
  ir: () => void;
};

/**
 * Busca geral, aberta pela lupa da navegação ou por Ctrl/Cmd + K. Procura em telas e funções, nas
 * lições da Trilha e nas transações da pessoa; sem resposta, leva a pergunta para a Elpis.
 */
export function Busca() {
  const router = useRouter();
  const [aberta, setAberta] = useState(false);
  const [consulta, setConsulta] = useState("");
  const [ativa, setAtiva] = useState(0);
  const [licoes, setLicoes] = useState<Destino[] | null>(null);
  const [achadas, setAchadas] = useState<{ termo: string; resultado: Transacoes } | null>(null);
  const idBase = useId();
  const idLista = `${idBase}-lista`;
  const caixa = useRef<HTMLDivElement>(null);
  const campo = useRef<HTMLInputElement>(null);
  const voltarFoco = useRef<HTMLElement | null>(null);

  const abrir = useCallback(() => {
    voltarFoco.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setAberta(true);
  }, []);
  const fechar = useCallback(() => {
    setAberta(false);
    setConsulta("");
    setAtiva(0);
  }, []);

  // Ao abrir, o foco vai para o campo; ao fechar, volta para onde estava (a lupa, em geral).
  useEffect(() => {
    if (!aberta) return;
    campo.current?.focus();
    return () => voltarFoco.current?.focus();
  }, [aberta]);

  useEffect(() => {
    const aoPedir = () => abrir();
    const aoTeclar = (evento: globalThis.KeyboardEvent) => {
      if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === "k") {
        evento.preventDefault();
        if (aberta) fechar();
        else abrir();
      }
    };
    window.addEventListener(EVENTO_ABRIR_BUSCA, aoPedir);
    window.addEventListener("keydown", aoTeclar);
    return () => {
      window.removeEventListener(EVENTO_ABRIR_BUSCA, aoPedir);
      window.removeEventListener("keydown", aoTeclar);
    };
  }, [abrir, fechar, aberta]);

  // As lições vêm da API na primeira vez que a busca abre. Sem elas, a busca segue com o resto.
  useEffect(() => {
    if (!aberta || licoes !== null) return;
    const controle = new AbortController();
    listarEtapas(controle.signal).then(
      (etapas) =>
        setLicoes(
          etapas.map((etapa) => ({
            id: `licao-${etapa.licao_id}`,
            titulo: etapa.t,
            descricao: etapa.marco ?? "Lição da Trilha",
            rota: rotaDaLicao(etapa.licao_id),
            palavras: [],
            grupo: "licoes",
          })),
        ),
      () => undefined,
    );
    return () => controle.abort();
  }, [aberta, licoes]);

  const termo = consulta.trim();
  useEffect(() => {
    if (!aberta || termo.length < MINIMO_PARA_TRANSACOES) return;
    const controle = new AbortController();
    const espera = setTimeout(() => {
      listarTransacoes({ busca: termo, porPagina: TRANSACOES_NA_BUSCA }, controle.signal).then(
        (pagina) => setAchadas({ termo, resultado: { tipo: "pronto", itens: pagina.itens, total: pagina.total } }),
        () => {
          if (!controle.signal.aborted) setAchadas({ termo, resultado: { tipo: "erro" } });
        },
      );
    }, ESPERA_DA_DIGITACAO_MS);
    return () => {
      clearTimeout(espera);
      controle.abort();
    };
  }, [aberta, termo]);
  // Enquanto o que chegou é de outro texto, a busca atual ainda está em andamento.
  const transacoes: Transacoes =
    termo.length < MINIMO_PARA_TRANSACOES
      ? { tipo: "nenhuma" }
      : achadas?.termo === termo
        ? achadas.resultado
        : { tipo: "buscando" };

  const opcoes = useMemo<Opcao[]>(() => {
    const ir = (rota: string) => () => {
      fechar();
      router.push(rota);
    };
    const doDestino = (d: Destino): Opcao => ({
      id: d.id,
      rotulo: d.titulo,
      detalhe: d.descricao,
      grupo: GRUPOS_DA_BUSCA[d.grupo],
      ir: ir(d.rota),
    });
    const telas = filtrarDestinos(DESTINOS_DO_APP, termo).slice(0, MAXIMO_DE_TELAS).map(doDestino);
    const aprender = termo
      ? filtrarDestinos(licoes ?? [], termo)
          .slice(0, MAXIMO_DE_LICOES)
          .map(doDestino)
      : [];
    const lista = [...telas, ...aprender];
    if (termo) {
      lista.push({
        id: "perguntar-elpis",
        rotulo: `Perguntar à Elpis: “${termo}”`,
        detalhe: telas.length + aprender.length === 0 ? "Nada com esse nome. A Elpis pode ajudar." : undefined,
        grupo: "Não achou?",
        ir: () => {
          entregarAElpis({ tipo: "pergunta", texto: termo });
          fechar();
          router.push("/elpis");
        },
      });
    }
    return lista;
  }, [termo, licoes, fechar, router]);

  const indiceAtivo = Math.min(ativa, Math.max(opcoes.length - 1, 0));

  if (!aberta || typeof document === "undefined") return null;

  function aoTeclarNoDialogo(evento: KeyboardEvent<HTMLDivElement>) {
    if (evento.key === "Escape") {
      evento.preventDefault();
      fechar();
    } else if (evento.key === "ArrowDown" || evento.key === "ArrowUp") {
      evento.preventDefault();
      const passo = evento.key === "ArrowDown" ? 1 : -1;
      setAtiva((indiceAtivo + passo + opcoes.length) % Math.max(opcoes.length, 1));
    } else if (evento.key === "Enter" && evento.target === campo.current) {
      evento.preventDefault();
      opcoes[indiceAtivo]?.ir();
    } else if (evento.key === "Tab" && caixa.current) {
      // O foco fica dentro da busca enquanto ela está aberta.
      const focaveis = [...caixa.current.querySelectorAll<HTMLElement>("input, button:not([disabled])")];
      const primeiro = focaveis[0];
      const ultimo = focaveis[focaveis.length - 1];
      if (evento.shiftKey && document.activeElement === primeiro) {
        evento.preventDefault();
        ultimo?.focus();
      } else if (!evento.shiftKey && document.activeElement === ultimo) {
        evento.preventDefault();
        primeiro?.focus();
      }
    }
  }

  let grupoAnterior: string | undefined;
  return createPortal(
    <div
      className="app-busca-fundo"
      onMouseDown={(evento) => {
        if (evento.target === evento.currentTarget) fechar();
      }}
    >
      <div
        ref={caixa}
        className="app-busca"
        role="dialog"
        aria-modal="true"
        aria-label="Buscar no PANDORA"
        onKeyDown={aoTeclarNoDialogo}
      >
        <div className="app-busca-topo" role="search">
          <input
            ref={campo}
            className="app-busca-campo"
            type="text"
            role="combobox"
            aria-label="Buscar telas, lições e transações"
            aria-expanded
            aria-controls={idLista}
            aria-autocomplete="list"
            aria-activedescendant={opcoes[indiceAtivo] ? `${idBase}-${opcoes[indiceAtivo].id}` : undefined}
            placeholder="Buscar telas, lições e transações"
            autoComplete="off"
            spellCheck={false}
            maxLength={80}
            value={consulta}
            onChange={(evento) => {
              setConsulta(evento.target.value);
              setAtiva(0);
            }}
          />
          <button type="button" className="app-busca-fechar" onClick={fechar}>
            Fechar
          </button>
        </div>

        <div className="app-busca-corpo">
          <ul id={idLista} role="listbox" aria-label="Resultados" className="app-busca-lista">
            {opcoes.map((opcao, i) => {
              const cabecalho = opcao.grupo !== grupoAnterior ? opcao.grupo : undefined;
              grupoAnterior = opcao.grupo;
              return (
                <li key={opcao.id} role="presentation">
                  {cabecalho ? <p className="app-busca-grupo">{cabecalho}</p> : null}
                  <div
                    id={`${idBase}-${opcao.id}`}
                    role="option"
                    aria-selected={i === indiceAtivo}
                    className="app-busca-opcao"
                    tabIndex={-1}
                    onMouseMove={() => setAtiva(i)}
                    onClick={opcao.ir}
                  >
                    <span className="app-busca-titulo">{opcao.rotulo}</span>
                    {opcao.detalhe ? <span className="app-busca-detalhe">{opcao.detalhe}</span> : null}
                  </div>
                </li>
              );
            })}
          </ul>

          {termo.length >= MINIMO_PARA_TRANSACOES ? (
            <section aria-label="Suas transações" className="app-busca-transacoes">
              <p className="app-busca-grupo">Suas transações</p>
              {transacoes.tipo === "buscando" ? <p className="app-busca-detalhe">Procurando…</p> : null}
              {transacoes.tipo === "erro" ? (
                <p className="app-busca-detalhe" role="status">
                  Não consegui buscar nas transações agora.
                </p>
              ) : null}
              {transacoes.tipo === "pronto" && transacoes.itens.length === 0 ? (
                <p className="app-busca-detalhe">Nenhuma transação com esse nome.</p>
              ) : null}
              {transacoes.tipo === "pronto" && transacoes.itens.length > 0 ? (
                <>
                  <ul className="app-busca-linhas">
                    {transacoes.itens.map((t) => (
                      <li key={t.id} className="app-busca-transacao">
                        <span className="app-busca-titulo">{t.descricao_mascarada}</span>
                        <span className="app-busca-detalhe">
                          {diaEMes(t.data_hora)} · {NOME_DA_CATEGORIA[t.categoria]} · {reais(t.valor_centavos)}
                        </span>
                      </li>
                    ))}
                  </ul>
                  {transacoes.total > transacoes.itens.length ? (
                    <p className="app-busca-detalhe">
                      Mostrando {transacoes.itens.length} de {transacoes.total}. Escreva mais para afunilar.
                    </p>
                  ) : null}
                </>
              ) : null}
            </section>
          ) : null}
        </div>
      </div>
    </div>,
    document.body,
  );
}
