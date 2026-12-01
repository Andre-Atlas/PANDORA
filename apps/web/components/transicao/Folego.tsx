"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao } from "@/components/useCarregar";
import { calcularFolego } from "@/lib/api/cliente";
import type { Folego as Resultado } from "@/lib/api/tipos";
import { centavosDeTexto, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { CamposDaSituacao } from "./CamposDaSituacao";
import { meses, paraAApi, type Situacao } from "./situacao";

const MAXIMO_DE_AJUSTES = 12;

/** O que a tela destaca e lê em voz alta. */
export function frasesDoFolego(f: Resultado): string[] {
  const frases = [
    f.passa_do_teto
      ? "Com esses números, o dinheiro dura 10 anos ou mais."
      : `Sem cortes, o dinheiro paga o essencial por cerca de ${meses(f.meses)}.`,
  ];
  if (f.meses_com_ajustes && !f.passa_do_teto)
    frases.push(
      `Com os ajustes, o essencial vai a ${reais(f.essencial_com_ajustes_centavos)} por mês e o fôlego a ` +
        `cerca de ${meses(f.meses_com_ajustes)}.`,
    );
  if (f.reavaliar_no_mes)
    frases.push(
      `Reavalie no mês ${f.reavaliar_no_mes}, quando o seguro-desemprego acaba: o que sai do dinheiro guardado ` +
        `passa de ${reais(f.sai_do_guardado_antes_centavos)} para ${reais(f.sai_do_guardado_depois_centavos)} por mês.`,
    );
  return frases;
}

export function Folego({ situacao, onSituacao }: { situacao: Situacao; onSituacao: (s: Situacao) => void }) {
  const { Cartao, Botao, SeloCalculado, BlocoCalculado } = usePandora();
  const acao = useAcao();
  const [ajustes, setAjustes] = useState([{ chave: 0, descricao: "", valor: "" }]);
  const [resultado, setResultado] = useState<Resultado | null>(null);

  const mudar = (chave: number, campo: "descricao" | "valor", texto: string) =>
    setAjustes((atual) => atual.map((a) => (a.chave === chave ? { ...a, [campo]: texto } : a)));

  function calcular(evento: FormEvent) {
    evento.preventDefault();
    setResultado(null);
    const base = paraAApi(situacao);
    if (typeof base === "string") return acao.setErro(base);
    const preenchidos = ajustes.filter((a) => a.descricao.trim() || a.valor.trim());
    const enviar = preenchidos.map((a) => ({
      descricao: a.descricao.trim(),
      economia_centavos: centavosDeTexto(a.valor.trim()) ?? 0,
    }));
    if (enviar.some((a) => !a.descricao || a.economia_centavos <= 0))
      return acao.setErro("Em cada ajuste, diga o que muda e quanto economiza por mês.");
    void acao.executar(async () => setResultado(await calcularFolego({ ...base, ajustes: enviar })));
  }

  return (
    <>
      <Cartao titulo="Quantos meses eu aguento?">
        <form className="app-formulario" onSubmit={calcular} aria-label="Calcular o fôlego" noValidate>
          <CamposDaSituacao valor={situacao} onChange={onSituacao} />
          <fieldset className="app-formulario">
            <legend className="app-rotulo">Cortes que você quer testar (opcional)</legend>
            <p className="pd-apoio">
              O app não sabe os preços: informe quanto cada mudança economiza. No plano de saúde da empresa, a lei
              permite continuar pagando o valor inteiro por um tempo (Lei 9.656/1998, art. 30): compare antes de trocar.
            </p>
            {ajustes.map((a, indice) => (
              <div key={a.chave}>
                <Campo rotulo={`O que muda (${indice + 1})`} maxLength={80} value={a.descricao}
                  onChange={(e) => mudar(a.chave, "descricao", e.target.value)} />
                <Campo rotulo={`Economia por mês (${indice + 1}) (R$)`} inputMode="decimal" maxLength={14}
                  value={a.valor} onChange={(e) => mudar(a.chave, "valor", e.target.value)} />
              </div>
            ))}
            {ajustes.length < MAXIMO_DE_AJUSTES ? (
              <Botao
                variante="fantasma"
                onClick={() =>
                  setAjustes((atual) => [...atual, { chave: atual.at(-1)!.chave + 1, descricao: "", valor: "" }])
                }
              >
                Mais um corte
              </Botao>
            ) : null}
          </fieldset>
          <Erro>{acao.erro}</Erro>
          <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Calculando…" : "Calcular o fôlego"}</BotaoEnviar>
        </form>
      </Cartao>

      <div role="status">
        {resultado ? (
          <Cartao tom="apoio" titulo={`Fôlego: ${meses(resultado.meses_com_ajustes ?? resultado.meses)}`}>
            <SeloCalculado />
            {frasesDoFolego(resultado).map((frase) => (
              <p key={frase}>{frase}</p>
            ))}
            <Ouvir texto={frasesDoFolego(resultado).join(" ")} rotulo="Ouvir o resultado" />
            <details className="app-detalhes">
              <summary>Mês a mês, sem cortes</summary>
              <ol className="pd-lista" aria-label="Dinheiro mês a mês">
                {resultado.linha.map((m) => (
                  <li key={m.numero}>
                    <span className="pd-lista-texto">
                      <strong>Mês {m.numero}</strong>
                      <br />
                      <span className="pd-apoio">
                        {m.entra_centavos ? `Entram ${reais(m.entra_centavos)} de seguro · ` : null}
                        saem {reais(m.sai_centavos)}
                      </span>
                    </span>
                    <strong className="pd-num">{reais(m.sobra_no_fim_centavos)}</strong>
                  </li>
                ))}
              </ol>
            </details>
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
