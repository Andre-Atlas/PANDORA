"use client";

import { useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { anotarCompra, apagarCompra, decidirCompra, listarComprasEmEspera, obterImpulso } from "@/lib/api/cliente";
import type { CompraEmEspera, Decisao } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, dataEHora, DIAS_DA_SEMANA, nomeDoMes, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** A Regra das 48 Horas (RF11): anotar agora, decidir depois. A espera e a sobra do mês vêm da API. */
export function RegraDas48Horas() {
  const { Cartao, BlocoCalculado } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarComprasEmEspera);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Regra das 48 horas" onTentar={tentarDeNovo} />;
  return (
    <Cartao titulo="Regra das 48 horas">
      <p>Deu vontade de comprar? Anote aqui e decida daqui a dois dias. O PANDORA não bloqueia nada.</p>
      {carga.tipo === "carregando" ? <Carregando texto="Buscando as suas anotações…" /> : null}
      {carga.tipo === "pronto" ? (
        <>
          {carga.dados.sobra ? (
            <p className="pd-apoio">
              Livre neste mês, depois do essencial, das parcelas e das metas:{" "}
              {reais(Math.max(carga.dados.sobra.livre_centavos, 0))}.
            </p>
          ) : null}
          <ul className="pd-lista">
            {carga.dados.itens.map((compra) => (
              <LinhaDaCompra key={compra.id} compra={compra} onMudou={recarregar} />
            ))}
          </ul>
          <NovaCompra onAnotada={recarregar} />
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={carga.dados.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </>
      ) : null}
    </Cartao>
  );
}

function situacao(compra: CompraEmEspera) {
  if (compra.situacao === "esperando") return `decida a partir de ${dataEHora(compra.libera_em)}`;
  if (compra.situacao === "liberada") {
    if (compra.cabe_no_mes == null) return "as 48 horas passaram";
    return compra.cabe_no_mes
      ? "as 48 horas passaram, e o valor cabe no mês"
      : "as 48 horas passaram, mas o valor não cabe no que sobra no mês";
  }
  const quando = compra.decidida_em ? ` em ${dataCurta(compra.decidida_em)}` : "";
  return compra.situacao === "desistida" ? `você desistiu${quando}` : `você comprou${quando}`;
}

function LinhaDaCompra({ compra, onMudou }: { compra: CompraEmEspera; onMudou: () => void }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const aberta = compra.situacao === "esperando" || compra.situacao === "liberada";
  const agir = (pedido: () => Promise<unknown>) =>
    void acao.executar(async () => {
      await pedido();
      onMudou();
    });
  const decidir = (decisao: Decisao) => agir(() => decidirCompra(compra.id, decisao));

  return (
    <li className="app-conexao">
      <span className="pd-lista-texto">
        <strong>{compra.descricao}</strong> · <span className="pd-num">{reais(compra.valor_centavos)}</span>
        <span className="pd-apoio app-linha-propria">{situacao(compra)}</span>
      </span>
      {aberta ? (
        <>
          <Botao variante="secundario" desativado={acao.enviando} onClick={() => decidir("desistiu")}>
            Desisti
          </Botao>
          {compra.situacao === "liberada" ? (
            <Botao variante="secundario" desativado={acao.enviando} onClick={() => decidir("comprou")}>
              Comprei
            </Botao>
          ) : null}
        </>
      ) : null}
      <BotaoConfirmado
        rotulo="Apagar"
        pergunta={`Apagar a anotação "${compra.descricao}"?`}
        confirmar="Apagar anotação"
        desativado={acao.enviando}
        onConfirmar={() => agir(() => apagarCompra(compra.id))}
      />
      <Erro>{acao.erro}</Erro>
    </li>
  );
}

function NovaCompra({ onAnotada }: { onAnotada: () => void }) {
  const acao = useAcao();
  const [descricao, setDescricao] = useState("");
  const [valor, setValor] = useState("");

  function anotar(evento: FormEvent) {
    evento.preventDefault();
    const centavos = centavosDeTexto(valor.trim());
    if (!descricao.trim()) return acao.setErro("Diga o que você quer comprar.");
    if (centavos === null || centavos <= 0) return acao.setErro("Informe o preço, maior que zero.");
    void acao.executar(async () => {
      await anotarCompra(descricao.trim(), centavos);
      setDescricao("");
      setValor("");
      onAnotada();
    });
  }

  return (
    <form className="app-formulario" onSubmit={anotar} noValidate>
      <Campo rotulo="O que você quer comprar" maxLength={80} value={descricao} onChange={(e) => setDescricao(e.target.value)} />
      <Campo rotulo="Preço (R$)" inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} />
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>Esperar 48 horas</BotaoEnviar>
    </form>
  );
}

/** O resumo da semana e as compras não essenciais das 22h à 1h (RF11). */
export function ComprasDaSemana() {
  const { Cartao, SeloCalculado, BlocoCalculado } = usePandora();
  const { carga, tentarDeNovo } = useCarregar(obterImpulso);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Sua semana" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") {
    return (
      <Cartao titulo="Sua semana">
        <Carregando texto="Olhando as suas compras…" />
      </Cartao>
    );
  }
  const { noite, semana, calculo } = carga.dados;
  return (
    <Cartao titulo="Sua semana">
      {!semana && !noite ? <p className="pd-apoio">Envie um extrato para ver o resumo.</p> : null}
      {semana ? (
        <p>
          De {dataCurta(semana.desde)} a {dataCurta(semana.ate)}, compras não essenciais somaram{" "}
          <strong>{reais(semana.total_centavos)}</strong>
          {semana.media_semanal_centavos != null
            ? `. A sua média por semana era ${reais(semana.media_semanal_centavos)}.`
            : "."}
        </p>
      ) : null}
      {noite && noite.quantidade > 0 ? (
        <>
          <h3 className="app-subtitulo">Das 22h à 1h</h3>
          <p>
            Em média <strong>{reais(noite.media_mensal_centavos)}</strong> por mês, de{" "}
            {noite.meses.map(nomeDoMes).join(", ")}
            {noite.dias_da_semana[0]
              ? `. A noite que mais pesa é a de ${DIAS_DA_SEMANA[noite.dias_da_semana[0].dia]} (${porcento(noite.dias_da_semana[0].percentual)}).`
              : "."}
          </p>
          <ul className="pd-lista">
            {noite.dias_da_semana.map((d) => (
              <li key={d.dia}>
                <span className="pd-lista-texto">{DIAS_DA_SEMANA[d.dia]}</span>
                <strong className="pd-num">{reais(d.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {semana || noite ? (
        <>
          <SeloCalculado />
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </>
      ) : null}
    </Cartao>
  );
}
