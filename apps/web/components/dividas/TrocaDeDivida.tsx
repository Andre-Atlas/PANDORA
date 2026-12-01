"use client";

import { useState, type FormEvent } from "react";
import { BotaoLink } from "@/components/BotaoLink";
import { Campo } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao } from "@/components/useCarregar";
import { anotarCredito, simularTroca } from "@/lib/api/cliente";
import type { Divida, PedidoDeTroca, Troca } from "@/lib/api/tipos";
import { centavosDeTexto, porcento, reais, taxaDeTexto } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** As mesmas que a API deixa de fora: já são baratas, têm regra própria ou não são dívida de banco. */
const FICAM_DE_FORA = new Set<Divida["modalidade"]>([
  "consignado",
  "consignado_inss",
  "informal",
  "servico_essencial",
  "financiamento_imovel",
]);

export const podeTrocar = (d: Divida) => d.saldo_centavos > 0 && !FICAM_DE_FORA.has(d.modalidade);

const meses = (n: number) => `${n} ${n === 1 ? "mês" : "meses"}`;

/** A condição que vai junto da simulação quando há cheque especial na troca. */
export function condicaoDoLimite(t: Troca): string | null {
  const c = t.se_o_limite_voltar;
  if (!c) return null;
  const pedir = c.limite_novo_centavos
    ? `reduzir o limite do cheque especial para ${reais(c.limite_novo_centavos)}`
    : "cancelar o limite do cheque especial";
  return (
    `No mesmo dia, peça ao banco para ${pedir}. Se o limite voltar a ser usado, o mês passa a ` +
    `${reais(c.mensal_centavos)} e a dívida a ${reais(c.divida_total_centavos)}.`
  );
}

/** O que aparece em destaque e é lido em voz alta: só repete os números da API. */
export function frasesDaTroca(t: Troca): string[] {
  const diferenca = t.diferenca_mensal_centavos;
  const mes =
    diferenca >= 0
      ? `São ${reais(diferenca)} a menos por mês.`
      : `São ${reais(-diferenca)} a mais por mês.`;
  return [
    `Hoje essas dívidas custam ${reais(t.mensal_hoje_centavos)} por mês. Com o empréstimo novo, a parcela é de ` +
      `${reais(t.novo.parcela_centavos)} em ${meses(t.novo.meses)}.`,
    mes,
    condicaoDoLimite(t) ?? "",
  ].filter(Boolean);
}

/**
 * Troca de dívida cara por barata: a pessoa informa a oferta, a API faz a conta com o que acontece no mesmo
 * prazo, a portabilidade e a condição do limite. Nada é contratado nem gravado.
 */
