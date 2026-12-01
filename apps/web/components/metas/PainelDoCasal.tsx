"use client";

import { useState, type FormEvent } from "react";
import { BotaoLink } from "@/components/BotaoLink";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { Copiar } from "@/components/Copiar";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  aceitarPainel,
  autorizarPainel,
  consultarConviteDoPainel,
  convidarParaPainel,
  listarConsentimentos,
  mostrarMetasNoPainel,
  obterPainel,
  revogarConsentimento,
  sairDoPainel,
} from "@/lib/api/cliente";
import type { ConviteDoCasalPrevia, PainelDoCasal as Painel } from "@/lib/api/tipos";
import { dataCurta, reais } from "@/lib/formato";
import { ROTA_CONTA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Sair também retira a autorização: um painel novo pede de novo. */
async function sair() {
  await sairDoPainel();
  const todos = await listarConsentimentos();
  for (const c of todos.filter((x) => x.ativo && x.finalidade === "painel_do_casal")) {
    await revogarConsentimento(c.id);
  }
}

/**
 * Painel do Casal (RF16): as duas pessoas aceitam, e só aparecem as metas que cada uma escolher e o saldo
 * previsto somado. Quem monta a soma é a API; nenhum gasto de uma chega à outra.
 */
export function PainelDoCasal() {
  const { Cartao } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(obterPainel);
  // Fica aqui: ao criar o convite a tela muda de estado, e o código não pode sumir junto.
  const [codigo, setCodigo] = useState<string | null>(null);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Painel do casal" onTentar={tentarDeNovo} />;
  return (
    <Cartao sobre="A dois, se as duas pessoas quiserem" titulo="Painel do casal">
      {carga.tipo === "carregando" ? <Carregando texto="Buscando o painel…" /> : null}
      {carga.tipo === "pronto" ? (
        <>
          {carga.dados.situacao === "sem_painel" ? (
            <SemPainel
              painel={carga.dados}
              onConvidou={(novo) => {
                setCodigo(novo);
                recarregar();
              }}
              onEntrou={recarregar}
            />
          ) : null}
          {carga.dados.situacao === "convite_enviado" ? (
            <ConviteEnviado painel={carga.dados} codigo={codigo} onMudou={recarregar} />
          ) : null}
          {carga.dados.situacao === "pausado" ? <Pausado painel={carga.dados} onMudou={recarregar} /> : null}
          {carga.dados.situacao === "ativo" ? <Ativo painel={carga.dados} onMudou={recarregar} /> : null}
        </>
      ) : null}
    </Cartao>
  );
}

function OQueAparece({ aparece, naoAparece, deducao }: { aparece: string[]; naoAparece: string; deducao: string }) {
  return (
    <>
      <p>Aparece para as duas pessoas:</p>
      <ul>
        {aparece.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <p>Não aparece: {naoAparece}</p>
      <p className="pd-apoio">{deducao}</p>
    </>
  );
}

function SemPainel({
  painel,
  onConvidou,
  onEntrou,
}: {
  painel: Painel;
  onConvidou: (codigo: string) => void;
  onEntrou: () => void;
}) {
  return (
    <>
      <p>Para conversar sobre dinheiro olhando o que é dos dois, sem mostrar o que cada um gasta.</p>
      <details className="app-detalhes">
        <summary>O que aparece</summary>
        <OQueAparece aparece={painel.aparece} naoAparece={painel.nao_aparece} deducao={painel.deducao} />
      </details>
      <details className="app-detalhes">
        <summary>Convidar alguém</summary>
        <Convidar consentido={painel.consentimento_ativo} onConvidou={onConvidou} />
      </details>
      <details className="app-detalhes">
        <summary>Tenho um código</summary>
        <Entrar onEntrou={onEntrou} />
      </details>
    </>
  );
}

function Convidar({ consentido, onConvidou }: { consentido: boolean; onConvidou: (codigo: string) => void }) {
  const acao = useAcao();
  const [seuNome, setSeuNome] = useState("");
  const [nome, setNome] = useState("");

  function convidar(evento: FormEvent) {
    evento.preventDefault();
    if (!seuNome.trim() || !nome.trim()) return acao.setErro("Escreva o seu nome e o nome da outra pessoa.");
    void acao.executar(async () => {
      if (!consentido) await autorizarPainel();
      const criado = await convidarParaPainel(seuNome.trim(), nome.trim());
      onConvidou(criado.codigo);
    });
  }

  return (
    <form className="app-formulario" onSubmit={convidar} aria-label="Convite do painel" noValidate>
      <Campo rotulo="Seu nome no painel" maxLength={40} value={seuNome} onChange={(e) => setSeuNome(e.target.value)} />
      <Campo rotulo="Nome de quem você vai convidar" maxLength={40} value={nome} onChange={(e) => setNome(e.target.value)} />
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>{consentido ? "Gerar o código" : "Autorizar e gerar o código"}</BotaoEnviar>
    </form>
  );
}

function Entrar({ onEntrou }: { onEntrou: () => void }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [codigo, setCodigo] = useState("");
  const [previa, setPrevia] = useState<ConviteDoCasalPrevia | null>(null);

  function consultar(evento: FormEvent) {
    evento.preventDefault();
    if (!codigo.trim()) return acao.setErro("Cole o código que você recebeu.");
    void acao.executar(async () => setPrevia(await consultarConviteDoPainel(codigo.trim())));
  }

  return (
    <>
      <form className="app-formulario" onSubmit={consultar} aria-label="Aceitar convite" noValidate>
        <Campo
          rotulo="Código do painel"
          autoComplete="off"
          autoCapitalize="characters"
          value={codigo}
          onChange={(e) => {
            setCodigo(e.target.value);
            setPrevia(null);
          }}
        />
        <Erro>{acao.erro}</Erro>
        {previa ? null : <BotaoEnviar desativado={acao.enviando}>Ver o convite</BotaoEnviar>}
      </form>
      {previa ? (
        <div className="app-resultado" role="group" aria-label="Convite para o painel">
          <p>
            <strong>{previa.de}</strong> convidou você ({previa.para}) para um painel a dois.
          </p>
          <OQueAparece aparece={previa.aparece} naoAparece={previa.nao_aparece} deducao={previa.deducao} />
          <Botao
            variante="secundario"
            desativado={acao.enviando}
            onClick={() =>
              void acao.executar(async () => {
                await autorizarPainel();
                await aceitarPainel(codigo.trim());
                onEntrou();
              })
            }
          >
            Autorizar e entrar no painel
          </Botao>
        </div>
      ) : null}
    </>
  );
}

function Sair({ rotulo, pergunta, onMudou }: { rotulo: string; pergunta: string; onMudou: () => void }) {
  const acao = useAcao();
  return (
    <>
      <BotaoConfirmado
        rotulo={rotulo}
        pergunta={pergunta}
        confirmar={rotulo}
        desativado={acao.enviando}
        onConfirmar={() =>
          void acao.executar(async () => {
            await sair();
            onMudou();
          })
        }
      />
      <Erro>{acao.erro}</Erro>
    </>
  );
}

function ConviteEnviado({ painel, codigo, onMudou }: { painel: Painel; codigo: string | null; onMudou: () => void }) {
  return (
    <>
      <p role="status">
        Esperando {painel.com} aceitar
        {painel.convite_expira_em ? `, até ${dataCurta(painel.convite_expira_em)}` : ""}.
      </p>
      {codigo ? (
        <div className="app-convite" role="group" aria-label="Código do convite">
          <p>
            Passe este código para {painel.com}. Em Metas e previsão, no Painel do casal, a pessoa toca em “Tenho um
            código”. Vale uma vez e não aparece de novo.
          </p>
          <p className="app-codigo">
            {codigo.slice(0, 4)} {codigo.slice(4)}
          </p>
          <Copiar texto={codigo} rotulo="Copiar código" />
        </div>
      ) : null}
      <Sair rotulo="Cancelar o convite" pergunta="Cancelar? O código deixa de valer." onMudou={onMudou} />
    </>
  );
}

const PERGUNTA_DE_SAIDA = "Sair? O painel some para as duas pessoas.";

function Pausado({ painel, onMudou }: { painel: Painel; onMudou: () => void }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  return (
    <>
      <p role="status">Painel pausado: falta a autorização de uma das duas pessoas. Nada aparece para nenhuma.</p>
      {!painel.consentimento_ativo ? (
        <Botao
          variante="secundario"
          desativado={acao.enviando}
          onClick={() =>
            void acao.executar(async () => {
              await autorizarPainel();
              onMudou();
            })
          }
        >
          Autorizar de novo
        </Botao>
      ) : null}
      <Erro>{acao.erro}</Erro>
      <Sair rotulo="Sair do painel" pergunta={PERGUNTA_DE_SAIDA} onMudou={onMudou} />
    </>
  );
}

function Ativo({ painel, onMudou }: { painel: Painel; onMudou: () => void }) {
  return (
    <>
      <p>Com {painel.com}.</p>
      <SaldoJunto painel={painel} />
      <h3 className="app-subtitulo">Metas de vocês</h3>
      {painel.metas.length === 0 ? (
        <p className="pd-apoio">Nenhuma meta no painel ainda. Cada pessoa escolhe as suas.</p>
      ) : (
        <ul className="pd-lista">
          {painel.metas.map((m) => (
            <li key={m.id}>
              <span className="pd-lista-texto">
                <strong>{m.nome}</strong> · {m.minha ? "sua" : `de ${m.de}`}
                <span className="pd-apoio app-linha-propria">
                  {reais(m.guardado_centavos)} de {reais(m.alvo_centavos)}
                  {m.aporte_mensal_centavos && m.prazo
                    ? `. Para chegar até ${dataCurta(m.prazo)}: ${reais(m.aporte_mensal_centavos)} por mês.`
                    : "."}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
      <EscolherMetas painel={painel} onMudou={onMudou} />
      <details className="app-detalhes">
        <summary>O que aparece</summary>
        <OQueAparece aparece={painel.aparece} naoAparece={painel.nao_aparece} deducao={painel.deducao} />
      </details>
      <Sair rotulo="Sair do painel" pergunta={PERGUNTA_DE_SAIDA} onMudou={onMudou} />
    </>
  );
}

function SaldoJunto({ painel }: { painel: Painel }) {
  const { Selo, SeloCalculado, BlocoCalculado } = usePandora();
  const s = painel.saldo;
  if (!s) {
    const eu = painel.seu_nome != null && painel.sem_saldo.includes(painel.seu_nome);
    return (
      <>
        <p>
          Para somar o saldo, falta {painel.sem_saldo.join(" e ")} informar o saldo de hoje e ter um mês de extrato.
        </p>
        {eu ? (
          <BotaoLink href={ROTA_CONTA} variante="fantasma">
            Informar o meu saldo
          </BotaoLink>
        ) : null}
      </>
    );
  }
  return (
    <div className="app-resultado">
      <table className="app-tabela">
        <caption className="pd-apoio">Saldo de vocês, somado</caption>
        <tbody>
          <tr>
            <th scope="row">Hoje</th>
            <td className="pd-num">{reais(s.hoje_centavos)}</td>
          </tr>
          <tr>
            <th scope="row">Menor ponto, em {dataCurta(s.menor_em)}</th>
            <td className="pd-num">{reais(s.menor_centavos)}</td>
          </tr>
          <tr>
            <th scope="row">Previsto em {dataCurta(s.ate)}</th>
            <td className="pd-num">{reais(s.fim_centavos)}</td>
          </tr>
        </tbody>
      </table>
      {s.menor_centavos < 0 ? (
        <div role="note" aria-label="Saldo junto no vermelho" className="app-resultado">
          <Selo tom="alerta" icone="alerta">
            Atenção
          </Selo>
          <p>
            {s.menor_centavos === s.hoje_centavos
              ? `Juntos, o saldo está ${reais(-s.menor_centavos)} negativo hoje. É o ponto mais baixo dos próximos 30 dias.`
              : `Juntos, o saldo deve ficar ${reais(-s.menor_centavos)} negativo em ${dataCurta(s.menor_em)}.`}
          </p>
        </div>
      ) : null}
      <div>
        <SeloCalculado />
      </div>
      {painel.calculo ? (
        <details className="app-detalhes">
          <summary>Como foi calculado</summary>
          <BlocoCalculado linhas={painel.calculo.entradas.map((e): [string, string] => [e.nome, e.valor])} />
        </details>
      ) : null}
    </div>
  );
}

function EscolherMetas({ painel, onMudou }: { painel: Painel; onMudou: () => void }) {
  const acao = useAcao();
  if (painel.minhas_metas.length === 0) {
    return <p className="pd-apoio">Crie uma meta em “Minhas metas” para poder mostrá-la aqui.</p>;
  }
  const marcadas = painel.minhas_metas.filter((m) => m.compartilhada).map((m) => m.id);
  return (
    <fieldset className="app-pergunta">
      <legend className="app-rotulo">Quais das suas metas mostrar</legend>
      {painel.minhas_metas.map((m) => (
        <ConsentimentoControlado
          key={m.id}
          marcado={m.compartilhada}
          onChange={(marcado) =>
            void acao.executar(async () => {
              await mostrarMetasNoPainel(marcado ? [...marcadas, m.id] : marcadas.filter((i) => i !== m.id));
              onMudou();
            })
          }
        >
          {m.nome}
        </ConsentimentoControlado>
      ))}
      <Erro>{acao.erro}</Erro>
    </fieldset>
  );
}
