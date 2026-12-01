"use client";

import { useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao } from "@/components/useCarregar";
import { compararDecisoes } from "@/lib/api/cliente";
import type { MatrizDeDecisoes, OpcaoDeDecisao, TipoDeDecisao } from "@/lib/api/tipos";
import { centavosDeTexto, dataCurta, porcento, reais, taxaDeTexto } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { CamposDaSituacao } from "./CamposDaSituacao";
import { meses, paraAApi, type Situacao } from "./situacao";

const TIPOS: [TipoDeDecisao, string][] = [
  ["guardar", "Guardar com resgate no mesmo dia"],
  ["amortizar", "Abater uma dívida ou financiamento"],
  ["com_carencia", "Aplicação com carência (como previdência)"],
  ["negocio", "Colocar num negócio ou franquia"],
];

const MAXIMO_DE_OPCOES = 6;

interface Rascunho {
  chave: number;
  tipo: TipoDeDecisao;
  descricao: string;
  valor: string;
  carencia: string;
  reducao: string;
  juros: string;
  parcelas: string;
  prazo: string;
}

const novo = (chave: number): Rascunho => ({
  chave,
  tipo: "guardar",
  descricao: "",
  valor: "",
  carencia: "",
  reducao: "",
  juros: "",
  parcelas: "",
  prazo: "",
});

const inteiro = (texto: string) => (/^\d+$/.test(texto.trim()) && Number(texto) > 0 ? Number(texto) : null);

/** Uma opção digitada no formato da API, ou o que falta nela. */
export function opcaoParaAApi(o: Rascunho, numero: number): OpcaoDeDecisao | string {
  const onde = `Na opção ${numero}`;
  const valor = centavosDeTexto(o.valor.trim());
  if (valor === null || valor <= 0) return `${onde}, informe o valor.`;
  const opcao: OpcaoDeDecisao = { tipo: o.tipo, descricao: o.descricao.trim(), valor_centavos: valor };
  if (o.prazo) opcao.prazo_da_oferta = o.prazo;
  if (o.tipo === "com_carencia") {
    const carencia = inteiro(o.carencia);
    if (!carencia) return `${onde}, informe a carência em meses.`;
    opcao.carencia_meses = carencia;
  }
  if (o.tipo === "amortizar") {
    if (o.reducao.trim()) {
      const reducao = centavosDeTexto(o.reducao.trim());
      if (reducao === null || reducao <= 0) return `${onde}, confira quanto a parcela cai.`;
      opcao.reducao_na_parcela_centavos = reducao;
    } else if (o.juros.trim() || o.parcelas.trim()) {
      const juros = taxaDeTexto(o.juros);
      const parcelas = inteiro(o.parcelas);
      if (juros === null || !parcelas) return `${onde}, para estimar informe os juros ao mês e as parcelas.`;
      opcao.juros_ao_mes_pct = juros;
      opcao.parcelas_restantes = parcelas;
    }
  }
  return opcao;
}

export function Decisoes({ situacao, onSituacao }: { situacao: Situacao; onSituacao: (s: Situacao) => void }) {
  const { Cartao, Botao } = usePandora();
  const acao = useAcao();
  const [opcoes, setOpcoes] = useState<Rascunho[]>([novo(0)]);
  const [resultado, setResultado] = useState<MatrizDeDecisoes | null>(null);

  const mudar = (chave: number, campos: Partial<Rascunho>) =>
    setOpcoes((atual) => atual.map((o) => (o.chave === chave ? { ...o, ...campos } : o)));

  function comparar(evento: FormEvent) {
    evento.preventDefault();
    setResultado(null);
    const base = paraAApi(situacao);
    if (typeof base === "string") return acao.setErro(base);
    const enviar: OpcaoDeDecisao[] = [];
    for (const [indice, rascunho] of opcoes.entries()) {
      const opcao = opcaoParaAApi(rascunho, indice + 1);
      if (typeof opcao === "string") return acao.setErro(opcao);
      enviar.push(opcao);
    }
    void acao.executar(async () =>
      setResultado(await compararDecisoes({ ...base, opcoes: enviar, saida: situacao.saida || undefined })),
    );
  }

  return (
    <>
      <Cartao titulo="A mesma régua para cada opção">
        <p>Para cada ideia: quanto do dinheiro vai, quando volta, o que se pode perder e quantos meses sobram.</p>
        <form className="app-formulario" onSubmit={comparar} aria-label="Comparar decisões" noValidate>
          <CamposDaSituacao valor={situacao} onChange={onSituacao} />
          <Campo rotulo="Data da saída do emprego" type="date" value={situacao.saida}
            onChange={(e) => onSituacao({ ...situacao, saida: e.target.value })} />
          {opcoes.map((o, indice) => (
            <fieldset key={o.chave} className="app-formulario">
              <legend className="app-rotulo">Opção {indice + 1}</legend>
              <Selecao rotulo="Tipo" value={o.tipo}
                onChange={(e) => mudar(o.chave, { tipo: e.target.value as TipoDeDecisao })}>
                {TIPOS.map(([valor, nome]) => (
                  <option key={valor} value={valor}>
                    {nome}
                  </option>
                ))}
              </Selecao>
              <Campo rotulo="Nome da opção" maxLength={80} value={o.descricao}
                onChange={(e) => mudar(o.chave, { descricao: e.target.value })} />
              <Campo rotulo="Valor (R$)" inputMode="decimal" maxLength={14} value={o.valor}
                onChange={(e) => mudar(o.chave, { valor: e.target.value })} />
              {o.tipo === "com_carencia" ? (
                <Campo rotulo="Carência em meses" inputMode="numeric" maxLength={3} value={o.carencia}
                  onChange={(e) => mudar(o.chave, { carencia: e.target.value })} />
              ) : null}
              {o.tipo === "amortizar" ? (
                <>
                  <Campo rotulo="Quanto a parcela cai por mês (R$)" dica="Peça a simulação ao banco."
                    inputMode="decimal" maxLength={14} value={o.reducao}
                    onChange={(e) => mudar(o.chave, { reducao: e.target.value })} />
                  <details className="app-detalhes">
                    <summary>Não sei: estimar pelos juros</summary>
                    <Campo rotulo="Juros do contrato ao mês (%)" inputMode="decimal" maxLength={6} value={o.juros}
                      onChange={(e) => mudar(o.chave, { juros: e.target.value })} />
                    <Campo rotulo="Parcelas que faltam" inputMode="numeric" maxLength={3} value={o.parcelas}
                      onChange={(e) => mudar(o.chave, { parcelas: e.target.value })} />
                  </details>
                </>
              ) : null}
              {o.tipo !== "guardar" ? (
                <Campo rotulo="A oferta vence em (opcional)" type="date" value={o.prazo}
                  onChange={(e) => mudar(o.chave, { prazo: e.target.value })} />
              ) : null}
              {opcoes.length > 1 ? (
                <Botao variante="fantasma"
                  onClick={() => setOpcoes((atual) => atual.filter((x) => x.chave !== o.chave))}>
                  Tirar a opção {indice + 1}
                </Botao>
              ) : null}
            </fieldset>
          ))}
          {opcoes.length < MAXIMO_DE_OPCOES ? (
            <Botao variante="secundario"
              onClick={() => setOpcoes((atual) => [...atual, novo(atual.at(-1)!.chave + 1)])}>
              Mais uma opção
            </Botao>
          ) : null}
          <Erro>{acao.erro}</Erro>
          <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Comparando…" : "Comparar"}</BotaoEnviar>
        </form>
      </Cartao>

      <div role="status">{resultado ? <Matriz matriz={resultado} /> : null}</div>
      <Mensalidade />
    </>
  );
}

