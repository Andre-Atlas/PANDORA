"use client";

import { useState } from "react";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { criarMeta } from "@/lib/api/cliente";
import { reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const TAMANHO_DO_NOME = 80;

/**
 * Anota um valor como separado, numa meta. O PANDORA não move dinheiro: quem separa é a pessoa,
 * no banco dela.
 */
export function SepararValor({ centavos, para, onSeparado }: { centavos: number; para: string; onSeparado?: () => void }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [feito, setFeito] = useState(false);

  if (feito) return <p role="status">Anotado em Metas como separado. Falta só deixar o dinheiro à parte no banco.</p>;

  const separar = () =>
    void acao.executar(async () => {
      const nome = `Separado: ${para}`.slice(0, TAMANHO_DO_NOME);
      await criarMeta({ nome, alvo_centavos: centavos, guardado_centavos: centavos });
      setFeito(true);
      onSeparado?.();
    });

  return (
    <>
      <Botao desativado={acao.enviando} onClick={separar}>
        Separar {reais(centavos)}
      </Botao>
      <Erro>{acao.erro}</Erro>
    </>
  );
}