export function TrocaDeDivida({ dividas }: { dividas: Divida[] }) {
  const { Cartao } = usePandora();
  const acao = useAcao();
  const candidatas = dividas.filter(podeTrocar);
  const [fora, setFora] = useState<ReadonlySet<string>>(new Set());
  const [juros, setJuros] = useState("");
  const [prazo, setPrazo] = useState("36");
  const [margem, setMargem] = useState("");
  const [limite, setLimite] = useState("500,00");
  const [portabilidade, setPortabilidade] = useState("");
  const [resultado, setResultado] = useState<Troca | null>(null);

  if (candidatas.length === 0) return null;
  const escolhidas = candidatas.filter((d) => !fora.has(d.id));
  const temCheque = escolhidas.some((d) => d.modalidade === "cheque_especial");
  const temConsignado = dividas.some((d) => d.modalidade.startsWith("consignado") && d.cet_anual != null);

  function simular(evento: FormEvent) {
    evento.preventDefault();
    setResultado(null);
    if (escolhidas.length === 0) return acao.setErro("Marque ao menos uma dívida.");
    const pedido: PedidoDeTroca = { divida_ids: escolhidas.map((d) => d.id) };
    if (juros.trim()) {
      const taxa = taxaDeTexto(juros);
      if (taxa === null || Number(taxa) > 30) return acao.setErro("Informe os juros ao mês. Exemplo: 1,85.");
      pedido.juros_mensal = taxa;
    } else if (!temConsignado) {
      return acao.setErro("Informe os juros ao mês que o banco ofereceu.");
    }
    const quantos = /^\d+$/.test(prazo.trim()) ? Number(prazo.trim()) : 0;
    if (quantos < 1 || quantos > 360) return acao.setErro("Informe o prazo em meses, de 1 a 360.");
    pedido.prazo_meses = quantos;
    if (margem.trim()) {
      const centavos = centavosDeTexto(margem);
      if (centavos === null || centavos < 0) return acao.setErro("Informe a margem em reais. Exemplo: 450,00.");
      pedido.margem_livre_centavos = centavos;
    }
    if (temCheque) {
      const centavos = centavosDeTexto(limite);
      if (centavos === null || centavos < 0) return acao.setErro("Informe o limite novo. Use 0 para cancelar.");
      pedido.limite_novo_centavos = centavos;
    }
    if (portabilidade.trim()) {
      const taxa = taxaDeTexto(portabilidade);
      if (taxa === null || Number(taxa) > 30) return acao.setErro("Informe os juros da portabilidade ao mês.");
      pedido.juros_portabilidade_mensal = taxa;
    }
    void acao.executar(async () => setResultado(await simularTroca(pedido)));
  }

  return (
    <Cartao sobre="Antes de pegar outro empréstimo" titulo="Trocar dívida cara por barata">
      <details className="app-detalhes">
        <summary>Simular a troca</summary>
        <form className="app-formulario" onSubmit={simular} aria-label="Troca de dívida" noValidate>
          <p className="pd-apoio">Copie a oferta que fizeram. Nada é contratado nem gravado.</p>
          <fieldset className="app-pergunta">
            <legend className="app-rotulo">O empréstimo novo quitaria</legend>
            {candidatas.map((d) => (
              <ConsentimentoControlado
                key={d.id}
                marcado={!fora.has(d.id)}
                onChange={(marcado) => {
                  const nova = new Set(fora);
                  if (marcado) nova.delete(d.id);
                  else nova.add(d.id);
                  setFora(nova);
                  setResultado(null);
                }}
              >
                {d.credor}: {reais(d.saldo_centavos)}
              </ConsentimentoControlado>
            ))}
          </fieldset>
          <Campo
            rotulo="Juros ao mês oferecidos (%)"
            dica={temConsignado ? "Em branco, uso a taxa do seu consignado." : undefined}
            inputMode="decimal"
            value={juros}
            onChange={(e) => setJuros(e.target.value)}
          />
          <Campo rotulo="Prazo (meses)" inputMode="numeric" value={prazo} onChange={(e) => setPrazo(e.target.value)} />
          <Campo
            rotulo="Margem consignável livre por mês (R$, se houver)"
            inputMode="decimal"
            value={margem}
            onChange={(e) => setMargem(e.target.value)}
          />
          {temCheque ? (
            <Campo
              rotulo="Limite do cheque especial que vai pedir (R$)"
              inputMode="decimal"
              value={limite}
              onChange={(e) => setLimite(e.target.value)}
            />
          ) : null}
          <Campo
            rotulo="Juros ao mês na portabilidade (%, se tiver oferta)"
            inputMode="decimal"
            value={portabilidade}
            onChange={(e) => setPortabilidade(e.target.value)}
          />
          <Erro>{acao.erro}</Erro>
          <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Calculando…" : "Ver a troca"}</BotaoEnviar>
        </form>
        {resultado ? <Resultado t={resultado} /> : null}
      </details>
    </Cartao>
  );
}

/** Antes de assinar (RF11): a oferta vai para a espera de 24 horas, quitando as dívidas simuladas. */
function EsperarAntesDeAssinar({ t }: { t: Troca }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [anotada, setAnotada] = useState(false);

  if (anotada) {
    return (
      <div role="status" className="app-resultado">
        <p>Anotei a oferta. Daqui a 24 horas, decida no Guardião, na aba Compras.</p>
        <BotaoLink href="/guardiao" variante="fantasma">
          Abrir o Guardião
        </BotaoLink>
      </div>
    );
  }
  return (
    <>
      <Botao
        variante="secundario"
        desativado={acao.enviando}
        onClick={() =>
          void acao.executar(async () => {
            await anotarCredito({
              descricao: "Empréstimo para trocar dívidas",
              valor_centavos: t.novo.valor_centavos,
              parcela_centavos: t.novo.parcela_centavos,
              meses: t.novo.meses,
              quita: t.dividas.map((d) => d.divida_id),
            });
            setAnotada(true);
          })
        }
      >
        Esperar 24 horas antes de assinar
      </Botao>
      <Erro>{acao.erro}</Erro>
    </>
  );
}

