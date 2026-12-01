"use client";

import { useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { Copiar } from "@/components/Copiar";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  aceitarConvite,
  alterarContato,
  autorizarAvisos,
  consultarConvite,
  convidarContato,
  encerrarContato,
  listarConsentimentos,
  listarContatos,
  revogarConsentimento,
} from "@/lib/api/cliente";
import type { Contato, Contatos, ConviteCriado, ConvitePrevia, TipoAviso } from "@/lib/api/tipos";
import { dataCurta, dataEHora } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const ESCOLHAS: readonly [TipoAviso, string][] = [
  ["trava_noturna", "Quando eu pedir para desligar a pausa noturna"],
  ["golpe", "Quando eu conferir um documento com sinais de golpe"],
];

const comOuSem = (avisos: TipoAviso[], tipo: TipoAviso, marcado: boolean) =>
  marcado ? [...avisos, tipo] : avisos.filter((a) => a !== tipo);

function situacao(c: Contato): string {
  if (c.situacao === "pendente") return `Convite aguardando aceite, até ${dataCurta(c.expira_em)}`;
  if (c.situacao === "ativo") return c.aceito_em ? `Aceitou em ${dataCurta(c.aceito_em)}` : "Aceitou o convite";
  if (c.situacao === "expirado") return "O convite venceu sem aceite";
  return "Essa pessoa saiu e não recebe mais avisos";
}

/**
 * Contato de confiança (RF16), dos dois lados: quem a pessoa escolheu e de quem ela é contato.
 * Convidar pede uma autorização própria; aceitar mostra antes o que pode chegar.
 */
export function ContatoDeConfianca() {
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarContatos);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Contato de confiança" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") return <Carregando texto="Buscando os seus contatos…" />;
  return (
    <>
      <QuemEuEscolhi dados={carga.dados} onMudou={recarregar} />
      <QuemMeEscolheu dados={carga.dados} onMudou={recarregar} />
    </>
  );
}

function QuemEuEscolhi({ dados, onMudou }: { dados: Contatos; onMudou: () => void }) {
  const { Cartao, Botao } = usePandora();
  const acao = useAcao();
  // Fica aqui, e não no formulário: com a terceira vaga usada o formulário some, e o código não pode sumir junto.
  const [criado, setCriado] = useState<ConviteCriado | null>(null);
  const ocupadas = dados.contatos.filter((c) => c.situacao === "pendente" || c.situacao === "ativo").length;

  const agir = (pedido: () => Promise<unknown>) =>
    void acao.executar(async () => {
      await pedido();
      onMudou();
    });

  return (
    <Cartao sobre="Apoio" titulo="Contato de confiança">
      <p>
        Escolha até {dados.maximo} pessoas para saber quando você precisar. Elas precisam ter conta no PANDORA e
        aceitar. Recebem só um aviso curto, sem valores, extratos nem documentos, e o veem quando abrem o app: não é
        mensagem no celular nem chamado de emergência.
      </p>
      <Erro>{acao.erro}</Erro>

      {criado ? (
        <div className="app-convite" role="group" aria-label="Convite criado">
          <p>
            Passe este código para {criado.contato.nome}. Em Minha conta, a pessoa cola em “Tenho um convite”. Vale 7
            dias e só uma vez. Ele não aparece de novo.
          </p>
          <p className="app-codigo">
            {criado.codigo.slice(0, 4)} {criado.codigo.slice(4)}
          </p>
          <Copiar texto={criado.codigo} rotulo="Copiar código" />
          <Botao variante="fantasma" onClick={() => setCriado(null)}>
            Já passei o código
          </Botao>
        </div>
      ) : null}

      {dados.contatos.length > 0 ? (
        <ul className="app-contatos">
          {dados.contatos.map((c) => (
            <li key={c.id}>
              <p>
                <strong>{c.nome}</strong>
                <span className="pd-apoio app-linha-propria">{situacao(c)}</span>
              </p>
              {c.situacao === "pendente" || c.situacao === "ativo" ? (
                <fieldset className="app-escolhas">
                  <legend className="pd-apoio">Avisar {c.nome}</legend>
                  {ESCOLHAS.map(([tipo, rotulo]) => (
                    <ConsentimentoControlado
                      key={tipo}
                      marcado={c.avisos.includes(tipo)}
                      onChange={(marcado) => agir(() => alterarContato(c.id, comOuSem(c.avisos, tipo, marcado)))}
                    >
                      {rotulo}
                    </ConsentimentoControlado>
                  ))}
                </fieldset>
              ) : null}
              {c.avisos_enviados.length > 0 ? (
                <details className="app-detalhes">
                  <summary>
                    O que {c.nome} recebeu ({c.avisos_enviados.length})
                  </summary>
                  {c.avisos_enviados.map((a) => (
                    <p key={`${a.tipo}-${a.criado_em}`}>
                      <span className="pd-apoio app-linha-propria">{dataEHora(a.criado_em)}</span>
                      {a.texto}
                    </p>
                  ))}
                </details>
              ) : null}
              <BotaoConfirmado
                rotulo={`Remover ${c.nome}`}
                pergunta={`Remover ${c.nome}? Os avisos enviados a essa pessoa são apagados.`}
                confirmar="Remover"
                desativado={acao.enviando}
                onConfirmar={() => agir(() => encerrarContato(c.id))}
              />
            </li>
          ))}
        </ul>
      ) : null}

      {dados.consentimento_ativo ? (
        <>
          {ocupadas < dados.maximo ? (
            <Convidar
              onCriado={(convite) => {
                setCriado(convite);
                onMudou();
              }}
            />
          ) : (
            <p className="pd-apoio">Você já usou as {dados.maximo} vagas. Remova alguém para convidar outra pessoa.</p>
          )}
          <BotaoConfirmado
            rotulo="Parar de avisar"
            pergunta="Parar agora? Ninguém recebe avisos novos, e convites em aberto deixam de valer."
            confirmar="Parar"
            desativado={acao.enviando}
            onConfirmar={() =>
              agir(async () => {
                const todos = await listarConsentimentos();
                for (const c of todos.filter((x) => x.ativo && x.finalidade === "contato_de_confianca")) {
                  await revogarConsentimento(c.id);
                }
              })
            }
          />
        </>
      ) : (
        <>
          <p role="status">Nenhum aviso sai sem a sua autorização.</p>
          <Botao variante="secundario" desativado={acao.enviando} onClick={() => agir(autorizarAvisos)}>
            Autorizar avisos a quem eu escolher
          </Botao>
        </>
      )}
    </Cartao>
  );
}

