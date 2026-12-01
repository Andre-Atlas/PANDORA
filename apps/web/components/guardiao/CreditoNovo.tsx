"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { Carregando, Erro } from "@/components/Estados";
import { LinhaDaEspera } from "@/components/guardiao/Compras";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { anotarCredito, listarDividas } from "@/lib/api/cliente";
import type { CompraEmEspera, ComprasEmEspera } from "@/lib/api/tipos";
import { centavosDeTexto, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/**
 * Antes de pegar crédito novo (RF11): a pessoa anota a oferta, vê a dívida total e as parcelas como ficariam
 * e decide 24 horas depois. A conta é da API; o PANDORA não bloqueia nem contrata nada.
 */
export function CreditoNovo({ dados, onMudou }: { dados: ComprasEmEspera | null; onMudou: () => void }) {
  const { Cartao, SeloCalculado } = usePandora();
  const ofertas = dados?.itens.filter((item) => item.tipo === "credito") ?? [];

  return (
    <Cartao titulo="Antes de pegar crédito novo">
      <p>Recebeu uma oferta de empréstimo ou parcelamento? Anote, veja como a dívida fica e decida amanhã.</p>
      {!dados ? <Carregando texto="Buscando as suas anotações…" /> : null}
      {dados ? (
        <>
          <ul className="pd-lista">
            {ofertas.map((oferta) => (
              <LinhaDaEspera key={oferta.id} item={oferta} onMudou={onMudou}>
                {oferta.impacto ? <Impacto oferta={oferta} livreHoje={dados.sobra?.livre_centavos} /> : null}
              </LinhaDaEspera>
            ))}
          </ul>
          {ofertas.some((o) => o.impacto) ? (
            <div>
              <SeloCalculado />
            </div>
          ) : null}
          <details className="app-detalhes">
            <summary>Anotar uma oferta</summary>
            <NovaOferta onAnotada={onMudou} />
          </details>
        </>
      ) : null}
    </Cartao>
  );
}

function custo(oferta: CompraEmEspera) {
  const i = oferta.impacto!;
  const base =
    `Você recebe ${reais(oferta.valor_centavos)} e paga ${reais(i.total_a_pagar_centavos)} em ` +
    `${oferta.meses} ${oferta.meses === 1 ? "mês" : "meses"}`;
  if (i.custo_centavos === 0) return `${base}, sem nada a mais.`;
  return `${base}: ${reais(i.custo_centavos)} a mais, cerca de ${porcento(i.juros_mensal_percentual)} ao mês.`;
}

function Impacto({ oferta, livreHoje }: { oferta: CompraEmEspera; livreHoje?: number }) {
  const { Selo } = usePandora();
  const i = oferta.impacto!;
  const depois = i.livre_no_mes_centavos;
  return (
    <div className="app-resultado app-linha-inteira">
      <table className="app-tabela">
        <caption className="pd-apoio">Como fica com este crédito</caption>
        <thead>
          <tr>
            <td />
            <th scope="col">Hoje</th>
            <th scope="col">Com ele</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Dívida total</th>
            <td className="pd-num">{reais(i.divida_hoje_centavos)}</td>
            <td className="pd-num">{reais(i.divida_depois_centavos)}</td>
          </tr>
          <tr>
            <th scope="row">Parcelas por mês</th>
            <td className="pd-num">{reais(i.parcelas_hoje_centavos)}</td>
            <td className="pd-num">{reais(i.parcelas_depois_centavos)}</td>
          </tr>
          {depois != null && livreHoje != null ? (
            <tr>
              <th scope="row">Sobra no mês</th>
              <td className="pd-num">{reais(livreHoje)}</td>
              <td className="pd-num">{reais(depois)}</td>
            </tr>
          ) : null}
        </tbody>
      </table>
      <p>{custo(oferta)}</p>
      {i.quitado_centavos > 0 ? (
        <p className="pd-apoio">
          Já descontei {reais(i.quitado_centavos)} das dívidas que esse dinheiro quitaria e as parcelas delas.
        </p>
      ) : null}
      {depois != null && depois < 0 ? (
        <div role="note" aria-label="Parcela acima do que sobra" className="app-resultado">
          <Selo tom="alerta" icone="alerta">
            Não fecha
          </Selo>
          <p>Com essa parcela, faltariam {reais(-depois)} no mês.</p>
        </div>
      ) : null}
    </div>
  );
}

const VAZIA = { descricao: "", valor: "", parcela: "", meses: "" };

function NovaOferta({ onAnotada }: { onAnotada: () => void }) {
  const acao = useAcao();
  const { carga } = useCarregar(listarDividas);
  const [campos, setCampos] = useState(VAZIA);
  const [quita, setQuita] = useState<ReadonlySet<string>>(new Set());
  const dividas = carga.tipo === "pronto" ? carga.dados.filter((d) => d.saldo_centavos > 0) : [];
  const campo = (nome: keyof typeof VAZIA) => ({
    value: campos[nome],
    onChange: (e: { target: { value: string } }) => setCampos({ ...campos, [nome]: e.target.value }),
  });

  function anotar(evento: FormEvent) {
    evento.preventDefault();
    const valor = centavosDeTexto(campos.valor.trim());
    const parcela = centavosDeTexto(campos.parcela.trim());
    const meses = /^\d+$/.test(campos.meses.trim()) ? Number(campos.meses.trim()) : 0;
    if (!campos.descricao.trim()) return acao.setErro("Diga quem ofereceu o crédito ou para que seria.");
    if (valor === null || valor <= 0) return acao.setErro("Informe quanto você receberia, maior que zero.");
    if (parcela === null || parcela <= 0) return acao.setErro("Informe o valor da parcela.");
    if (meses < 1 || meses > 420) return acao.setErro("Informe em quantos meses, de 1 a 420.");
    void acao.executar(async () => {
      await anotarCredito({
        descricao: campos.descricao.trim(),
        valor_centavos: valor,
        parcela_centavos: parcela,
        meses,
        quita: dividas.filter((d) => quita.has(d.id)).map((d) => d.id),
      });
      setCampos(VAZIA);
      setQuita(new Set());
      onAnotada();
    });
  }

  return (
    <form className="app-formulario" onSubmit={anotar} aria-label="Oferta de crédito" noValidate>
      <Campo rotulo="Quem ofereceu ou para quê" maxLength={80} {...campo("descricao")} />
      <Campo rotulo="Quanto você receberia (R$)" inputMode="decimal" {...campo("valor")} />
      <Campo rotulo="Valor da parcela (R$)" inputMode="decimal" {...campo("parcela")} />
      <Campo rotulo="Número de parcelas (meses)" inputMode="numeric" {...campo("meses")} />
      {dividas.length > 0 ? (
        <fieldset className="app-pergunta">
          <legend className="app-rotulo">Esse dinheiro quitaria alguma dívida?</legend>
          {dividas.map((d) => (
            <ConsentimentoControlado
              key={d.id}
              marcado={quita.has(d.id)}
              onChange={(marcado) => {
                const nova = new Set(quita);
                if (marcado) nova.add(d.id);
                else nova.delete(d.id);
                setQuita(nova);
              }}
            >
              {d.credor}: {reais(d.saldo_centavos)}
            </ConsentimentoControlado>
          ))}
        </fieldset>
      ) : null}
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>Esperar 24 horas</BotaoEnviar>
    </form>
  );
}
