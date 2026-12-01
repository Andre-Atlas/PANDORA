"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro, Falha } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { atualizarPerfil, obterEnvelopes } from "@/lib/api/cliente";
import type { Envelope, OrcamentoEmEnvelopes } from "@/lib/api/tipos";
import { centavosDeTexto, reais, textoDeCentavos } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Emblemas em figura negra, grandes, para reconhecer o envelope sem precisar ler. */
const EMBLEMAS_DOS_ENVELOPES = {
  alimentacao: "trigo",
  agua_e_luz: "raio",
  gas: "tripe",
  escola: "coruja",
  transporte: "roda",
  moradia: "casa",
  saude: "asclepio",
  outros: "cesto",
} as const satisfies Record<Envelope, string>;
const TAMANHO_DO_EMBLEMA = 64;

/** O texto lido em voz alta: só repete os números da API. */
export function fraseDosEnvelopes(r: OrcamentoEmEnvelopes): string {
  const separados = r.envelopes
    .filter((e) => e.valor_centavos != null)
    .map((e) => `${e.nome}: ${reais(e.valor_centavos as number)}`);
  const sobra =
    r.sobra_centavos >= 0
      ? `Depois disso sobram ${reais(r.sobra_centavos)}.`
      : `Faltam ${reais(-r.sobra_centavos)} para o essencial.`;
  const primeira = r.dividas[0];
  return [
    `Entram ${reais(r.renda_centavos)} por mês. Primeiro separe o que é para viver, ` +
      `${reais(r.essenciais_centavos)}.`,
    separados.length ? `${separados.join(". ")}.` : "",
    sobra,
    primeira ? `A primeira dívida a pagar é ${primeira.credor}. ${primeira.motivo}.` : "",
    ...r.fora_do_plano.map((f) => `${f.credor}: fora do plano. ${f.orientacao}`),
  ]
    .filter(Boolean)
    .join(" ");
}

/**
 * Orçamento em envelopes: primeiro o que é para viver, depois as dívidas na ordem do plano. A pessoa pode
 * informar o que gasta em dinheiro; a API refaz a conta.
 */
export function Envelopes({ onMudanca }: { onMudanca: () => void }) {
  const { carga, recarregar, tentarDeNovo } = useCarregar(obterEnvelopes);
  // Sem renda conhecida o cartão não aparece: o plano, logo acima, já diz o que falta.
  if (carga.tipo === "carregando") return null;
  if (carga.tipo === "erro")
    return carga.erro.status === 409 ? null : (
      <Falha erro={carga.erro} titulo="Não consegui montar os envelopes" onTentar={tentarDeNovo} />
    );
  return (
    <Cartela
      orcamento={carga.dados}
      onSalvo={() => {
        recarregar();
        onMudanca();
      }}
    />
  );
}

