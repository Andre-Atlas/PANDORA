"use client";

import { useEffect, useRef, useState } from "react";
import { comoErroApi } from "@/components/useCarregar";
import { CATEGORIAS, NOME_DA_CATEGORIA } from "@/lib/api/categorias";
import { corrigirCategoria, listarTransacoes } from "@/lib/api/cliente";
import type { Categoria, Transacao } from "@/lib/api/tipos";
import { dataCurta, diaEMes, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Quantas pendências aparecem antes de "Ver mais". */
const VISIVEIS_REVISAO = 5;

type EstadoRevisao = {
  carregado: boolean;
  itens: Transacao[];
  total: number;
};

type FocoPendente = {
  id: string;
  tipo: "botao" | "seletor";
};

function eCategoria(valor: string): valor is Categoria {
  return (CATEGORIAS as readonly string[]).includes(valor);
}

function formatarDataRevisao(dataIso: string, anoAtual: number): string {
  const ano = Number(dataIso.slice(0, 4));
  return ano === anoAtual ? diaEMes(dataIso) : dataCurta(dataIso);
}

/**
 * Cartão "Para revisar": lista transações com baixa confiança do modelo para
 * confirmação em 1 toque ou troca de categoria. Some por completo quando zera.
 */
export function ParaRevisar({
  atualizacao,
  onCorrigida,
  onCarregada,
  onZerada,
}: {
  atualizacao: number;
  onCorrigida: () => void;
  onCarregada?: (total: number) => void;
  onZerada: (anuncio: string) => void;
}) {
  const { Cartao, Botao, Icone } = usePandora();
  const [estado, setEstado] = useState<EstadoRevisao>({ carregado: false, itens: [], total: 0 });
  const [mostrarTodas, setMostrarTodas] = useState(false);
  const [salvandoIds, setSalvandoIds] = useState<Record<string, boolean>>({});
  const [escolhas, setEscolhas] = useState<Record<string, Categoria>>({});
  const [errosPorId, setErrosPorId] = useState<Record<string, string>>({});
  const [aviso, setAviso] = useState<string | null>(null);

  const botoesRef = useRef(new Map<string, HTMLButtonElement>());
  const seletoresRef = useRef(new Map<string, HTMLSelectElement>());
  const focoPendenteRef = useRef<FocoPendente | null>(null);
  const salvandoRef = useRef(false);
  const abortSalvarRef = useRef<AbortController | null>(null);
  const reqSeqRef = useRef(0);
  const onCarregadaRef = useRef(onCarregada);

  useEffect(() => {
    onCarregadaRef.current = onCarregada;
  }, [onCarregada]);

  useEffect(() => {
    return () => {
      abortSalvarRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const seq = ++reqSeqRef.current;
    const controlador = new AbortController();
    listarTransacoes({ paraRevisar: true, porPagina: 200 }, controlador.signal).then(
      (pagina) => {
        if (controlador.signal.aborted || seq !== reqSeqRef.current) return;
        setEstado({
          carregado: true,
          itens: pagina.itens,
          total: pagina.total,
        });
        if (pagina.total > 0) {
          onCarregadaRef.current?.(pagina.total);
        }
      },
      () => {
        if (controlador.signal.aborted || seq !== reqSeqRef.current) return;
      },
    );
    return () => controlador.abort();
  }, [atualizacao]);

  useEffect(() => {
    const pendente = focoPendenteRef.current;
    if (!pendente) return;
    focoPendenteRef.current = null;
    const alvo =
      pendente.tipo === "botao"
        ? botoesRef.current.get(pendente.id)
        : seletoresRef.current.get(pendente.id);
    alvo?.focus();
  }, [estado.itens, errosPorId]);

  if (!estado.carregado || estado.total === 0 || estado.itens.length === 0) {
    return null;
  }

  const anoAtual = new Date().getFullYear();
  const visiveis = mostrarTodas ? estado.itens : estado.itens.slice(0, VISIVEIS_REVISAO);
  const restantes = Math.max(0, estado.total - VISIVEIS_REVISAO);
  const bloqueado = Object.values(salvandoIds).some(Boolean);

  async function salvar(
    transacao: Transacao,
    categoria: Categoria,
    acao: "confirmar" | "trocar",
    indice: number,
  ) {
    if (salvandoRef.current) return;
    salvandoRef.current = true;
    const controlador = new AbortController();
    abortSalvarRef.current = controlador;

    const totalAntes = estado.total;
    const tipoFoco: FocoPendente["tipo"] = acao === "confirmar" ? "botao" : "seletor";
    setSalvandoIds((atual) => ({ ...atual, [transacao.id]: true }));
    if (acao === "trocar") {
      setEscolhas((atual) => ({ ...atual, [transacao.id]: categoria }));
    }
    setErrosPorId((atual) => {
      const resto = { ...atual };
      delete resto[transacao.id];
      return resto;
    });
    setAviso(null);

    try {
      try {
        await corrigirCategoria(transacao.id, categoria, controlador.signal);
      } catch (erro) {
        if (controlador.signal.aborted) return;
        setSalvandoIds((atual) => {
          const resto = { ...atual };
          delete resto[transacao.id];
          return resto;
        });
        setEscolhas((atual) => {
          const resto = { ...atual };
          delete resto[transacao.id];
          return resto;
        });
        setErrosPorId((atual) => ({
          ...atual,
          [transacao.id]: `Não consegui salvar agora. Nada mudou — tente de novo. ${comoErroApi(erro).message}`,
        }));
        focoPendenteRef.current = { id: transacao.id, tipo: tipoFoco };
        return;
      }

      const nomeCat = NOME_DA_CATEGORIA[categoria];
      const desc = transacao.descricao_mascarada;

      try {
        const seq = ++reqSeqRef.current;
        const novaPagina = await listarTransacoes({ paraRevisar: true, porPagina: 200 }, controlador.signal);
        if (controlador.signal.aborted || seq !== reqSeqRef.current) return;

        const novosItens = novaPagina.itens;
        const propagados = Math.max(0, totalAntes - novaPagina.total - 1);

        setSalvandoIds((atual) => {
          const resto = { ...atual };
          delete resto[transacao.id];
          return resto;
        });
        setEscolhas((atual) => {
          const resto = { ...atual };
          delete resto[transacao.id];
          return resto;
        });

        const msgStatus =
          propagados > 0
            ? acao === "confirmar"
              ? `${desc} e mais ${propagados} parecido(s): confirmados em ${nomeCat}.`
              : `${desc} e mais ${propagados} parecido(s): atualizados para ${nomeCat}.`
            : acao === "confirmar"
              ? `${desc}: confirmada em ${nomeCat}.`
              : `${desc}: agora em ${nomeCat}.`;

        if (novaPagina.total === 0 || novosItens.length === 0) {
          setEstado({ carregado: true, itens: [], total: 0 });
          onCorrigida();
          onZerada(`${msgStatus} Tudo revisado por aqui.`);
          return;
        }

        const novosVisiveis = mostrarTodas ? novosItens : novosItens.slice(0, VISIVEIS_REVISAO);
        const proximo = novosVisiveis[Math.min(indice, novosVisiveis.length - 1)];

        setEstado({ carregado: true, itens: novosItens, total: novaPagina.total });
        setAviso(msgStatus);
        if (proximo) {
          focoPendenteRef.current = { id: proximo.id, tipo: tipoFoco };
        }
        onCorrigida();
      } catch {
        if (controlador.signal.aborted) return;

        const novosItens = estado.itens.filter((item) => item.id !== transacao.id);
        const novoTotal = Math.max(0, estado.total - 1);

        setSalvandoIds((atual) => {
          const resto = { ...atual };
          delete resto[transacao.id];
          return resto;
        });
        setEscolhas((atual) => {
          const resto = { ...atual };
          delete resto[transacao.id];
          return resto;
        });

        const msgSalvo = `${desc}: ${acao === "confirmar" ? "confirmada em" : "agora em"} ${nomeCat}.`;

        if (novoTotal === 0 || novosItens.length === 0) {
          setEstado({ carregado: true, itens: [], total: 0 });
          onCorrigida();
          onZerada(`${msgSalvo} Tudo revisado por aqui.`);
          return;
        }

        const novosVisiveis = mostrarTodas ? novosItens : novosItens.slice(0, VISIVEIS_REVISAO);
        const proximo = novosVisiveis[Math.min(indice, novosVisiveis.length - 1)];

        setEstado({ carregado: true, itens: novosItens, total: novoTotal });
        setAviso(`${msgSalvo} Não consegui atualizar a lista agora; tente recarregar em instantes.`);
        if (proximo) {
          focoPendenteRef.current = { id: proximo.id, tipo: tipoFoco };
        }
        onCorrigida();
      }
    } finally {
      salvandoRef.current = false;
      if (abortSalvarRef.current === controlador) {
        abortSalvarRef.current = null;
      }
    }
  }

  return (
    <Cartao
      sobre={estado.total === 1 ? "1 lançamento para conferir" : `${estado.total} lançamentos para conferir`}
      titulo="Para revisar"
    >
      <p className="pd-apoio">
        Ainda não tenho certeza sobre estas categorias. Confirme em um toque ou escolha outra — o Raio-X se refaz na
        hora.
      </p>
      <ul className="app-transacoes">
        {visiveis.map((t, indice) => {
          const salvando = Boolean(salvandoIds[t.id]);
          const desabilitado = salvando || bloqueado;
          const nomeCategoria = NOME_DA_CATEGORIA[t.categoria];
          const dataFormatada = formatarDataRevisao(t.data_hora, anoAtual);
          const valorFormatado = reais(t.valor_centavos);
          const erroLinha = errosPorId[t.id];
          const erroId = erroLinha ? `revisao-erro-${t.id}` : undefined;

          return (
            <li key={t.id} className="app-transacao" aria-busy={salvando ? "true" : undefined}>
              <div className="app-transacao-texto">
                <span>{t.descricao_mascarada}</span>
                <span className="pd-apoio">{dataFormatada}</span>
              </div>
              <strong className="pd-num app-transacao-valor">{valorFormatado}</strong>
              <div className="app-revisar-acoes">
                <button
                  ref={(el) => {
                    if (el) botoesRef.current.set(t.id, el);
                    else botoesRef.current.delete(t.id);
                  }}
                  type="button"
                  className="pd-botao pd-botao-secundario app-revisar-confirmar"
                  aria-disabled={desabilitado}
                  aria-describedby={erroId}
                  aria-label={
                    salvando
                      ? `Salvando ${nomeCategoria} para ${t.descricao_mascarada}, ${dataFormatada}, ${valorFormatado}`
                      : `Confirmar ${nomeCategoria} para ${t.descricao_mascarada}, ${dataFormatada}, ${valorFormatado}`
                  }
                  onClick={() => {
                    if (desabilitado || salvandoRef.current) return;
                    void salvar(t, t.categoria, "confirmar", indice);
                  }}
                >
                  <Icone nome="check" tamanho={20} />
                  <span>{salvando ? "Salvando…" : `Confirmar ${nomeCategoria}`}</span>
                </button>
                <select
                  ref={(el) => {
                    if (el) seletoresRef.current.set(t.id, el);
                    else seletoresRef.current.delete(t.id);
                  }}
                  className="app-campo app-revisar-seletor"
                  aria-disabled={desabilitado}
                  aria-describedby={erroId}
                  aria-label={`Trocar categoria de ${t.descricao_mascarada}, ${dataFormatada}, ${valorFormatado}`}
                  value={escolhas[t.id] ?? ""}
                  onChange={(e) => {
                    if (desabilitado || salvandoRef.current) return;
                    const valor = e.target.value;
                    if (!eCategoria(valor)) return;
                    void salvar(t, valor, "trocar", indice);
                  }}
                >
                  <option value="" disabled>
                    Trocar categoria
                  </option>
                  {CATEGORIAS.map((c) => (
                    <option key={c} value={c}>
                      {NOME_DA_CATEGORIA[c]}
                    </option>
                  ))}
                </select>
              </div>
              {erroLinha ? (
                <p id={erroId} role="alert" className="app-erro app-revisar-linha-erro">
                  {erroLinha}
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
      <p role="status" className={aviso ? "pd-apoio" : "pd-oculto"}>
        {aviso ?? ""}
      </p>
      {estado.itens.length > VISIVEIS_REVISAO ? (
        <Botao variante="fantasma" onClick={() => setMostrarTodas((m) => !m)}>
          {mostrarTodas ? "Mostrar menos pendências" : `Ver mais ${restantes} (${estado.total} no total)`}
        </Botao>
      ) : null}
    </Cartao>
  );
}
