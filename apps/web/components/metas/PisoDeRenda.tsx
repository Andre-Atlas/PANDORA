"use client";

import { Carregando, Falha } from "@/components/Estados";
import { useCarregar } from "@/components/useCarregar";
import { obterPiso } from "@/lib/api/cliente";
import { reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Orçamento pelo piso, para quem tem renda que muda (RF13). */
export function PisoDeRenda() {
  const { Cartao, SeloCalculado, BlocoCalculado } = usePandora();
  const { carga, tentarDeNovo } = useCarregar(obterPiso);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Orçamento pelo piso" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") {
    return (
      <Cartao titulo="Orçamento pelo piso">
        <Carregando texto="Olhando os seus meses…" />
      </Cartao>
    );
  }
  const piso = carga.dados;
  return (
    <Cartao titulo="Orçamento pelo piso">
      <p>Planeje pelo mês fraco. O que passar disso, nos meses bons, vira reserva.</p>
      <SeloCalculado />
      <ul className="pd-lista">
        {(
          [
            ["Renda de um mês fraco (piso)", piso.piso_centavos],
            ["Renda de um mês comum", piso.tipica_centavos],
            ["Essencial do mês", piso.essencial_centavos],
            ["Sobra no mês fraco", piso.disponivel_no_piso_centavos],
            ["Sobra extra dos meses bons", piso.sobra_dos_meses_bons_centavos],
          ] as const
        ).map(([nome, valor]) => (
          <li key={nome}>
            <span className="pd-lista-texto">{nome}</span>
            <strong className="pd-num">{reais(valor)}</strong>
          </li>
        ))}
      </ul>
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={piso.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </Cartao>
  );
}
