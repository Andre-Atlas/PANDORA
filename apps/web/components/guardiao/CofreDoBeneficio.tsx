"use client";

import { useRouter } from "next/navigation";
import { Ouvir } from "@/components/Ouvir";
import type { CreditoDeBeneficio } from "@/lib/api/tipos";
import { dataEHora, diaEMes, reais } from "@/lib/formato";
import { ROTA_PROTEGER_CONTA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Extrato só com o dia vem como meia-noite: aí a hora não é mostrada. */
export const quando = (dataIso: string) =>
  dataIso.slice(11, 19) === "00:00:00" ? diaEMes(dataIso) : dataEHora(dataIso);

export function fraseDoCofre(credito: CreditoDeBeneficio, horas: number, limite: number): string {
  const entrou = `O benefício de ${reais(credito.valor_centavos)} entrou em ${diaEMes(credito.data_hora)}.`;
  const n = credito.saidas.length;
  if (n === 0) return `${entrou} Não vi saída acima de ${reais(limite)} nas ${horas} horas seguintes.`;
  const envios = n === 1 ? "saiu 1 envio" : `saíram ${n} envios`;
  const apostas = credito.saidas.filter((s) => s.aposta).length;
  const paraApostas = apostas === 0 ? "" : apostas === n ? " Todos para apostas." : ` ${apostas} para apostas.`;
  return (
    `${entrou} Nas ${horas} horas seguintes ${envios} acima de ${reais(limite)}, ` +
    `somando ${reais(credito.saiu_centavos)}.${paraApostas} Você reconhece?`
  );
}

/** O que saiu depois de um benefício (RF11). Os valores são da API. */
export function SaidasDoBeneficio({
  credito,
  horas,
  limite,
}: {
  credito: CreditoDeBeneficio;
  horas: number;
  limite: number;
}) {
  const frase = fraseDoCofre(credito, horas, limite);
  return (
    <>
      <p>{frase}</p>
      {credito.saidas.length > 0 ? (
        <ul className="pd-lista">
          {credito.saidas.map((s, i) => (
            <li key={`${s.data_hora}-${i}`}>
              <span className="pd-lista-texto">
                {s.descricao}
                <br />
                <span className="pd-apoio">
                  {quando(s.data_hora)}
                  {s.aposta ? " · aposta" : ""}
                </span>
              </span>
              <strong className="pd-num">{reais(s.valor_centavos)}</strong>
            </li>
          ))}
        </ul>
      ) : null}
      <Ouvir texto={frase} />
    </>
  );
}

/** O cartão do Início: só quando o aviso está ligado e algo saiu depois do último benefício. */
export function CartaoDoCofre({
  credito,
  horas,
  limite,
}: {
  credito: CreditoDeBeneficio;
  horas: number;
  limite: number;
}) {
  const { Cartao, Botao } = usePandora();
  const router = useRouter();
  return (
    <Cartao tom="alerta" sobre="Cofre do Benefício" titulo="Saiu dinheiro logo depois do benefício">
      <SaidasDoBeneficio credito={credito} horas={horas} limite={limite} />
      <Botao variante="secundario" onClick={() => router.push(ROTA_PROTEGER_CONTA)}>
        Não reconheço
      </Botao>
    </Cartao>
  );
}
