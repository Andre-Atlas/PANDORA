"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { Copiar } from "@/components/Copiar";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  listarLancamentosDoCuidado,
  marcarLancamentoDoCuidado,
  montarRelatorioDeCustos,
  obterCustosDoCuidado,
} from "@/lib/api/cliente";
import type { RelatorioDeCustos } from "@/lib/api/tipos";
import { diaEMes, nomeDoMes, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const buscar = async (sinal: AbortSignal) => {
  const [lancamentos, custos] = await Promise.all([listarLancamentosDoCuidado(sinal), obterCustosDoCuidado(sinal)]);
  return { lancamentos, custos };
};

/**
 * Quanto custa cuidar: a pessoa marca, entre as saídas, o que foi do cuidado, e o app soma e monta um texto
 * para dividir com a família. Só conta o que foi marcado. Nada é enviado a ninguém.
 */
export function Custos() {
  const { Cartao, SeloCalculado, BlocoCalculado } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(buscar);
  const acao = useAcao();

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Custo do cuidado" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") return <Carregando texto="Buscando as suas saídas…" />;
  const { lancamentos, custos } = carga.dados;
  const marcados = lancamentos.filter((l) => l.do_cuidado).length;

  return (
    <>
      <Cartao sobre="Cuidado" titulo="Quanto custa cuidar">
        {custos.linhas.length === 0 ? (
          <p>
            Marque abaixo o que foi gasto com o cuidado: cuidadora, remédios, fraldas, consultas. Eu somo, e você vê
            quanto é por mês.
          </p>
        ) : (
          <>
            <SeloCalculado />
            <p className="app-texto-grande">
              <strong>{reais(custos.media_mensal_centavos)}</strong> por mês, em média.
            </p>
            <p>
              Total de {reais(custos.total_centavos)} em {custos.por_mes.length}{" "}
              {custos.por_mes.length === 1 ? "mês" : "meses"}.
            </p>
            <ul className="pd-lista">
              {custos.por_mes.map((m) => (
                <li key={m.mes}>
                  <span className="pd-lista-texto">{nomeDoMes(m.mes)}</span>
                  <span>{reais(m.total_centavos)}</span>
                </li>
              ))}
            </ul>
            <details className="app-detalhes">
              <summary>Como foi calculado</summary>
              <BlocoCalculado linhas={custos.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
            </details>
          </>
        )}
      </Cartao>

      <Cartao sobre="Cuidado" titulo="O que foi do cuidado">
        <p className="pd-apoio">Saídas dos últimos meses. Marque as que foram do cuidado.</p>
        <Erro>{acao.erro}</Erro>
        {lancamentos.length === 0 ? (
          <p role="status">Não há saídas para marcar. Envie um extrato no Início.</p>
        ) : (
          <ul className="app-contatos" aria-label="Saídas recentes">
            {lancamentos.map((l) => (
              <li key={l.id}>
                <ConsentimentoControlado
                  marcado={l.do_cuidado}
                  onChange={(marcado) =>
                    void acao.executar(async () => {
                      await marcarLancamentoDoCuidado(l.id, marcado);
                      recarregar();
                    })
                  }
                >
                  {`${diaEMes(l.data)} · ${l.descricao} · ${reais(l.valor_centavos)}`}
                </ConsentimentoControlado>
              </li>
            ))}
          </ul>
        )}
        <p className="pd-apoio">
          {marcados === 0 ? "Nenhuma saída marcada." : `${marcados} marcada${marcados === 1 ? "" : "s"}.`}
        </p>
      </Cartao>

      {custos.linhas.length > 0 ? <Dividir /> : null}
    </>
  );
}

function Dividir() {
  const { Cartao } = usePandora();
  const acao = useAcao();
  const [pessoas, setPessoas] = useState("2");
  const [de, setDe] = useState("");
  const [relatorio, setRelatorio] = useState<RelatorioDeCustos | null>(null);

  function montar(evento: FormEvent) {
    evento.preventDefault();
    const n = Number(pessoas);
    if (!Number.isInteger(n) || n < 2 || n > 10) {
      acao.setErro("Diga entre 2 e 10 pessoas, contando quem pagou.");
      return;
    }
    void acao.executar(async () => setRelatorio(await montarRelatorioDeCustos(n, de.trim() || null)));
  }

  return (
    <Cartao sobre="Cuidado" titulo="Dividir com a família">
      <p>Eu monto um texto com cada gasto, o total e a divisão em partes iguais, para você levar à conversa.</p>
      <form className="app-formulario" onSubmit={montar} aria-label="Dividir os custos" noValidate>
        <Campo
          rotulo="Quantas pessoas dividem, contando você"
          inputMode="numeric"
          maxLength={2}
          value={pessoas}
          onChange={(e) => setPessoas(e.target.value)}
        />
        <Campo
          rotulo="Cuidado de quem (opcional)"
          maxLength={40}
          value={de}
          onChange={(e) => setDe(e.target.value)}
        />
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Montando…" : "Montar o texto"}</BotaoEnviar>
      </form>
      {relatorio ? (
        <div role="group" aria-label="Texto para a família">
          <p>
            Cada parte fica em <strong>{reais(relatorio.parte_centavos)}</strong>. Cada uma das outras{" "}
            {relatorio.pessoas - 1 === 1 ? "pessoa repassa" : "pessoas repassam"}{" "}
            <strong>{reais(relatorio.cada_outra_repassa_centavos)}</strong>.
          </p>
          <pre className="app-relatorio">{relatorio.texto}</pre>
          <Copiar texto={relatorio.texto} rotulo="Copiar o texto" />
        </div>
      ) : null}
    </Cartao>
  );
}