function Resultado({ t }: { t: Troca }) {
  const { CitacaoCartao, Selo, SeloCalculado, BlocoCalculado } = usePandora();
  const frases = frasesDaTroca(t);
  const condicao = condicaoDoLimite(t);
  const n = t.novo;
  return (
    <div className="app-resultado">
      <div role="status" className="app-resultado">
        <p>
          <strong>{frases[0]}</strong>
        </p>
        <p>
          <strong>{frases[1]}</strong>
          {t.cabe_na_margem ? " A parcela cabe na margem que você informou." : null}
        </p>
      </div>
      <Ouvir texto={frases.join(" ")} />

      {condicao ? (
        <div role="note" aria-label="Condição da troca" className="app-resultado">
          <Selo tom="alerta" icone="alerta">
            Condição da troca
          </Selo>
          <p>{condicao}</p>
        </div>
      ) : null}

      <table className="app-tabela">
        <caption className="pd-apoio">Em {meses(n.meses)}</caption>
        <thead>
          <tr>
            <td />
            <th scope="col">Como está</th>
            <th scope="col">Com a troca</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Por mês hoje</th>
            <td className="pd-num">{reais(t.mensal_hoje_centavos)}</td>
            <td className="pd-num">{reais(n.parcela_centavos)}</td>
          </tr>
          <tr>
            <th scope="row">Juros no período</th>
            <td className="pd-num">{reais(t.no_prazo.juros_centavos)}</td>
            <td className="pd-num">{reais(n.juros_centavos)}</td>
          </tr>
          <tr>
            <th scope="row">Dívida no fim</th>
            <td className="pd-num">{reais(t.no_prazo.ainda_deve_centavos)}</td>
            <td className="pd-num">{reais(0)}</td>
          </tr>
        </tbody>
      </table>

      {t.pagando_o_mesmo ? (
        <p>
          Se continuar separando {reais(t.mensal_hoje_centavos)} por mês no empréstimo novo, você quita em{" "}
          {meses(t.pagando_o_mesmo.meses)}, com {reais(t.pagando_o_mesmo.juros_centavos)} de juros.
        </p>
      ) : null}

      <p className="pd-apoio">
        Empréstimo de {reais(n.valor_centavos)} a {porcento(n.juros_mensal_percentual)} ao mês
        {n.taxa_informada ? " (a taxa que você informou)" : " (a taxa do seu consignado)"}.
      </p>

      {t.portabilidades.length > 0 ? (
        <>
          <h3 className="app-rotulo">Outra saída: portabilidade, sem usar a margem</h3>
          {t.portabilidades.map((p) => (
            <p key={p.divida_id}>
              {p.credor}: a parcela passa de {reais(p.parcela_atual_centavos)} para {reais(p.parcela_nova_centavos)},
              em {meses(p.meses)}. Juros: de {reais(p.juros_atuais_centavos)} para {reais(p.juros_novos_centavos)}.
            </p>
          ))}
          <p className="pd-apoio">
            Na mesma modalidade, o valor e o prazo novos não podem passar do saldo e do prazo que faltam.
          </p>
          <CitacaoCartao
            norma="Resolução CMN 5.057/2022, art. 6º"
            href="https://www.bcb.gov.br/estabilidadefinanceira/exibenormativo?tipo=Resolu%C3%A7%C3%A3o%20CMN&numero=5057"
            rotuloLink="Ler no Banco Central"
          />
        </>
      ) : null}

      {t.avisos.map((a) => (
        <p key={a} className="pd-apoio">
          {a}
        </p>
      ))}
      <EsperarAntesDeAssinar t={t} />
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={t.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </div>
  );
}
