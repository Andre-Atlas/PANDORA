"use client";

import { useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar, ConsentimentoControlado } from "@/components/Controlados";
import { Copiar } from "@/components/Copiar";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  autorizarCuidado,
  combinarPalavra,
  convidarCuidadora,
  encerrarAcessoDeCuidado,
  mudarItensDoCuidado,
  obterAcessosDeCuidado,
} from "@/lib/api/cliente";
import type { AcessosDeCuidado, ConviteDeCuidadoCriado, ItemDoCuidado } from "@/lib/api/tipos";
import { dataCurta } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { comOuSem, ITENS } from "./itens";

const textoDe = (dados: AcessosDeCuidado, item: ItemDoCuidado) => dados.aparece.find((a) => a.item === item)?.texto ?? item;

/**
 * Do lado de quem é cuidada: escolher quem vê a conta e o quê, em letra grande, e combinar a palavra da
 * família. A pessoa pode tirar tudo a qualquer hora, e o app nunca guarda a palavra.
 */
export function QuemCuidaDeMim() {
  const { carga, recarregar, tentarDeNovo } = useCarregar(obterAcessosDeCuidado);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Quem cuida de mim" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") return <Carregando texto="Buscando quem vê a sua conta…" />;
  return (
    <>
      <Quem dados={carga.dados} onMudou={recarregar} />
      {carga.dados.dados.some((d) => d.aceito) ? <Palavra dados={carga.dados} onMudou={recarregar} /> : null}
    </>
  );
}

