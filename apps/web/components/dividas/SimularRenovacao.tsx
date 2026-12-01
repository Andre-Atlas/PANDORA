"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { simularRenovacao } from "@/lib/api/cliente";
import type { Divida, SimulacaoDeRenovacao } from "@/lib/api/tipos";
import { centavosDeTexto, porcento, reais, textoDeCentavos } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Empréstimos com parcela fixa, em que o banco costuma oferecer troco para renovar. */
const RENOVAVEIS = new Set<Divida["modalidade"]>(["consignado_inss", "consignado", "credito_pessoal", "financiamento"]);

export const podeRenovar = (d: Divida) =>
  RENOVAVEIS.has(d.modalidade) && Boolean(d.parcela_mensal_centavos) && Boolean(d.parcelas_restantes);

/** A pessoa digita a proposta que recebeu; a API diz em reais quanto ela custa. Nada é gravado. */
export function SimularRenovacao({ divida }: { divida: Divida }) {
  const acao = useAcao();
  const [troco, setTroco] = useState("");
  const [parcelas, setParcelas] = useState("");
  const [parcela, setParcela] = useState(textoDeCentavos(divida.parcela_mensal_centavos));
  const [resultado, setResultado] = useState<SimulacaoDeRenovacao | null>(null);

  function simular(evento: FormEvent) {
    evento.preventDefault();
    setResultado(null);
    const recebido = centavosDeTexto(troco.trim());
    const mensal = centavosDeTexto(parcela.trim());
    const quantas = /^\d+$/.test(parcelas.trim()) ? Number(parcelas.trim()) : 0;
    if (recebido === null || recebido < 0) return acao.setErro("Informe o troco oferecido. Exemplo: 2.000,00.");
    if (quantas < 1 || quantas > 600) return acao.setErro("Informe o número de parcelas da proposta.");
    if (mensal === null || mensal <= 0) return acao.setErro("Informe o valor da nova parcela.");
    void acao.executar(async () => {
      setResultado(
        await simularRenovacao(divida.id, {
          troco_centavos: recebido,
          parcelas: quantas,
          parcela_mensal_centavos: mensal,
        }),
      );
    });
  }

  return (
    <details className="app-detalhes">
      <summary>Simular renovação com troco: {divida.credor}</summary>
      <form className="app-formulario" onSubmit={simular} aria-label={`Renovação de ${divida.credor}`} noValidate>
        <p className="pd-apoio">Copie a proposta que ofereceram. Nada é contratado nem gravado.</p>
        <Campo rotulo="Troco oferecido (R$)" inputMode="decimal" value={troco} onChange={(e) => setTroco(e.target.value)} />
        <Campo
          rotulo="Parcelas da proposta"
          inputMode="numeric"
          value={parcelas}
          onChange={(e) => setParcelas(e.target.value)}
        />
        <Campo rotulo="Nova parcela (R$)" inputMode="decimal" value={parcela} onChange={(e) => setParcela(e.target.value)} />
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Calculando…" : "Ver quanto custa"}</BotaoEnviar>
      </form>
      <div role="status" aria-live="polite">
        {resultado ? <Resultado r={resultado} /> : null}
      </div>
    </details>
  );
}

function Resultado({ r }: { r: SimulacaoDeRenovacao }) {
  const { SeloCalculado, BlocoCalculado } = usePandora();
  const aMais = r.a_mais_centavos;
  const custo = r.custo_alem_do_troco_centavos;
  return (
    <>
      <p>
        <strong>
          No total, você pagaria {reais(Math.abs(aMais))} {aMais >= 0 ? "a mais" : "a menos"} do que falta hoje.
        </strong>{" "}
        {custo > 0
          ? `Descontado o dinheiro que entra, são ${reais(custo)} de juros e encargos.`
          : "Contando o dinheiro que entra, a proposta não sai mais cara."}
      </p>
      {r.meses_a_mais > 0 ? (
        <p>
          A dívida terminaria {r.meses_a_mais} {r.meses_a_mais === 1 ? "mês" : "meses"} depois.
        </p>
      ) : null}
      {r.cet_do_troco_anual != null ? (
        <p>
          O dinheiro novo sairia a {porcento(r.cet_do_troco_anual)} ao ano
          {r.media_bcb_cet_anual != null
            ? `; a média do Banco Central para esse tipo é ${porcento(r.media_bcb_cet_anual)}`
            : ""}
          .
        </p>
      ) : null}
      <SeloCalculado />
      <p className="pd-apoio">Peça a proposta e o CET por escrito. A conta não inclui custos fora da parcela.</p>
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={r.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </>
  );
}
