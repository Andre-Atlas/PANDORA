"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao } from "@/components/useCarregar";
import { obterJurosPagos } from "@/lib/api/cliente";
import type { Divida, JurosPagos as Resultado } from "@/lib/api/tipos";
import { porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function fraseDosJuros(r: Resultado): string {
  const meses = r.meses === 1 ? "1 mês" : `${r.meses} meses`;
  const diminuiu =
    r.abatido_centavos === 0 ? "A dívida não diminuiu." : `A dívida diminuiu ${reais(r.abatido_centavos)}.`;
  return (
    `Em ${meses} você pagou ${reais(r.pago_centavos)}. Foram ${reais(r.juros_centavos)} só de juros, ` +
    `${porcento(r.percentual_do_emprestado)} do que você pegou emprestado. ${diminuiu}`
  );
}

/** A pessoa diz há quantos meses paga; a API faz a conta. Nada é gravado. */
export function JurosPagos({ divida }: { divida: Divida }) {
  const { SeloCalculado, BlocoCalculado } = usePandora();
  const acao = useAcao();
  const [meses, setMeses] = useState("");
  const [resultado, setResultado] = useState<Resultado | null>(null);

  if (!divida.parcela_mensal_centavos || !divida.saldo_original_centavos) {
    return (
      <p className="pd-apoio">
        Para ver quanto já foi só juros, edite a dívida e informe quanto pegou e quanto paga por mês.
      </p>
    );
  }

  function calcular(evento: FormEvent) {
    evento.preventDefault();
    const n = /^\d{1,3}$/.test(meses.trim()) ? Number(meses.trim()) : 0;
    if (n < 1 || n > 600) {
      acao.setErro("Informe há quantos meses você paga. Exemplo: 3.");
      return;
    }
    void acao.executar(async () => setResultado(await obterJurosPagos(divida.id, n)));
  }

  return (
    <details className="app-detalhes">
      <summary>Quanto já paguei de juros</summary>
      <form className="app-formulario" onSubmit={calcular} noValidate>
        <Campo
          rotulo="Há quantos meses você paga"
          inputMode="numeric"
          value={meses}
          onChange={(e) => {
            setMeses(e.target.value);
            setResultado(null);
          }}
        />
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Calculando…" : "Calcular"}</BotaoEnviar>
      </form>
      {resultado ? (
        <div role="status">
          <p>
            <strong>{fraseDosJuros(resultado)}</strong>
          </p>
          <Ouvir texto={fraseDosJuros(resultado)} />
          <SeloCalculado />
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={resultado.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </div>
      ) : null}
    </details>
  );
}