function Matriz({ matriz: m }: { matriz: MatrizDeDecisoes }) {
  const { Cartao, Selo, SeloCalculado, BlocoCalculado } = usePandora();
  const falado = [
    `Hoje o fôlego é de ${meses(m.meses_hoje)}.`,
    ...m.linhas.map((l) => `${l.descricao}: o fôlego fica em ${meses(l.meses_depois)}.`),
    m.principio,
  ].join(" ");
  return (
    <>
      <Cartao tom="apoio" titulo={`Hoje: ${meses(m.meses_hoje)} de fôlego`}>
        <SeloCalculado />
        <p>{m.principio}</p>
        {m.espera_ate ? (
          <p>
            Sugestão: nenhuma decisão acima de R$ 5.000 antes de {dataCurta(m.espera_ate)}. Pressa é sinal para parar.
          </p>
        ) : null}
        <Ouvir texto={falado} rotulo="Ouvir a comparação" />
      </Cartao>
      {m.linhas.map((l, indice) => (
        <Cartao key={`${indice}-${l.descricao}`} titulo={l.descricao} tom={l.alertas.length ? "alerta" : undefined}>
          {l.pede_espera ? <Selo tom="alerta">Espere antes de decidir</Selo> : null}
          <ul className="pd-lista" aria-label={`Critérios de ${l.descricao}`}>
            <li>
              <span className="pd-lista-texto">Valor ({porcento(l.percentual_do_caixa)} do dinheiro)</span>
              <strong className="pd-num">{reais(l.valor_centavos)}</strong>
            </li>
            <li>
              <span className="pd-lista-texto">Fôlego depois</span>
              <strong className="pd-num">{meses(l.meses_depois)}</strong>
            </li>
            {l.reducao_na_parcela_centavos != null ? (
              <li>
                <span className="pd-lista-texto">
                  Parcela cai por mês{l.reducao_estimada ? " (estimativa)" : ""}
                </span>
                <strong className="pd-num">{reais(l.reducao_na_parcela_centavos)}</strong>
              </li>
            ) : null}
          </ul>
          <p>
            <strong>Liquidez:</strong> {l.liquidez}
          </p>
          <p>
            <strong>Risco:</strong> {l.risco}
          </p>
          {l.alertas.map((alerta) => (
            <p key={alerta}>{alerta}</p>
          ))}
          <details className="app-detalhes">
            <summary>Perguntas para fazer antes</summary>
            <ul>
              {l.perguntas.map((pergunta) => (
                <li key={pergunta}>{pergunta}</li>
              ))}
            </ul>
          </details>
        </Cartao>
      ))}
      <p className="pd-apoio">{m.criterios_para_guardar}</p>
      <p className="pd-apoio">{m.sem_indicacao}</p>
      <details className="app-detalhes">
        <summary>Como foi calculado</summary>
        <BlocoCalculado linhas={m.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
      </details>
    </>
  );
}

/** Só abre quando a pessoa pede (ficha da Fernanda): sem alarme e sem indicar caminho. */
function Mensalidade() {
  return (
    <details className="app-detalhes">
      <summary>Se uma mensalidade de faculdade pesar</summary>
      <ul>
        <li>Pergunte na faculdade se há bolsa, desconto ou revisão quando a renda da família cai.</li>
        <li>Veja os prazos e as regras do Fies, o financiamento estudantil do governo federal.</li>
        <li>
          Antes de trancar, leia no contrato o que acontece com as mensalidades, a multa e o prazo para voltar.
        </li>
      </ul>
      <p className="pd-apoio">Para testar o efeito no fôlego, use um corte com o valor que mudaria por mês.</p>
    </details>
  );
}