function Convidar({ onCriado }: { onCriado: (convite: ConviteCriado) => void }) {
  const acao = useAcao();
  const [seuNome, setSeuNome] = useState("");
  const [nome, setNome] = useState("");
  // Nada vem marcado: a pessoa escolhe o que contar.
  const [avisos, setAvisos] = useState<TipoAviso[]>([]);

  function convidar(evento: FormEvent) {
    evento.preventDefault();
    if (!seuNome.trim() || !nome.trim()) {
      acao.setErro("Escreva o seu nome e o nome da pessoa.");
      return;
    }
    void acao.executar(async () => {
      const convite = await convidarContato(seuNome.trim(), nome.trim(), avisos);
      setNome("");
      setAvisos([]);
      onCriado(convite);
    });
  }

  return (
    <details className="app-detalhes">
      <summary>Convidar alguém</summary>
      <form className="app-formulario" onSubmit={convidar} aria-label="Convidar contato de confiança" noValidate>
        <Campo
          rotulo="Como você aparece nos avisos"
          maxLength={40}
          autoComplete="given-name"
          value={seuNome}
          onChange={(e) => setSeuNome(e.target.value)}
        />
        <Campo rotulo="Nome da pessoa" maxLength={40} value={nome} onChange={(e) => setNome(e.target.value)} />
        <fieldset className="app-escolhas">
          <legend className="pd-apoio">Avisar essa pessoa</legend>
          {ESCOLHAS.map(([tipo, rotulo]) => (
            <ConsentimentoControlado
              key={tipo}
              marcado={avisos.includes(tipo)}
              onChange={(marcado) => setAvisos((atual) => comOuSem(atual, tipo, marcado))}
            >
              {rotulo}
            </ConsentimentoControlado>
          ))}
        </fieldset>
        <p className="pd-apoio">Ela também recebe o aviso quando você tocar em “pedir para me chamar”.</p>
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Criando…" : "Criar convite"}</BotaoEnviar>
      </form>
    </details>
  );
}

function QuemMeEscolheu({ dados, onMudou }: { dados: Contatos; onMudou: () => void }) {
  const { Cartao, Botao } = usePandora();
  const acao = useAcao();
  const [codigo, setCodigo] = useState("");
  const [previa, setPrevia] = useState<ConvitePrevia | null>(null);

  function ver(evento: FormEvent) {
    evento.preventDefault();
    if (!codigo.trim()) {
      acao.setErro("Cole o código que a pessoa passou.");
      return;
    }
    void acao.executar(async () => setPrevia(await consultarConvite(codigo.trim())));
  }

  return (
    <Cartao sobre="Apoio" titulo="Tenho um convite">
      {previa ? (
        <div role="group" aria-label={`Convite de ${previa.de}`}>
          <p>
            <strong>{previa.de}</strong> quer que você seja contato de confiança. Você pode receber, dentro do app:
          </p>
          <ul className="pd-lista">
            {previa.exemplos.map((texto) => (
              <li key={texto}>
                <span className="pd-lista-texto">{texto}</span>
              </li>
            ))}
          </ul>
          <p className="pd-apoio">Você não vê valores nem documentos, e pode sair quando quiser.</p>
          <Botao
            variante="secundario"
            desativado={acao.enviando}
            onClick={() =>
              void acao.executar(async () => {
                await aceitarConvite(codigo.trim());
                setPrevia(null);
                setCodigo("");
                onMudou();
              })
            }
          >
            Aceitar
          </Botao>
          <Botao variante="fantasma" onClick={() => setPrevia(null)}>
            Agora não
          </Botao>
        </div>
      ) : (
        <form className="app-formulario" onSubmit={ver} aria-label="Ver convite" noValidate>
          <Campo
            rotulo="Código do convite"
            maxLength={32}
            autoCapitalize="characters"
            autoComplete="off"
            spellCheck={false}
            value={codigo}
            onChange={(e) => setCodigo(e.target.value)}
          />
          <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Buscando…" : "Ver convite"}</BotaoEnviar>
        </form>
      )}
      <Erro>{acao.erro}</Erro>
      {dados.sou_contato_de.length > 0 ? (
        <ul className="app-contatos">
          {dados.sou_contato_de.map((a) => (
            <li key={a.id}>
              <p>
                Você é contato de <strong>{a.nome}</strong>
                <span className="pd-apoio app-linha-propria">Desde {dataCurta(a.aceito_em)}</span>
              </p>
              <BotaoConfirmado
                rotulo={`Deixar de ser contato de ${a.nome}`}
                pergunta={`Sair? Você para de receber os avisos, e ${a.nome} vê que você saiu.`}
                confirmar="Sair"
                desativado={acao.enviando}
                onConfirmar={() =>
                  void acao.executar(async () => {
                    await encerrarContato(a.id);
                    onMudou();
                  })
                }
              />
            </li>
          ))}
        </ul>
      ) : null}
    </Cartao>
  );
}
