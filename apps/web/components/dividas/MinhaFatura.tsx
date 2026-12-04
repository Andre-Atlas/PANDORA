"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar, CabecalhoMitoVoltar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { obterPrimeiraFatura, simularMinimo } from "@/lib/api/cliente";
import type { PagamentoMinimo, PrimeiraFatura } from "@/lib/api/tipos";
import { centavosDeTexto, diaEMes, mesAtual, mesDaData, nomeDoMes, porcento, reais } from "@/lib/formato";
import { ROTA_DIVIDAS, voltarParaPaiOuHistorico } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const meses = (n: number) => `${n} ${n === 1 ? "mês" : "meses"}`;

/**
 * A primeira fatura sem sustos: quanto custa pagar só o mínimo, o que se repete todo mês e o que dos
 * próximos meses já está comprometido. As contas são da API; a tela só mostra.
 */
export function MinhaFatura() {
  const router = useRouter();
  const { carga, tentarDeNovo } = useCarregar(obterPrimeiraFatura);

  return (
    <>
      <CabecalhoMitoVoltar titulo="Minha fatura" onVoltar={() => voltarParaPaiOuHistorico(router, ROTA_DIVIDAS)}>
        <p className="pd-mito-sub">O que custa, o que se repete e o que ainda vem.</p>
      </CabecalhoMitoVoltar>
      <div className="pd-corpo">
        <Minimo />
        {carga.tipo === "carregando" ? <Carregando texto="Lendo os seus lançamentos…" /> : null}
        {carga.tipo === "erro" ? (
          <Falha erro={carga.erro} titulo="Assinaturas e parcelas" onTentar={tentarDeNovo} />
        ) : null}
        {carga.tipo === "pronto" ? (
          <>
            <Assinaturas fatura={carga.dados} />
            <Parcelas fatura={carga.dados} />
            <DividirARenda fatura={carga.dados} />
          </>
        ) : null}
        <Link href={ROTA_DIVIDAS} className="pd-botao pd-botao-fantasma">
          Voltar às Dívidas
        </Link>
      </div>
    </>
  );
}

/** O que a tela destaca e lê em voz alta: só repete os números da API. */
export function frasesDoMinimo(m: PagamentoMinimo): string[] {
  return [
    `Pagando ${reais(m.minimo_centavos)} de ${reais(m.fatura_centavos)}, ` +
      `${reais(m.no_rotativo_centavos)} vão para o rotativo.`,
    `Em um mês, os juros sobre essa parte seriam de cerca de ${reais(m.juros_do_mes_centavos)}: ` +
      `ela viraria ${reais(m.proxima_centavos)}, sem contar compras novas.`,
    "Pagando a fatura inteira até o vencimento, nada vai para o rotativo.",
  ];
}

