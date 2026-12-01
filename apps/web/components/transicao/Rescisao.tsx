"use client";

import { useId, useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao } from "@/components/useCarregar";
import { TAMANHO_MAXIMO_DO_ANEXO } from "@/lib/anexos";
import { conferirRescisao } from "@/lib/api/cliente";
import type { CausaDaSaida, ConferenciaDaRescisao, ItemDaRescisao } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const CAUSAS: [CausaDaSaida | "", string][] = [
  ["", "O que estiver no documento"],
  ["sem_justa_causa", "Demissão sem justa causa"],
  ["justa_causa", "Demissão por justa causa"],
  ["pedido_de_demissao", "Eu pedi demissão"],
];

const SITUACOES = {
  confere: { tom: "ok", texto: "Confere" },
  diferente: { tom: "alerta", texto: "Diferente" },
  nao_conferido: { tom: "neutro", texto: "Não conferido" },
} as const;

/** O resumo no topo do resultado. Só repete o que a API calculou. */
export function resumoDaRescisao(c: ConferenciaDaRescisao): string {
  const diferentes = c.itens.filter((i) => i.situacao === "diferente").length;
  const conferidos = c.itens.filter((i) => i.situacao === "confere").length;
  if (diferentes)
    return c.a_menor_centavos > 0
      ? `${reais(c.a_menor_centavos)} aparecem a menos na conta. Peça a memória de cálculo antes de dar quitação.`
      : `${diferentes} ${diferentes === 1 ? "linha não bate" : "linhas não batem"} com a conta.`;
  if (conferidos)
    return `${conferidos} ${conferidos === 1 ? "linha confere" : "linhas conferem"} e nenhuma ficou diferente.`;
  return "Não deu para conferir nenhuma linha. Veja o que falta em cada uma.";
}

export function Rescisao({ onUsarNoFolego }: { onUsarNoFolego: (caixa: number | null, saida: string) => void }) {
  const [resultado, setResultado] = useState<ConferenciaDaRescisao | null>(null);
  return resultado ? (
    <Resultado conferencia={resultado} onOutra={() => setResultado(null)} onUsar={onUsarNoFolego} />
  ) : (
    <Pedido onResultado={setResultado} />
  );
}

function Pedido({ onResultado }: { onResultado: (c: ConferenciaDaRescisao) => void }) {
  const { Cartao } = usePandora();
  const acao = useAcao();
  const idTrct = useId();
  const idFgts = useId();
  const [trct, setTrct] = useState<File | undefined>();
  const [fgts, setFgts] = useState<File | undefined>();
  const [salario, setSalario] = useState("");
  const [admissao, setAdmissao] = useState("");
  const [afastamento, setAfastamento] = useState("");
  const [causa, setCausa] = useState<CausaDaSaida | "">("");
  const [saque, setSaque] = useState("");

  function conferir(evento: FormEvent) {
    evento.preventDefault();
    const valor = salario.trim() ? centavosDeTexto(salario.trim()) : undefined;
    if (valor === null || (valor !== undefined && valor <= 0)) return acao.setErro("Confira o salário digitado.");
    if (!trct && !fgts && !(valor && admissao && afastamento))
      return acao.setErro("Envie o termo de rescisão ou o extrato do FGTS, ou digite o salário e as duas datas.");
    if ([trct, fgts].some((a) => a && a.size > TAMANHO_MAXIMO_DO_ANEXO))
      return acao.setErro("Cada arquivo pode ter até 5 MB.");
    void acao.executar(async () =>
      onResultado(
        await conferirRescisao({
          trct,
          fgts,
          salario: valor,
          admissao,
          afastamento,
          causa: causa || undefined,
          saqueAniversario: saque ? saque === "sim" : undefined,
        }),
      ),
    );
  }

  const arquivo = (id: string, rotulo: string, onArquivo: (a: File | undefined) => void) => (
    <div className="app-campo-grupo">
      <label className="app-rotulo" htmlFor={id}>
        {rotulo}
      </label>
      <input id={id} className="app-campo" type="file" accept="application/pdf"
        onChange={(e) => onArquivo(e.target.files?.[0])} />
    </div>
  );

  return (
    <Cartao titulo="Me pagaram tudo certo?">
      <p>
        Envie os PDFs. Eles são lidos para a conta e não ficam guardados. CPF, PIS e nomes não aparecem no resultado.
      </p>
      <form className="app-formulario" onSubmit={conferir} aria-label="Conferir a rescisão" noValidate>
        {arquivo(idTrct, "Termo de rescisão (PDF)", setTrct)}
        {arquivo(idFgts, "Extrato do FGTS (PDF)", setFgts)}
        <details className="app-detalhes">
          <summary>Digitar ou corrigir os dados</summary>
          <p className="pd-apoio">O que você digitar vale mais que o que for lido no documento.</p>
          <Campo rotulo="Salário do mês da saída (R$)" inputMode="decimal" maxLength={14} value={salario}
            onChange={(e) => setSalario(e.target.value)} />
          <Campo rotulo="Data de entrada na empresa" type="date" value={admissao}
            onChange={(e) => setAdmissao(e.target.value)} />
          <Campo rotulo="Data da saída" type="date" value={afastamento}
            onChange={(e) => setAfastamento(e.target.value)} />
          <Selecao rotulo="Motivo da saída" value={causa}
            onChange={(e) => setCausa(e.target.value as CausaDaSaida | "")}>
            {CAUSAS.map(([valor, nome]) => (
              <option key={valor} value={valor}>
                {nome}
              </option>
            ))}
          </Selecao>
          <Selecao rotulo="Você está no saque-aniversário do FGTS?" value={saque}
            onChange={(e) => setSaque(e.target.value)}>
            <option value="">O que estiver no extrato</option>
            <option value="sim">Sim</option>
            <option value="nao">Não</option>
          </Selecao>
        </details>
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Conferindo…" : "Conferir"}</BotaoEnviar>
      </form>
    </Cartao>
  );
}

