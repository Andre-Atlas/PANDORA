"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { CreditoNovo } from "@/components/guardiao/CreditoNovo";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { anotarCompra, apagarCompra, decidirCompra, listarComprasEmEspera, obterImpulso } from "@/lib/api/cliente";
import type { CompraEmEspera, ComprasEmEspera, Decisao } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, dataEHora, DIAS_DA_SEMANA, nomeDoMes, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** As anotações em espera (RF11): compras (48 horas) e ofertas de crédito (24 horas) vêm da mesma lista. */
export function Esperas() {
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarComprasEmEspera);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Anotações em espera" onTentar={tentarDeNovo} />;
  const dados = carga.tipo === "pronto" ? carga.dados : null;
  return (
    <>
      <RegraDas48Horas dados={dados} onMudou={recarregar} />
      <CreditoNovo dados={dados} onMudou={recarregar} />
    </>
  );
}

interface CartaoDaEsperaProps {
  /** `null` enquanto carrega. */
  dados: ComprasEmEspera | null;
  onMudou: () => void;
}

/** A Regra das 48 Horas: anotar agora, decidir depois. A espera e a sobra do mês vêm da API. */
function RegraDas48Horas({ dados, onMudou }: CartaoDaEsperaProps) {
  const { Cartao, BlocoCalculado } = usePandora();

  return (
    <Cartao titulo="Regra das 48 horas">
      <p>Deu vontade de comprar? Anote aqui e decida daqui a dois dias. O PANDORA não bloqueia nada.</p>
      {!dados ? <Carregando texto="Buscando as suas anotações…" /> : null}
      {dados ? (
        <>
          {dados.sobra ? (
            <p className="pd-apoio">
              Livre neste mês, depois do essencial, das parcelas e das metas:{" "}
              {reais(Math.max(dados.sobra.livre_centavos, 0))}.
            </p>
          ) : null}
          <ul className="pd-lista">
            {dados.itens
              .filter((item) => item.tipo !== "credito")
              .map((compra) => (
                <LinhaDaEspera key={compra.id} item={compra} onMudou={onMudou} />
              ))}
          </ul>
          <NovaCompra onAnotada={onMudou} />
          <details className="app-detalhes">
            <summary>Como foi calculado</summary>
            <BlocoCalculado linhas={dados.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
          </details>
        </>
      ) : null}
    </Cartao>
  );
}

function situacao(item: CompraEmEspera) {
  const credito = item.tipo === "credito";
  if (item.situacao === "esperando") return `decida a partir de ${dataEHora(item.libera_em)}`;
  if (item.situacao === "liberada") {
    const passou = credito ? "as 24 horas passaram" : "as 48 horas passaram";
    if (item.cabe_no_mes == null) return passou;
    if (credito) {
      return item.cabe_no_mes ? `${passou}, e o mês comporta a parcela` : `${passou}, mas o mês não comporta a parcela`;
    }
    return item.cabe_no_mes
      ? `${passou}, e o valor cabe no mês`
      : `${passou}, mas o valor não cabe no que sobra no mês`;
  }
  const quando = item.decidida_em ? ` em ${dataCurta(item.decidida_em)}` : "";
  if (item.situacao === "desistida") return `você desistiu${quando}`;
  return credito ? `você aceitou${quando}` : `você comprou${quando}`;
}

/** Uma anotação, com a decisão que cabe a quem anotou. `children` entra abaixo do nome. */
export function LinhaDaEspera({
  item,
  onMudou,
  children,
}: {
  item: CompraEmEspera;
  onMudou: () => void;
  children?: ReactNode;
}) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const aberta = item.situacao === "esperando" || item.situacao === "liberada";
  const agir = (pedido: () => Promise<unknown>) =>
    void acao.executar(async () => {
      await pedido();
      onMudou();
    });
  const decidir = (decisao: Decisao) => agir(() => decidirCompra(item.id, decisao));

  return (
    <li className="app-conexao">
      <span className="pd-lista-texto">
        <strong>{item.descricao}</strong> · <span className="pd-num">{reais(item.valor_centavos)}</span>
        <span className="pd-apoio app-linha-propria">{situacao(item)}</span>
      </span>
      {children}
      {aberta ? (
        <>
          <Botao variante="secundario" desativado={acao.enviando} onClick={() => decidir("desistiu")}>
            Desisti
          </Botao>
          {item.situacao === "liberada" ? (
            <Botao variante="secundario" desativado={acao.enviando} onClick={() => decidir("comprou")}>
              {item.tipo === "credito" ? "Aceitei" : "Comprei"}
            </Botao>
          ) : null}
        </>
      ) : null}
      <BotaoConfirmado
        rotulo="Apagar"
        pergunta={`Apagar a anotação "${item.descricao}"?`}
        confirmar="Apagar anotação"
        desativado={acao.enviando}
        onConfirmar={() => agir(() => apagarCompra(item.id))}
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
