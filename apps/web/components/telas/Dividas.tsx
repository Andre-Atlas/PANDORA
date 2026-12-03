"use client";

import { useCallback, useState } from "react";
import { BotaoConfirmado } from "@/components/Campos";
import { CartaAoCredor } from "@/components/dividas/CartaAoCredor";
import { Envelopes } from "@/components/dividas/Envelopes";
import { RaioXDoChequeEspecial } from "@/components/dividas/RaioXDoChequeEspecial";
import { FormularioDivida } from "@/components/dividas/FormularioDivida";
import { JurosPagos } from "@/components/dividas/JurosPagos";
import { LinkMinhaFatura } from "@/components/dividas/LinkMinhaFatura";
import { PlanoDoVermelho } from "@/components/dividas/PlanoDoVermelho";
import { podeRenovar, SimularRenovacao } from "@/components/dividas/SimularRenovacao";
import { TrocaDeDivida } from "@/components/dividas/TrocaDeDivida";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar, type Carga } from "@/components/useCarregar";
import { calcularPlano, gerarDossie, listarDividas, removerDivida } from "@/lib/api/cliente";
import type { Divida, MetodoPlano, Plano } from "@/lib/api/tipos";
import { NOME_DA_MODALIDADE, NOME_DO_ALERTA } from "@/lib/dividas/nomes";
import { dataCurta, porcento, reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const METODOS: Record<string, MetodoPlano> = { Avalanche: "avalanche", "Bola de Neve": "bola_de_neve" };
const NOME_DO_METODO: Record<MetodoPlano, string> = { avalanche: "Avalanche", bola_de_neve: "Bola de Neve" };
const URGENTES: ReadonlySet<string> = new Set(["risco_corte", "credito_informal"]);

/**
 * Tela 3 da galeria: as dívidas na ordem do plano e o dossiê. Saldos, taxas,
 * ordem e prazos vêm dos motores da API; a tela só mostra.
 */
export function Dividas() {
  const { CabecalhoMito, Segmento, Botao, Cartao } = usePandora();
  const dividas = useCarregar(listarDividas);
  const [metodo, setMetodo] = useState<MetodoPlano>("avalanche");
  const buscarPlano = useCallback((sinal: AbortSignal) => calcularPlano(metodo, sinal), [metodo]);
  const plano = useCarregar(buscarPlano);
  const [formulario, setFormulario] = useState<"fechado" | "nova" | Divida>("fechado");

  // Muda quando uma dívida muda, para os envelopes serem refeitos.
  const [versao, setVersao] = useState(0);
  const recarregar = () => {
    dividas.recarregar();
    plano.recarregar();
    setVersao((n) => n + 1);
  };

  const lista = dividas.carga.tipo === "pronto" ? dividas.carga.dados : null;
  // O plano mostrado precisa ser do método escolhido agora.
  const calculado = plano.carga.tipo === "pronto" && plano.carga.dados.metodo === metodo ? plano.carga.dados : null;
  const temDividas = (lista?.length ?? 0) > 0;

  return (
    <>
      <CabecalhoMito titulo="Suas dívidas">
        {calculado && temDividas ? <p className="pd-valor-xl">{reais(calculado.total_dividas_centavos)}</p> : null}
        <p className="pd-mito-sub">
          {lista === null
            ? "Reunindo o que você deve."
            : lista.length === 0
              ? "Nenhuma dívida cadastrada."
              : `${lista.length} ${lista.length === 1 ? "dívida" : "dívidas"} no mapa.`}
        </p>
      </CabecalhoMito>

      <div className="pd-corpo">
        {dividas.carga.tipo === "carregando" ? <Carregando texto="Buscando as suas dívidas…" /> : null}
        {dividas.carga.tipo === "erro" ? (
          <Falha erro={dividas.carga.erro} titulo="Não consegui abrir as dívidas" onTentar={dividas.tentarDeNovo} />
        ) : null}

        {lista && lista.length === 0 ? (
          <div className="app-largura-toda">
            <Cartao titulo="Comece pelo que você lembra">
              <p>
                Cadastre uma dívida abaixo, ou conecte o banco no Início para trazer cartões e empréstimos do ambiente
                de testes.
              </p>
            </Cartao>
          </div>
        ) : null}

        {lista ? (
          <div className="app-largura-toda">
            <LinkMinhaFatura />
          </div>
        ) : null}

        {lista ? (
          <div className="app-largura-toda">
            <Envelopes key={versao} onMudanca={plano.recarregar} />
          </div>
        ) : null}

        {lista ? (
          <div className="app-largura-toda">
            <RaioXDoChequeEspecial temDivida={lista.some((d) => d.modalidade === "cheque_especial")} versao={versao} />
            <PlanoDoVermelho temDivida={lista.some((d) => d.modalidade === "cheque_especial")} versao={versao} />
          </div>
        ) : null}

        {lista && lista.length > 0 ? (
          <>
            <Segmento
              rotulo="Método de priorização"
              opcoes={Object.keys(METODOS)}
              valor={NOME_DO_METODO[metodo]}
              onChange={(nome) => setMetodo(METODOS[nome])}
            />
            <p className="pd-apoio">
              {metodo === "avalanche"
                ? "Avalanche começa pelo maior custo total (CET)."
                : "Bola de Neve começa pelo menor saldo."}
            </p>
            <div className="app-largura-toda">
              <ResumoDoPlano carga={plano.carga} plano={calculado} onTentar={plano.tentarDeNovo} />
            </div>
            <div className="app-largura-toda">
              <ListaDeDividas
                dividas={lista}
                plano={calculado}
                onEditar={(d) => setFormulario(d)}
                onRemovida={recarregar}
              />
            </div>
            {/* A chave desfaz um resultado antigo quando uma dívida muda. */}
            <div className="app-largura-toda">
              <TrocaDeDivida key={`troca-${versao}`} dividas={lista} />
            </div>
          </>
        ) : null}

        {lista ? (
          formulario === "fechado" ? (
            <Botao variante="secundario" bloco icone="documento" onClick={() => setFormulario("nova")}>
              Adicionar dívida
            </Botao>
          ) : (
            <Cartao titulo={formulario === "nova" ? "Nova dívida" : `Editar ${formulario.credor}`}>
              <FormularioDivida
                key={formulario === "nova" ? "nova" : formulario.id}
                divida={formulario === "nova" ? undefined : formulario}
                onCancelar={() => setFormulario("fechado")}
                onSalva={() => {
                  setFormulario("fechado");
                  recarregar();
                }}
              />
            </Cartao>
          )
        ) : null}

        {temDividas ? (
          <div className="app-largura-toda">
            <Dossie />
          </div>
        ) : null}
      </div>
    </>
  );
}

const prazo = (r: Plano["resultado"]) =>
  r.quita && r.meses != null
    ? `quita em ${r.meses} ${r.meses === 1 ? "mês" : "meses"}${
        r.juros_centavos != null ? `, com ${reais(r.juros_centavos)} de juros` : ""
      }`
    : "não quita as dívidas com a folga atual";

function ResumoDoPlano({
  carga,
  plano,
  onTentar,
}: {
  carga: Carga<Plano>;
  plano: Plano | null;
  onTentar: () => void;
}) {
  const { Cartao, SeloCalculado, BlocoCalculado, CitacaoCartao } = usePandora();
  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Plano de pagamento" onTentar={onTentar} />;
  if (!plano) return <Carregando texto="Montando o plano…" />;

  return (
    <>
      <Cartao sobre="Seu plano" titulo={`${NOME_DO_METODO[plano.metodo]} ${prazo(plano.resultado)}`}>
        <SeloCalculado />
        <ul className="pd-lista">
          <li>
            <span className="pd-lista-texto">Folga por mês para o plano</span>
            <strong className="pd-num">{reais(plano.folga_mensal_centavos)}</strong>
          </li>
          <li>
            <span className="pd-lista-texto">Soma das parcelas de hoje</span>
            <strong className="pd-num">{reais(plano.soma_parcelas_centavos)}</strong>
          </li>
        </ul>
        <p className="pd-apoio">
          Para comparar: {NOME_DO_METODO[plano.comparacao.metodo]} {prazo(plano.comparacao)}.
        </p>
        {plano.alertas.map((alerta) => (
          <p key={alerta} className="pd-apoio">
            {alerta}
          </p>
        ))}
        <details className="app-detalhes">
          <summary>Como foi calculado</summary>
          <BlocoCalculado linhas={plano.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
        </details>
      </Cartao>

      {plano.requer_repactuacao ? (
        <Cartao tom="alerta" titulo="As parcelas não cabem sem mexer no essencial">
          {plano.deficit_vital_centavos > 0 ? (
            <p>
              Faltam <strong className="pd-num">{reais(plano.deficit_vital_centavos)}</strong> por mês. Não é falha sua:
              a lei prevê renegociar todas as dívidas de uma vez, protegendo o mínimo existencial.
            </p>
          ) : (
            <p>A lei prevê renegociar todas as dívidas de uma vez, protegendo o mínimo existencial.</p>
          )}
          <CitacaoCartao
            norma="Lei 14.181/2021, art. 104-A"
            href="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/lei/L14181.htm"
            rotuloLink="Ler no Planalto"
          />
        </Cartao>
      ) : null}
    </>
  );
}

interface ListaProps {
  dividas: Divida[];
  plano: Plano | null;
  onEditar: (divida: Divida) => void;
  onRemovida: () => void;
}

/** O mínimo existencial no topo e as dívidas na ordem do plano; sem plano, na ordem da API. */
function ListaDeDividas({ dividas, plano, onEditar, onRemovida }: ListaProps) {
  const { LinhaDivida, Selo } = usePandora();
  const acao = useAcao();
  const naOrdem = plano?.ordem ?? [];
  const posicao = new Map(naOrdem.map((item) => [item.divida_id, item]));
  const ordenadas = [...dividas].sort(
    (a, b) => (posicao.get(a.id)?.posicao ?? Infinity) - (posicao.get(b.id)?.posicao ?? Infinity),
  );

  return (
    <>
      {plano ? (
        <LinhaDivida protegida nome="Mínimo existencial" valor={reais(plano.minimo_existencial_centavos)}>
          <div>
            <Selo tom="ok" icone="escudo">
              Intocável
            </Selo>
          </div>
          <p className="pd-apoio">Fica fora de qualquer plano (Lei 14.181/2021).</p>
        </LinhaDivida>
      ) : null}
      <Erro>{acao.erro}</Erro>
      {ordenadas.map((d) => {
        const item = posicao.get(d.id);
        return (
          <LinhaDivida key={d.id} ordem={item?.posicao} nome={d.credor} valor={reais(d.saldo_centavos)}>
            <p className="pd-apoio">
              {NOME_DA_MODALIDADE[d.modalidade]}
              {d.origem === "open_finance" ? " · veio do Open Finance" : null}
              {d.dias_atraso > 0 ? ` · ${d.dias_atraso} dias em atraso` : null}
            </p>
            {item ? (
              <p>
                <strong className="pd-num">{reais(item.pagamento_primeiro_mes_centavos)}</strong> no primeiro mês.{" "}
                {item.motivo}
              </p>
            ) : d.parcela_mensal_centavos != null ? (
              <p className="pd-num">
                Parcela de {reais(d.parcela_mensal_centavos)} por mês.{d.modalidade === "informal" ? " Fora do plano." : ""}
              </p>
            ) : null}
            {d.cet_anual != null ? (
              <p className="pd-apoio pd-num">
                CET {porcento(d.cet_anual)} ao ano
                {d.media_bcb_cet_anual != null
                  ? ` · média do Banco Central ${porcento(d.media_bcb_cet_anual)}${
                      d.data_da_media ? ` em ${dataCurta(d.data_da_media)}` : ""
                    }`
                  : null}
              </p>
            ) : null}
            {d.alertas.map((alerta) => (
              <div key={alerta.tipo}>
                <Selo tom={URGENTES.has(alerta.tipo) ? "alerta" : "neutro"} icone="lupa">
                  {NOME_DO_ALERTA[alerta.tipo]}
                </Selo>
                <p className="pd-apoio">{alerta.mensagem}</p>
              </div>
            ))}
            {d.nota ? <p className="pd-apoio">{d.nota}</p> : null}
            {podeRenovar(d) ? <SimularRenovacao divida={d} /> : null}
            {d.modalidade === "informal" ? (
              <>
                <p>
                  <a href="tel:190">Em caso de ameaça, ligar 190</a>
                </p>
                <JurosPagos key={d.atualizada_em} divida={d} />
              </>
            ) : d.saldo_centavos > 0 ? (
              <CartaAoCredor key={d.atualizada_em} divida={d} />
            ) : null}
            {d.modalidade === "consignado_inss" && !podeRenovar(d) ? (
              <p className="pd-apoio">Para simular uma renovação, informe a parcela e quantas faltam.</p>
            ) : null}
            <div className="app-acoes">
              <BotaoEditar nome={d.credor} onClick={() => onEditar(d)} />
              <BotaoConfirmado
                rotulo={`Remover ${d.credor}`}
                pergunta={`Remover a dívida com ${d.credor}?`}
                confirmar="Remover"
                desativado={acao.enviando}
                onConfirmar={() =>
                  void acao.executar(async () => {
                    await removerDivida(d.id);
                    onRemovida();
                  })
                }
              />
            </div>
          </LinhaDivida>
        );
      })}
    </>
  );
}

function BotaoEditar({ nome, onClick }: { nome: string; onClick: () => void }) {
  const { Botao } = usePandora();
  return (
    <Botao variante="fantasma" onClick={onClick}>
      Editar {nome}
    </Botao>
  );
}

/** Entrega o PDF para a pessoa salvar. Nada fica guardado no servidor. */
function salvarArquivo(arquivo: Blob, nome: string) {
  const endereco = URL.createObjectURL(arquivo);
  const link = document.createElement("a");
  link.href = endereco;
  link.download = nome;
  document.body.append(link);
  link.click();
  link.remove();
  // O navegador precisa do endereço até começar a baixar.
  setTimeout(() => URL.revokeObjectURL(endereco), 1000);
}

function Dossie() {
  const { Cartao, Botao } = usePandora();
  const acao = useAcao();
  const [pronto, setPronto] = useState(false);
  return (
    <Cartao sobre="Quando o banco não aceita" titulo="Dossiê de repactuação">
      <p>
        Reúne credores, mínimo existencial e proposta para levar ao Procon, à Defensoria ou ao CEJUSC. Nome e CPF ficam
        em branco, para preencher à mão.
      </p>
      <Erro>{acao.erro}</Erro>
      <p role="status" className="pd-apoio">
        {pronto ? "Dossiê gerado. Confira a pasta de downloads." : null}
      </p>
      <Botao
        variante="secundario"
        bloco
        icone="documento"
        desativado={acao.enviando}
        onClick={() =>
          void acao.executar(async () => {
            setPronto(false);
            salvarArquivo(await gerarDossie(), "dossie-repactuacao.pdf");
            setPronto(true);
          })
        }
      >
        {acao.enviando ? "Gerando…" : "Gerar dossiê em PDF"}
      </Botao>
    </Cartao>
  );
}