function Lei({ base, link }: { base: string; link: string }) {
  if (!base) return null;
  return (
    <p className="pd-apoio">
      Base legal:{" "}
      <a href={link} target="_blank" rel="noreferrer">
        {base}
      </a>
    </p>
  );
}

function Linha({ item }: { item: ItemDaRescisao }) {
  const { Cartao, Selo } = usePandora();
  const situacao = SITUACOES[item.situacao];
  return (
    <Cartao titulo={item.titulo} tom={item.situacao === "diferente" ? "alerta" : undefined}>
      <Selo tom={situacao.tom}>{situacao.texto}</Selo>
      <p className="pd-num">
        {item.no_documento_centavos != null ? `No documento: ${reais(item.no_documento_centavos)}` : null}
        {item.no_documento_centavos != null && item.esperado_centavos != null ? " · " : null}
        {item.esperado_centavos != null ? `Pela conta: ${reais(item.esperado_centavos)}` : null}
      </p>
      <p>{item.explicacao}</p>
      <Lei base={item.base_legal} link={item.link} />
    </Cartao>
  );
}

function Resultado({
  conferencia: c,
  onOutra,
  onUsar,
}: {
  conferencia: ConferenciaDaRescisao;
  onOutra: () => void;
  onUsar: (caixa: number | null, saida: string) => void;
}) {
  const { Cartao, Botao, SeloCalculado, BlocoCalculado } = usePandora();
  const resumo = resumoDaRescisao(c);
  const fgts = c.fgts;
  const falado = [resumo, ...(fgts?.paragrafos.map((p) => p.texto) ?? [])].join(" ");
  return (
    <>
      <div role="status">
        <Cartao tom={c.itens.some((i) => i.situacao === "diferente") ? "alerta" : "ok"} titulo="Resultado">
          {c.itens.length ? <p>{resumo}</p> : null}
          {c.recebe_centavos != null ? <p>Rescisão líquida mais a multa: {reais(c.recebe_centavos)}.</p> : null}
          {c.contrato_ate && c.contrato_ate !== c.afastamento ? (
            <p>Contando o aviso, o contrato vai até {dataCurta(c.contrato_ate)}.</p>
          ) : null}
          {c.avisos.map((aviso) => (
            <p key={aviso} className="pd-apoio">
              {aviso}
            </p>
          ))}
          <Ouvir texto={falado} rotulo="Ouvir o resultado" />
        </Cartao>
      </div>
      {c.itens.map((item) => (
        <Linha key={item.codigo} item={item} />
      ))}
      {fgts ? (
        <Cartao titulo="O seu FGTS">
          <ul className="pd-lista" aria-label="Valores do FGTS">
            {(
              [
                ["Saldo na conta", fgts.saldo_centavos],
                ["Comprometido com a antecipação", fgts.alienado_centavos],
                ["Multa de 40%", fgts.multa_centavos],
              ] as const
            ).map(([nome, valor]) =>
              valor != null ? (
                <li key={nome}>
                  <span className="pd-lista-texto">{nome}</span>
                  <strong className="pd-num">{reais(valor)}</strong>
                </li>
              ) : null,
            )}
          </ul>
          {fgts.paragrafos.map((p) => (
            <div key={p.texto}>
              <p>{p.texto}</p>
              <Lei base={p.base_legal} link={p.link} />
            </div>
          ))}
        </Cartao>
      ) : null}
      <SeloCalculado />
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={c.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
      <Botao bloco onClick={() => onUsar(c.recebe_centavos, c.afastamento ?? "")}>
        Ver quanto o dinheiro dura
      </Botao>
      <Botao bloco variante="secundario" onClick={onOutra}>
        Conferir outro documento
      </Botao>
    </>
  );
}