function Cartela({ orcamento: r, onSalvo }: { orcamento: OrcamentoEmEnvelopes; onSalvo: () => void }) {
  const { Brasao, Cartao, SeloCalculado, BlocoCalculado } = usePandora();
  return (
    <Cartao sobre="Antes de qualquer dívida" titulo="Envelopes do mês">
      <ul className="app-envelopes">
        {r.envelopes.map((e) => (
          <li key={e.envelope}>
            <Brasao emblema={EMBLEMAS_DOS_ENVELOPES[e.envelope]} estado="atual" tamanho={TAMANHO_DO_EMBLEMA} />
            <span className="pd-lista-texto">{e.nome}</span>
            {e.valor_centavos == null ? (
              <span className="pd-apoio">sem lançamento</span>
            ) : (
              <strong className="pd-num">{reais(e.valor_centavos)}</strong>
            )}
          </li>
        ))}
        {r.nao_distribuido_centavos > 0 ? (
          <li>
            <Brasao emblema={EMBLEMAS_DOS_ENVELOPES.outros} estado="atual" tamanho={TAMANHO_DO_EMBLEMA} />
            <span className="pd-lista-texto">Ainda sem envelope</span>
            <strong className="pd-num">{reais(r.nao_distribuido_centavos)}</strong>
          </li>
        ) : null}
      </ul>
      <ul className="pd-lista">
        <li>
          <span className="pd-lista-texto">Entra por mês</span>
          <strong className="pd-num">{reais(r.renda_centavos)}</strong>
        </li>
        <li>
          <span className="pd-lista-texto">Para viver</span>
          <strong className="pd-num">{reais(r.essenciais_centavos)}</strong>
        </li>
        <li>
          <span className="pd-lista-texto">{r.sobra_centavos >= 0 ? "Sobra para dívidas" : "Falta para viver"}</span>
          <strong className="pd-num">{reais(Math.abs(r.sobra_centavos))}</strong>
        </li>
      </ul>
      {r.dividas.length > 0 ? (
        <>
          <p>
            <strong>O que pagar primeiro</strong>
          </p>
          <ol>
            {r.dividas.map((d) => (
              <li key={d.divida_id}>
                {d.credor}: <strong className="pd-num">{reais(d.pagar_centavos)}</strong> no primeiro mês. {d.motivo}.
              </li>
            ))}
          </ol>
        </>
      ) : null}
      {r.fora_do_plano.map((f) => (
        <p key={f.divida_id}>
          <strong>{f.credor}</strong> fica fora do plano
          {f.pago_hoje_centavos ? `; os ${reais(f.pago_hoje_centavos)} pagos por mês ficam separados` : ""}.{" "}
          {f.orientacao} <a href="tel:190">Ligar 190</a>
        </p>
      ))}
      <Ouvir texto={fraseDosEnvelopes(r)} rotulo="Ouvir o orçamento" />
      <Ajuste orcamento={r} onSalvo={onSalvo} />
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={r.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </Cartao>
  );
}

/** Campo em branco volta para a média do extrato. */
function Ajuste({ orcamento, onSalvo }: { orcamento: OrcamentoEmEnvelopes; onSalvo: () => void }) {
  const acao = useAcao();
  const [campos, setCampos] = useState<Partial<Record<Envelope, string>>>(() =>
    Object.fromEntries(orcamento.envelopes.map((e) => [e.envelope, textoDeCentavos(e.informado_centavos)])),
  );

  function salvar(evento: FormEvent) {
    evento.preventDefault();
    const informados: Partial<Record<Envelope, number>> = {};
    for (const e of orcamento.envelopes) {
      const limpo = (campos[e.envelope] ?? "").trim();
      if (!limpo) continue;
      const centavos = centavosDeTexto(limpo);
      if (centavos === null || centavos < 0) {
        acao.setErro(`Confira o valor de ${e.nome}. Exemplo: 120,00.`);
        return;
      }
      informados[e.envelope] = centavos;
    }
    void acao.executar(async () => {
      await atualizarPerfil({ envelopes: Object.keys(informados).length ? informados : null });
      onSalvo();
    });
  }

  return (
    <details className="app-detalhes">
      <summary>Ajustar os valores</summary>
      <form className="app-formulario" onSubmit={salvar} aria-label="Ajustar envelopes" noValidate>
        <p className="pd-apoio">
          Informe o que você paga em dinheiro ou por outra conta. Em branco, vale a média do extrato.
        </p>
        {orcamento.envelopes.map((e) => (
          <Campo
            key={e.envelope}
            rotulo={`${e.nome} por mês (R$)`}
            dica={e.no_extrato_centavos == null ? undefined : `No extrato: ${reais(e.no_extrato_centavos)}`}
            inputMode="decimal"
            value={campos[e.envelope] ?? ""}
            onChange={(evento) => setCampos((atual) => ({ ...atual, [e.envelope]: evento.target.value }))}
          />
        ))}
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Salvando…" : "Salvar envelopes"}</BotaoEnviar>
      </form>
    </details>
  );
}
