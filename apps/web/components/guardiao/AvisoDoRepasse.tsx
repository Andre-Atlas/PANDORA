"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Campo } from "@/components/Campos";
import { Erro } from "@/components/Estados";
import { SepararValor } from "@/components/SepararValor";
import { useAcao } from "@/components/useCarregar";
import { NOME_DA_CATEGORIA } from "@/lib/api/categorias";
import { ligarTrava } from "@/lib/api/cliente";
import type { AvisoDoRepasse } from "@/lib/api/tipos";
import { diaEMes, reais } from "@/lib/formato";
import { ROTA_DIVIDAS } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

function comparacao({ referencia, proporcao_pct }: AvisoDoRepasse) {
  if (!referencia || proporcao_pct == null) return null;
  const valor = reais(referencia.valor_centavos);
  const com =
    referencia.tipo === "parcela"
      ? `da parcela de ${valor} (${referencia.credor})`
      : `do que você gasta por mês com ${NOME_DA_CATEGORIA[referencia.categoria!].toLowerCase()} (${valor})`;
  return `Isso é ${proporcao_pct}% ${com}.`;
}

/**
 * O cartão que aparece quando o dinheiro entra (RF11). Os valores são da API;
 * é um convite para separar o que é conta, sem cobrança.
 */
export function CartaoDoRepasse({ aviso, onPausaLigada }: { aviso: AvisoDoRepasse; onPausaLigada: () => void }) {
  const { Cartao, Botao, SeloCalculado, BlocoCalculado } = usePandora();
  const router = useRouter();
  const acao = useAcao();
  const entrou = aviso.entrada_centavos != null && aviso.data_da_entrada != null;
  const frase = comparacao(aviso);
  const [inicio, setInicio] = useState("22:00");
  const [fim, setFim] = useState("07:00");

  const ligarPausa = () =>
    void acao.executar(async () => {
      await ligarTrava({ tipo: "pausa_noturna", resfriamento_horas: 24, inicio, fim });
      onPausaLigada();
    });

  return (
    <Cartao
      tom="alerta"
      sobre={entrou ? `Entrou em ${diaEMes(aviso.data_da_entrada!)}` : "Hoje é dia de entrar dinheiro"}
      titulo={entrou ? `Chegaram ${reais(aviso.entrada_centavos!)}` : "Separe o que é conta antes"}
    >
      {aviso.apostado_apos_centavos > 0 ? (
        <>
          <p>
            Nas últimas {aviso.entradas_comparadas === 1 ? "vez" : `${aviso.entradas_comparadas} vezes`} em que
            entrou dinheiro, {reais(aviso.apostado_apos_centavos)} saíram para apostas nas 24 horas seguintes.{" "}
            {frase}
          </p>
          <SeloCalculado />
        </>
      ) : (
        <p>Você pediu este lembrete. Antes de decidir qualquer gasto, separe o que já tem destino.</p>
      )}
      {aviso.separar_centavos ? (
        <SepararValor
          centavos={aviso.separar_centavos}
          para={
            aviso.referencia?.tipo === "parcela"
              ? `parcela (${aviso.referencia.credor})`
              : NOME_DA_CATEGORIA[aviso.referencia!.categoria!].toLowerCase()
          }
        />
      ) : null}
      {aviso.pausa_noturna_ativa ? (
        <p>Sua pausa noturna já está ligada.</p>
      ) : (
        <>
          <p>A pausa noturna lembra você no horário abaixo e leva 24 horas para desligar.</p>
          <div className="app-formulario">
            <Campo rotulo="Pausa começa às" type="time" value={inicio} onChange={(e) => setInicio(e.target.value)} />
            <Campo rotulo="Pausa termina às" type="time" value={fim} onChange={(e) => setFim(e.target.value)} />
          </div>
          <Botao desativado={acao.enviando} onClick={ligarPausa}>
            Ligar a pausa noturna
          </Botao>
        </>
      )}
      <Botao variante="secundario" onClick={() => router.push(ROTA_DIVIDAS)}>
        Ver minhas contas
      </Botao>
      <Erro>{acao.erro}</Erro>
      {aviso.calculo.entradas.length > 0 ? (
        <details className="app-detalhes">
          <summary>Como foi calculado</summary>
          <BlocoCalculado linhas={aviso.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
        </details>
      ) : null}
    </Cartao>
  );
}
