"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";
import type { SaldoDoDia } from "@/lib/api/tipos";
import { dataCurta, reais } from "@/lib/formato";

const frase = (d: SaldoDoDia) => `${dataCurta(d.data)}: ${reais(d.saldo_centavos)}`;
const SEM_CENTAVOS = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
/** Duas marcas do eixo mais perto que isso (em % da altura) se atropelam: fica só o zero. */
const FOLGA_DO_EIXO = 14;

/**
 * O saldo no fim de cada dia, sem o limite do banco. Abaixo da linha do zero a área é pintada: são os dias no
 * cheque especial. O desenho em degraus é o saldo como ele é: não muda entre um lançamento e outro.
 */
export function GraficoDoSaldo({
  dias,
  titulo = "Saldo no fim de cada dia, sem o limite",
}: {
  dias: SaldoDoDia[];
  titulo?: string;
}) {
  const [escolhido, setEscolhido] = useState<number | null>(null);
  const saldos = dias.map((d) => d.saldo_centavos);
  const maior = Math.max(0, ...saldos);
  const menor = Math.min(0, ...saldos);
  const altura = maior - menor || 1;
  const x = (i: number) => (i / dias.length) * 100;
  const y = (v: number) => ((maior - v) / altura) * 100;

  const linha = saldos
    .map((v, i) => `${i === 0 ? `M0 ${y(v)}` : `V${y(v)}`}H${x(i + 1)}`)
    .join("");
  const vermelho = `M0 ${y(0)}${saldos.map((v, i) => `V${y(Math.min(v, 0))}H${x(i + 1)}`).join("")}V${y(0)}Z`;

  const pior = saldos.indexOf(Math.min(...saldos));
  const marcas = [0, maior, menor].filter((v) => v === 0 || Math.abs(y(v) - y(0)) >= FOLGA_DO_EIXO);
  const atual = escolhido !== null && escolhido < dias.length ? escolhido : null;
  const mostrado = atual ?? pior;
  const limitar = (i: number) => Math.min(dias.length - 1, Math.max(0, i));

  function apontar(evento: PointerEvent<HTMLDivElement>) {
    const caixa = evento.currentTarget.getBoundingClientRect();
    if (caixa.width) setEscolhido(limitar(Math.floor(((evento.clientX - caixa.left) / caixa.width) * dias.length)));
  }

  function teclar(evento: KeyboardEvent<HTMLDivElement>) {
    const passos: Record<string, number> = {
      ArrowLeft: mostrado - 1,
      ArrowDown: mostrado - 1,
      ArrowRight: mostrado + 1,
      ArrowUp: mostrado + 1,
      Home: 0,
      End: dias.length - 1,
    };
    if (!(evento.key in passos)) return;
    evento.preventDefault();
    setEscolhido(limitar(passos[evento.key]));
  }

  return (
    <figure className="app-saldo">
      <figcaption>{titulo}</figcaption>
      <p className="app-saldo-leitura pd-num" aria-hidden="true">
        {atual === null ? "Pior dia, " : ""}
        <strong>{frase(dias[mostrado])}</strong>
      </p>
      <div className="app-saldo-quadro">
        <div className="app-saldo-eixo" aria-hidden="true">
          {marcas.map((v) => (
            <span key={v} style={{ top: `${y(v)}%` }}>
              {SEM_CENTAVOS.format(v / 100)}
            </span>
          ))}
        </div>
        <div
          className={dias.length > 120 ? "app-saldo-area app-saldo-denso" : "app-saldo-area"}
          role="slider"
          tabIndex={0}
          aria-label="Saldo dia a dia. Use as setas para mudar o dia."
          aria-valuemin={0}
          aria-valuemax={dias.length - 1}
          aria-valuenow={mostrado}
          aria-valuetext={frase(dias[mostrado])}
          onPointerMove={apontar}
          onPointerDown={apontar}
          onPointerLeave={(e) => {
            if (e.pointerType === "mouse") setEscolhido(null);
          }}
          onKeyDown={teclar}
        >
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" focusable="false">
            <path className="app-saldo-vermelho" d={vermelho} />
            <line className="app-saldo-zero" x1="0" x2="100" y1={y(0)} y2={y(0)} />
            <path className="app-saldo-linha" d={linha} />
            {atual === null ? null : (
              <line className="app-saldo-cursor" x1={x(atual + 0.5)} x2={x(atual + 0.5)} y1="0" y2="100" />
            )}
          </svg>
          <span
            className="app-saldo-ponto"
            aria-hidden="true"
            style={{ left: `${x(mostrado + 0.5)}%`, top: `${y(saldos[mostrado])}%` }}
          />
        </div>
        <p className="app-saldo-datas pd-apoio">
          <span>{dataCurta(dias[0].data)}</span>
          <span>{dataCurta(dias[dias.length - 1].data)}</span>
        </p>
      </div>
      <p className="app-saldo-legenda pd-apoio">
        <span className="app-saldo-amostra" aria-hidden="true" /> Abaixo de zero: no cheque especial.
      </p>
    </figure>
  );
}
