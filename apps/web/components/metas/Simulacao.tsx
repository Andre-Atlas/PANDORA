"use client";

import { useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { simularReserva } from "@/lib/api/cliente";
import type { Simulacao as Resultado } from "@/lib/api/tipos";
import { centavosDeTexto, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const PRAZOS = [6, 12, 24, 60];

/** Simulador educativo com as séries do Banco Central (RF14). Não recomenda produto (CVM). */
export function Simulacao() {
  const { Cartao, SeloCalculado, BlocoCalculado } = usePandora();
  const acao = useAcao();
  const [aporte, setAporte] = useState("");
  const [meses, setMeses] = useState(12);
  const [resultado, setResultado] = useState<Resultado | null>(null);

  function simular(evento: FormEvent) {
    evento.preventDefault();
    const centavos = centavosDeTexto(aporte.trim());
    if (centavos === null || centavos <= 0) {
      acao.setErro("Informe um valor por mês maior que zero.");
      return;
    }
    setResultado(null);
    void acao.executar(async () => setResultado(await simularReserva(centavos, meses)));
  }

  return (
    <Cartao titulo="Simular a reserva">
      <form className="app-formulario" onSubmit={simular} aria-label="Simular a reserva" noValidate>
        <Campo
          rotulo="Aporte por mês (R$)"
          inputMode="decimal"
          value={aporte}
          onChange={(e) => setAporte(e.target.value)}
        />
        <Selecao rotulo="Por quanto tempo" value={meses} onChange={(e) => setMeses(Number(e.target.value))}>
          {PRAZOS.map((p) => (
            <option key={p} value={p}>
              {p} meses
            </option>
          ))}
        </Selecao>
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>
          {acao.enviando ? "Consultando o Banco Central…" : "Comparar com as séries do BCB"}
        </BotaoEnviar>
      </form>
      {resultado ? (
        <div role="region" aria-label="Resultado da simulação">
          <p>
            Em {resultado.meses} meses você guarda <strong className="pd-num">{reais(resultado.aportado_centavos)}</strong>.
          </p>
          <SeloCalculado />
          <ul className="pd-lista">
            {resultado.classes.map((c) => (
              <li key={c.classe}>
                <span className="pd-lista-texto">
                  <strong>{c.nome}</strong>
                  <span className="pd-apoio app-linha-propria">
                    {c.garantia} · {porcento(c.taxa_mensal_percentual)} ao mês
                  </span>
                  <span className="pd-apoio app-linha-propria">
                    Imposto: {reais(c.imposto_centavos)}
                    {c.poder_de_compra_centavos != null
                      ? ` · poder de compra de hoje: ${reais(c.poder_de_compra_centavos)}`
                      : ""}
                  </span>
                </span>
                <strong className="pd-num">{reais(c.liquido_centavos)}</strong>
              </li>
            ))}
          </ul>
          {resultado.inflacao_anual_percentual ? (
            <p className="pd-apoio">Inflação em 12 meses: {porcento(resultado.inflacao_anual_percentual)}.</p>
          ) : null}
          {resultado.avisos.map((aviso) => (
            <p key={aviso} className="pd-apoio">
              {aviso}
            </p>
          ))}
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={resultado.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </div>
      ) : null}
      <p className="pd-apoio">Conteúdo educativo sobre classes gerais. Não é recomendação de investimento.</p>
    </Cartao>
  );
}
