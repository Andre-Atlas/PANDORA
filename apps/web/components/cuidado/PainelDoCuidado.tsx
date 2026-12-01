"use client";

import { useCallback } from "react";
import { Carregando, Falha } from "@/components/Estados";
import { useCarregar } from "@/components/useCarregar";
import { obterPainelDoCuidado } from "@/lib/api/cliente";
import type { PainelDoCuidado as Painel } from "@/lib/api/tipos";
import { dataCurta, diaEMes, nomeDoMes, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const MOTIVOS = { noite: "de noite", valor_alto: "valor bem acima do usual" } as const;

/** O essencial que a titular escolheu mostrar. Nenhum lançamento, e nada se move daqui. */
export function PainelDoCuidado({ acessoId }: { acessoId: string }) {
  const buscar = useCallback((sinal: AbortSignal) => obterPainelDoCuidado(acessoId, sinal), [acessoId]);
  const { carga, tentarDeNovo } = useCarregar(buscar);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Painel" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") return <Carregando texto="Abrindo o painel…" />;
  return <Dados painel={carga.dados} />;
}

function Dados({ painel: p }: { painel: Painel }) {
  const { SeloCalculado, BlocoCalculado } = usePandora();
  const tem = (item: Painel["itens"][number]) => p.itens.includes(item);

  if (p.situacao === "pausado")
    return (
      <p role="status">
        O painel de {p.nome_da_titular} está pausado: uma das duas autorizações foi retirada.
      </p>
    );
  if (p.sem_dados)
    return <p role="status">{p.nome_da_titular} ainda não enviou um extrato. Quando enviar, o essencial aparece aqui.</p>;

  return (
    <>
      {p.mes ? <p className="pd-apoio">Último mês fechado: {nomeDoMes(p.mes)}.</p> : null}
      {tem("renda") || tem("gastos") ? <SeloCalculado /> : null}
      <ul className="pd-lista">
        {tem("renda") && p.renda_centavos !== null ? (
          <li>
            <span className="pd-lista-texto">Entrou</span>
            <span>{reais(p.renda_centavos)}</span>
          </li>
        ) : null}
        {tem("gastos") && p.gastos_centavos !== null ? (
          <li>
            <span className="pd-lista-texto">Saiu</span>
            <span>{reais(p.gastos_centavos)}</span>
          </li>
        ) : null}
        {tem("gastos") && p.essencial_centavos !== null ? (
          <li>
            <span className="pd-lista-texto">Do que saiu, o essencial</span>
            <span>{reais(p.essencial_centavos)}</span>
          </li>
        ) : null}
      </ul>

      {tem("descontos") ? (
        p.descontos.length === 0 ? (
          <p>Nenhum desconto fixo estranho no benefício.</p>
        ) : (
          <section aria-label="Descontos no benefício">
            <h3 className="pd-apoio">Descontos todo mês</h3>
            <ul className="pd-lista">
              {p.descontos.map((d) => (
                <li key={d.descricao}>
                  <span className="pd-lista-texto">
                    {d.descricao}
                    <span className="pd-apoio app-linha-propria">
                      {d.meses} meses, desde {dataCurta(d.desde)}: {reais(d.total_centavos)} no total
                    </span>
                  </span>
                  <span>{reais(d.valor_centavos)}</span>
                </li>
              ))}
            </ul>
            <p className="pd-apoio">
              Se ela não reconhece algum desconto, vale conferir no Meu INSS e ligar para a central 135.
            </p>
          </section>
        )
      ) : null}

      {tem("pix") ? (
        p.alertas.length === 0 ? (
          <p>Nenhum Pix fora do padrão.</p>
        ) : (
          <section aria-label="Pix para olhar">
            <h3 className="pd-apoio">Pix para olhar</h3>
            <ul className="pd-lista">
              {p.alertas.map((a) => (
                <li key={`${a.data}-${a.hora}-${a.valor_centavos}`}>
                  <span className="pd-lista-texto">
                    {diaEMes(a.data)}, {a.hora}
                    <span className="pd-apoio app-linha-propria">{a.motivos.map((m) => MOTIVOS[m]).join("; ")}</span>
                  </span>
                  <span>{reais(a.valor_centavos)}</span>
                </li>
              ))}
            </ul>
            <p className="pd-apoio">É só um aviso, pode ser normal. Ligue para {p.nome_da_titular} antes de qualquer coisa.</p>
          </section>
        )
      ) : null}

      {p.palavra_combinada ? (
        <p>
          A família combinou uma palavra contra pedidos de dinheiro.
          {p.dica ? ` Dica: ${p.dica}.` : ""} Em caso de dúvida, peça a palavra antes de qualquer Pix.
        </p>
      ) : null}

      {p.calculo ? (
        <details className="app-detalhes">
          <summary>Como foi calculado</summary>
          <BlocoCalculado linhas={p.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
        </details>
      ) : null}
    </>
  );
}