function Quem({ dados, onMudou }: { dados: AcessosDeCuidado; onMudou: () => void }) {
  const { Cartao, Botao } = usePandora();
  const acao = useAcao();
  // Fica aqui, e não no formulário: o código só aparece uma vez e não pode sumir quando a lista recarrega.
  const [criado, setCriado] = useState<ConviteDeCuidadoCriado | null>(null);

  const agir = (pedido: () => Promise<unknown>) =>
    void acao.executar(async () => {
      await pedido();
      onMudou();
    });

  const resumo = dados.aparece.map((a) => a.texto).join(". ");

  return (
    <Cartao sobre="Cuidado" titulo="Quem cuida de mim">
      <p className="app-texto-grande">
        Você escolhe quem pode ver a sua conta e o que essa pessoa vê. Só ler: ninguém mexe no seu dinheiro.
      </p>
      <p className="pd-apoio">{dados.nao_aparece}</p>
      <Ouvir texto={`Você escolhe quem pode ver a sua conta. Quem cuida de você pode ver: ${resumo}.`} />
      <Erro>{acao.erro}</Erro>

      {criado ? (
        <div className="app-convite" role="group" aria-label="Convite criado">
          <p>
            Passe este código para {criado.acessos.dados.find((d) => !d.aceito)?.nome_da_cuidadora ?? "a pessoa"}. Em
            “Quem eu cuido”, ela cola o código. Vale 7 dias e só uma vez. Ele não aparece de novo.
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

      {dados.dados.length > 0 ? (
        <ul className="app-contatos">
          {dados.dados.map((d) => (
            <li key={d.id}>
              <p className="app-texto-grande">
                <strong>{d.nome_da_cuidadora}</strong>
                <span className="pd-apoio app-linha-propria">
                  {d.aceito
                    ? "Vê a sua conta"
                    : `Convite aguardando, até ${d.convite_expira_em ? dataCurta(d.convite_expira_em) : "—"}`}
                </span>
              </p>
              <fieldset className="app-escolhas">
                <legend className="pd-apoio">O que {d.nome_da_cuidadora} vê</legend>
                {ITENS.map((item) => (
                  <ConsentimentoControlado
                    key={item}
                    marcado={d.itens.includes(item)}
                    onChange={(marcado) => {
                      const novos = comOuSem(d.itens, item, marcado);
                      if (novos.length === 0) {
                        acao.setErro("Deixe ao menos uma coisa marcada, ou tire a pessoa da lista.");
                        return;
                      }
                      agir(() => mudarItensDoCuidado(d.id, novos));
                    }}
                  >
                    {textoDe(dados, item)}
                  </ConsentimentoControlado>
                ))}
              </fieldset>
              <BotaoConfirmado
                rotulo={`Tirar ${d.nome_da_cuidadora}`}
                pergunta={`Tirar ${d.nome_da_cuidadora}? A pessoa deixa de ver a sua conta agora.`}
                confirmar="Tirar"
                desativado={acao.enviando}
                onConfirmar={() => agir(() => encerrarAcessoDeCuidado(d.id))}
              />
            </li>
          ))}
        </ul>
      ) : null}

      {dados.consentimento_ativo ? (
        <Convidar dados={dados} onCriado={(c) => (setCriado(c), onMudou())} />
      ) : (
        <>
          <p role="status">Ninguém vê a sua conta sem a sua autorização.</p>
          <Botao variante="secundario" desativado={acao.enviando} onClick={() => agir(autorizarCuidado)}>
            Autorizar quem eu escolher a ver o essencial
          </Botao>
        </>
      )}
    </Cartao>
  );
}

function Convidar({ dados, onCriado }: { dados: AcessosDeCuidado; onCriado: (c: ConviteDeCuidadoCriado) => void }) {
  const acao = useAcao();
  const [seuNome, setSeuNome] = useState("");
  const [nome, setNome] = useState("");
  // Nada vem marcado: a pessoa escolhe o que mostrar.
  const [itens, setItens] = useState<ItemDoCuidado[]>([]);

  function convidar(evento: FormEvent) {
    evento.preventDefault();
    if (!seuNome.trim() || !nome.trim()) {
      acao.setErro("Escreva o seu nome e o nome de quem vai cuidar.");
      return;
    }
    if (itens.length === 0) {
      acao.setErro("Marque o que essa pessoa pode ver.");
      return;
    }
    void acao.executar(async () => {
      const convite = await convidarCuidadora(seuNome.trim(), nome.trim(), itens);
      setNome("");
      setItens([]);
      onCriado(convite);
    });
  }

  return (
    <details className="app-detalhes">
      <summary>Convidar quem cuida de mim</summary>
      <form className="app-formulario" onSubmit={convidar} aria-label="Convidar quem cuida" noValidate>
        <Campo
          rotulo="Como você aparece para ela"
          maxLength={40}
          autoComplete="given-name"
          value={seuNome}
          onChange={(e) => setSeuNome(e.target.value)}
        />
        <Campo rotulo="Nome de quem cuida" maxLength={40} value={nome} onChange={(e) => setNome(e.target.value)} />
        <fieldset className="app-escolhas">
          <legend className="pd-apoio">O que essa pessoa vê</legend>
          {ITENS.map((item) => (
            <ConsentimentoControlado
              key={item}
              marcado={itens.includes(item)}
              onChange={(marcado) => setItens((atual) => comOuSem(atual, item, marcado))}
            >
              {textoDe(dados, item)}
            </ConsentimentoControlado>
          ))}
        </fieldset>
        <p className="pd-apoio">Um convite novo troca o anterior que ainda não foi aceito.</p>
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Criando…" : "Criar convite"}</BotaoEnviar>
      </form>
    </details>
  );
}

/** A família combina a palavra de boca. O app guarda só que ela existe e uma dica, nunca a palavra. */
function Palavra({ dados, onMudou }: { dados: AcessosDeCuidado; onMudou: () => void }) {
  const { Cartao } = usePandora();
  const acao = useAcao();
  const atual = dados.dados.find((d) => d.palavra_combinada);
  const [dica, setDica] = useState(atual?.dica ?? "");

  return (
    <Cartao sobre="Cuidado" titulo="A palavra da família">
      <p>
        Combine em família uma palavra que só vocês sabem. Se alguém ligar pedindo dinheiro em nome de um parente, a
        palavra mostra se é mesmo a pessoa. O app <strong>não guarda a palavra</strong>: só que ela existe e a dica que
        você escrever.
      </p>
      <Erro>{acao.erro}</Erro>
      <ConsentimentoControlado
        marcado={!!atual}
        onChange={(marcado) =>
          void acao.executar(async () => {
            await combinarPalavra(marcado, marcado ? dica.trim() || null : null);
            onMudou();
          })
        }
      >
        A família combinou uma palavra
      </ConsentimentoControlado>
      {atual ? (
        <form
          className="app-formulario"
          aria-label="Dica da palavra"
          onSubmit={(e) => {
            e.preventDefault();
            void acao.executar(async () => {
              await combinarPalavra(true, dica.trim() || null);
              onMudou();
            });
          }}
        >
          <Campo
            rotulo="Uma dica para lembrar (nunca a palavra)"
            maxLength={60}
            value={dica}
            onChange={(e) => setDica(e.target.value)}
          />
          <BotaoEnviar desativado={acao.enviando}>Guardar a dica</BotaoEnviar>
        </form>
      ) : null}
    </Cartao>
  );
}
