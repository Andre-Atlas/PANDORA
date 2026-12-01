"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useCarregar } from "@/components/useCarregar";
import { obterReserva } from "@/lib/api/cliente";
import { centavosDeTexto, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Os degraus da reserva de emergência (RF14). O valor de cada um e o prazo vêm da API. */
export function Reserva({ onGuardado }: { onGuardado: (texto: string | null) => void }) {
  const { Cartao, Anfora, SeloCalculado, BlocoCalculado } = usePandora();
  const [aporte, setAporte] = useState<number | undefined>();
  const [texto, setTexto] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const buscar = useCallback((sinal: AbortSignal) => obterReserva(aporte, sinal), [aporte]);
  const { carga, tentarDeNovo } = useCarregar(buscar);
  const reserva = carga.tipo === "pronto" ? carga.dados : null;

  const guardado = reserva?.guardado_informado ? reais(reserva.guardado_centavos) : null;
  useEffect(() => onGuardado(guardado), [guardado, onGuardado]);

  function calcular(evento: FormEvent) {
    evento.preventDefault();
    const centavos = centavosDeTexto(texto.trim());
    if (centavos === null || centavos <= 0) {
      setErro("Informe um valor por mês maior que zero.");
      return;
    }
    setErro(null);
    setAporte(centavos);
  }

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Reserva de emergência" onTentar={tentarDeNovo} />;

  return (
    <Cartao titulo="Degraus da reserva">
      {!reserva ? <Carregando texto="Calculando os degraus…" /> : null}
      {reserva ? (
        <>
          <SeloCalculado />
          {reserva.guardado_informado ? (
            <p>
              Você já tem <strong>{reserva.dias_protegidos}</strong>{" "}
              {reserva.dias_protegidos === 1 ? "dia" : "dias"} de gastos essenciais protegidos.
            </p>
          ) : null}
          <div className="app-degraus-reserva">
            {reserva.degraus.map((d) => (
              <div key={d.prazo} className="app-degrau-reserva">
                <Anfora
                  nivel={Number(d.nivel)}
                  altura={84}
                  rotulo={`${d.prazo}: ${Math.round(Number(d.nivel) * 100)}% cheia`}
                />
                <strong>{d.prazo}</strong>
                <span className="pd-apoio pd-num">{reais(d.valor_centavos)}</span>
                {d.meses_para_completar ? (
                  <span className="pd-apoio">
                    {d.meses_para_completar} {d.meses_para_completar === 1 ? "mês" : "meses"}
                  </span>
                ) : null}
              </div>
            ))}
          </div>
          {!reserva.guardado_informado ? (
            <p className="pd-apoio">Informe em “Minha conta” quanto já está guardado para ver onde você está.</p>
          ) : null}
          <form className="app-formulario" onSubmit={calcular} noValidate>
            <Campo
              rotulo="Quanto dá para guardar por mês (R$)"
              inputMode="decimal"
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
            />
            <Erro>{erro}</Erro>
            <BotaoEnviar>Ver em quanto tempo</BotaoEnviar>
          </form>
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={reserva.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </>
      ) : null}
    </Cartao>
  );
}