function Minimo() {
  const { Cartao, SeloCalculado, BlocoCalculado, CitacaoCartao } = usePandora();
  const acao = useAcao();
  const [fatura, setFatura] = useState("");
  const [minimo, setMinimo] = useState("");
  const [resultado, setResultado] = useState<PagamentoMinimo | null>(null);

  function simular(evento: FormEvent) {
    evento.preventDefault();
    setResultado(null);
    const valor = centavosDeTexto(fatura.trim());
    if (!valor || valor < 0) return acao.setErro("Informe o valor da fatura.");
    const doMinimo = minimo.trim() ? centavosDeTexto(minimo.trim()) : undefined;
    if (doMinimo === null || (doMinimo !== undefined && (doMinimo <= 0 || doMinimo >= valor)))
      return acao.setErro("O mínimo precisa ser maior que zero e menor que a fatura.");
    void acao.executar(async () => setResultado(await simularMinimo(valor, doMinimo)));
  }

  return (
    <>
      <Cartao titulo="Se eu pagar só o mínimo">
        <form className="app-formulario" onSubmit={simular} aria-label="Simular o pagamento mínimo" noValidate>
          <Campo rotulo="Valor da fatura (R$)" inputMode="decimal" maxLength={14} value={fatura}
            onChange={(e) => setFatura(e.target.value)} />
          <Campo rotulo="Pagamento mínimo (R$)" dica="Está na fatura. Em branco, a conta usa 15%." inputMode="decimal"
            maxLength={14} value={minimo} onChange={(e) => setMinimo(e.target.value)} />
          <Erro>{acao.erro}</Erro>
          <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Calculando…" : "Calcular"}</BotaoEnviar>
        </form>
      </Cartao>

      <div role="status">
        {resultado ? (
          <Cartao tom="alerta" titulo={`${reais(resultado.no_rotativo_centavos)} iriam para o rotativo`}>
            <SeloCalculado />
            {frasesDoMinimo(resultado).map((frase) => (
              <p key={frase}>{frase}</p>
            ))}
            <p>
              Por lei, os juros e encargos do rotativo não passam do valor que entrou nele: essa parte pode chegar, no
              máximo, a {reais(resultado.no_rotativo_centavos + resultado.teto_dos_juros_centavos)}.
              {resultado.meses_ate_o_teto
                ? ` Sem pagar nada, esse limite chega em cerca de ${meses(resultado.meses_ate_o_teto)}.`
                : null}
            </p>
            <CitacaoCartao
              norma="Lei 14.690/2023, art. 28, § 1º"
              href="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14690.htm"
              rotuloLink="Ler no Planalto"
            />
            <p className="pd-apoio">
              Taxa média do rotativo no Banco Central em {nomeDoMes(mesDaData(resultado.referencia))}:{" "}
              {porcento(resultado.taxa_anual_pct)} ao ano. A sua pode ser outra. A conta não inclui IOF nem multa.
            </p>
            <Ouvir texto={frasesDoMinimo(resultado).join(" ")} rotulo="Ouvir o resultado" />
            <details className="app-detalhes">
              <summary>Como foi calculado</summary>
              <BlocoCalculado linhas={resultado.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
            </details>
          </Cartao>
        ) : null}
      </div>
    </>
  );
}

function Assinaturas({ fatura }: { fatura: PrimeiraFatura }) {
  const { Cartao } = usePandora();
  const [semUso, setSemUso] = useState<ReadonlySet<string>>(new Set());
  const total = fatura.assinaturas
    .filter((a) => semUso.has(a.descricao))
    .reduce((soma, a) => soma + a.valor_centavos, 0);

  const marcar = (descricao: string, marcada: boolean) =>
    setSemUso((atual) => {
      const novo = new Set(atual);
      if (marcada) novo.add(descricao);
      else novo.delete(descricao);
      return novo;
    });

  return (
    <Cartao titulo="O que se repete todo mês">
      {fatura.assinaturas.length === 0 ? (
        <p>Nenhuma assinatura apareceu nos últimos meses do extrato.</p>
      ) : (
        <>
          <p>Marque o que você não usa mais.</p>
          <ul className="pd-lista" aria-label="Assinaturas encontradas">
            {fatura.assinaturas.map((a) => (
              <li key={a.descricao}>
                <label className="pd-consentimento pd-lista-texto">
                  <input type="checkbox" checked={semUso.has(a.descricao)}
                    onChange={(e) => marcar(a.descricao, e.target.checked)} />
                  <span>
                    {a.descricao}
                    <br />
                    <span className="pd-apoio">Cobrada em {diaEMes(a.ultima)}</span>
                  </span>
                </label>
                <strong className="pd-num">{reais(a.valor_centavos)}</strong>
              </li>
            ))}
          </ul>
          <p role="status">
            {total > 0
              ? `Sem uso: ${reais(total)} por mês, ${reais(total * 12)} em um ano. Cancele no app ou no site do serviço.`
              : null}
          </p>
          <p className="pd-apoio">
            O PANDORA não cancela nada. A lista vem do extrato e pode deixar de fora cobranças com outro nome.
          </p>
        </>
      )}
    </Cartao>
  );
}

function Parcelas({ fatura }: { fatura: PrimeiraFatura }) {
  const { Cartao } = usePandora();
  return (
    <Cartao titulo="Parcelas que ainda vêm">
      {fatura.linha.length === 0 ? (
        <p>Nenhuma parcela à frente nos lançamentos e nas dívidas cadastradas.</p>
      ) : (
        <ol className="pd-lista" aria-label="Parcelas mês a mês">
          {fatura.linha.map((m) => (
            <li key={m.mes}>
              <span className="pd-lista-texto">
                <strong>{nomeDoMes(m.mes)}</strong>
                {m.mes === mesAtual() ? " (ainda neste mês)" : null}
                <br />
                <span className="pd-apoio">
                  {m.quantas} {m.quantas === 1 ? "parcela" : "parcelas"}
                  {m.percentual_da_renda ? ` · ${porcento(m.percentual_da_renda)} da renda` : null}
                  {m.terminam.length ? ` · termina: ${m.terminam.join(", ")}` : null}
                </span>
              </span>
              <strong className="pd-num">{reais(m.total_centavos)}</strong>
            </li>
          ))}
        </ol>
      )}
      <p className="pd-apoio">Antes de parcelar de novo, some a parcela nova ao mês mais cheio.</p>
    </Cartao>
  );
}

function DividirARenda({ fatura }: { fatura: PrimeiraFatura }) {
  const { Cartao } = usePandora();
  const d = fatura.divisao;
  if (!d) return null;
  const linhas: [string, number][] = [
    ["Essencial: casa, comida, transporte (50%)", d.essencial_centavos],
    ["O que você quer (30%)", d.desejos_centavos],
    ["Guardar (20%)", d.guardar_centavos],
  ];
  return (
    <Cartao titulo="Um ponto de partida para a renda">
      <ul className="pd-lista" aria-label="Divisão da renda">
        {linhas.map(([nome, valor]) => (
          <li key={nome}>
            <span className="pd-lista-texto">{nome}</span>
            <strong className="pd-num">{reais(valor)}</strong>
          </li>
        ))}
      </ul>
      <p className="pd-apoio">
        Sobre {reais(d.renda_centavos)} de renda.{" "}
        {d.essencial_medido_centavos > 0
          ? `Hoje o seu essencial está em ${reais(d.essencial_medido_centavos)}.`
          : "Os seus lançamentos não mostram gastos essenciais."}{" "}
        É uma referência, não uma regra: ajuste ao que cabe na sua vida.
      </p>
    </Cartao>
  );
}
