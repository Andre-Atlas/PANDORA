"use client";

import { useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { alterarMeta, criarMeta, listarMetas, removerMeta } from "@/lib/api/cliente";
import type { Meta } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, reais, textoDeCentavos } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** As metas que a pessoa criou (RF13). Quanto falta e quanto por mês vêm da API. */
export function MinhasMetas() {
  const { Cartao } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarMetas);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Suas metas" onTentar={tentarDeNovo} />;
  return (
    <Cartao titulo="Suas metas">
      {carga.tipo === "carregando" ? <Carregando texto="Buscando as metas…" /> : null}
      {carga.tipo === "pronto" ? (
        <>
          {carga.dados.length === 0 ? <p className="pd-apoio">Nenhuma meta ainda.</p> : null}
          <ul className="pd-lista">
            {carga.dados.map((meta) => (
              <LinhaDaMeta key={meta.id} meta={meta} onMudou={recarregar} />
            ))}
          </ul>
          <NovaMeta onCriada={recarregar} />
        </>
      ) : null}
    </Cartao>
  );
}

function LinhaDaMeta({ meta, onMudou }: { meta: Meta; onMudou: () => void }) {
  const acao = useAcao();
  const [guardado, setGuardado] = useState(() => textoDeCentavos(meta.guardado_centavos));

  function atualizar(evento: FormEvent) {
    evento.preventDefault();
    const centavos = centavosDeTexto(guardado.trim());
    if (centavos === null || centavos < 0) {
      acao.setErro("Confira o valor guardado.");
      return;
    }
    void acao.executar(async () => {
      await alterarMeta(meta.id, { guardado_centavos: centavos });
      onMudou();
    });
  }

  return (
    <li className="app-conexao">
      <span className="pd-lista-texto">
        <strong>{meta.nome}</strong>
        <span className="pd-apoio app-linha-propria">
          Alvo de {reais(meta.alvo_centavos)}
          {meta.prazo ? ` até ${dataCurta(meta.prazo)}` : ""}
        </span>
        <span className="app-linha-propria">
          {meta.falta_centavos > 0 ? `Faltam ${reais(meta.falta_centavos)}` : "Meta alcançada"}
          {meta.aporte_mensal_necessario_centavos
            ? `, ${reais(meta.aporte_mensal_necessario_centavos)} por mês`
            : ""}
        </span>
      </span>
      <form className="app-formulario" onSubmit={atualizar} aria-label={`Atualizar ${meta.nome}`} noValidate>
        <Campo
          rotulo={`Guardado para ${meta.nome} (R$)`}
          inputMode="decimal"
          value={guardado}
          onChange={(e) => setGuardado(e.target.value)}
        />
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>Atualizar</BotaoEnviar>
      </form>
      <div className="app-acoes">
        <BotaoConfirmado
          rotulo={`Apagar ${meta.nome}`}
          pergunta={`Apagar a meta ${meta.nome}?`}
          confirmar="Apagar"
          desativado={acao.enviando}
          onConfirmar={() =>
            void acao.executar(async () => {
              await removerMeta(meta.id);
              onMudou();
            })
          }
        />
      </div>
    </li>
  );
}

function NovaMeta({ onCriada }: { onCriada: () => void }) {
  const acao = useAcao();
  const vazia = { nome: "", alvo: "", prazo: "" };
  const [campos, setCampos] = useState(vazia);
  const mudar = (campo: keyof typeof vazia) => (e: { target: { value: string } }) =>
    setCampos((atual) => ({ ...atual, [campo]: e.target.value }));

  function criar(evento: FormEvent) {
    evento.preventDefault();
    const nome = campos.nome.trim();
    const alvo = centavosDeTexto(campos.alvo.trim());
    if (!nome || alvo === null || alvo <= 0) {
      acao.setErro("Dê um nome à meta e um valor maior que zero.");
      return;
    }
    void acao.executar(async () => {
      await criarMeta({ nome, alvo_centavos: alvo, guardado_centavos: 0, prazo: campos.prazo || null });
      setCampos(vazia);
      onCriada();
    });
  }

  return (
    <form className="app-formulario" onSubmit={criar} aria-label="Nova meta" noValidate>
      <h3 className="app-subtitulo">Nova meta</h3>
      <Campo rotulo="Nome da meta" maxLength={80} value={campos.nome} onChange={mudar("nome")} />
      <Campo rotulo="Quanto quer juntar (R$)" inputMode="decimal" value={campos.alvo} onChange={mudar("alvo")} />
      <Campo rotulo="Até quando (opcional)" type="date" value={campos.prazo} onChange={mudar("prazo")} />
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>Criar meta</BotaoEnviar>
    </form>
  );
}
