"use client";

import { useState } from "react";
import { Erro } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { listarContatos, pedirContato } from "@/lib/api/cliente";
import type { PedidoDeAjuda } from "@/lib/api/tipos";
import { lerToken } from "@/lib/conta/sessao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Sem sessão não há o que buscar: a tela de apoio também abre antes do login. */
const buscar = (sinal: AbortSignal) => (lerToken() ? listarContatos(sinal) : Promise.resolve(null));

const juntar = (nomes: string[]) =>
  nomes.length <= 1 ? (nomes[0] ?? "") : `${nomes.slice(0, -1).join(", ")} e ${nomes.at(-1)}`;

function resultado({ avisados, ja_avisados }: PedidoDeAjuda): string {
  if (avisados > 0) {
    const quem = avisados === 1 ? "1 contato" : `${avisados} contatos`;
    return `Avisei ${quem}. O aviso aparece quando abrirem o app: se for urgente, ligue.`;
  }
  if (ja_avisados > 0) return "O pedido já foi enviado há menos de uma hora. Se for urgente, ligue.";
  return "Nenhum contato recebeu o pedido. Ligue para alguém de confiança.";
}

/**
 * "Peça para me chamarem" (RF16). Só aparece para quem tem contato que aceitou. Se algo falhar aqui, o resto
 * da tela segue igual: os telefones de apoio não dependem disto.
 */
export function PedirContato({ ampliado = false }: { ampliado?: boolean }) {
  const { Botao } = usePandora();
  const { carga } = useCarregar(buscar);
  const acao = useAcao();
  const [enviado, setEnviado] = useState<PedidoDeAjuda | null>(null);

  const dados = carga.tipo === "pronto" ? carga.dados : null;
  const nomes = dados?.consentimento_ativo
    ? dados.contatos.filter((c) => c.situacao === "ativo").map((c) => c.nome)
    : [];
  if (nomes.length === 0) return null;
  return (
    <>
      <Botao
        bloco
        ampliado={ampliado}
        variante="secundario"
        icone="pessoas"
        desativado={acao.enviando}
        onClick={() => void acao.executar(async () => setEnviado(await pedirContato()))}
      >
        Pedir para {juntar(nomes)} me chamar
      </Botao>
      <p role="status" className="pd-apoio">
        {enviado ? resultado(enviado) : null}
      </p>
      <Erro>{acao.erro}</Erro>
    </>
  );
}
