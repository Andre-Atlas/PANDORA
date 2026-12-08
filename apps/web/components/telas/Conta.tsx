"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ContatoDeConfianca } from "@/components/apoio/ContatoDeConfianca";
import { BotaoConfirmado, Campo, Selecao } from "@/components/Campos";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { TravaComPin } from "@/components/conta/TravaComPin";
import { BotaoEnviar, CabecalhoMitoVoltar } from "@/components/Controlados";
import { voltarParaPaiOuHistorico } from "@/lib/navegacao";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { SeletorTema } from "@/components/SeletorTema";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  apagarMeusDados,
  atualizarPerfil,
  listarConsentimentos,
  obterPerfil,
  quemSou,
  registrarConsentimento,
  revogarConsentimento,
  sair,
} from "@/lib/api/cliente";
import type { Perfil, PerfilEntrada } from "@/lib/api/tipos";
import { removerPin } from "@/lib/conta/pin";
import { apagarSessao } from "@/lib/conta/sessao";
import { centavosDeTexto, dataCurta, textoDeCentavos } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Conta da pessoa: o que ela informa, a autorização de uso dos dados, o tema, apagar tudo e sair. */
export function Conta() {
  const { Botao } = usePandora();
  const router = useRouter();
  const usuario = useCarregar(quemSou);

  async function sairDaConta() {
    try {
      await sair();
    } catch {
      // Mesmo sem resposta da API, a sessão some deste aparelho.
    } finally {
      apagarSessao();
      removerPin();
      router.replace(ROTA_ENTRAR);
    }
  }

  return (
    <>
      <CabecalhoMitoVoltar titulo="Minha conta" onVoltar={() => voltarParaPaiOuHistorico(router, "/inicio")}>
        {usuario.carga.tipo === "pronto" ? <p className="pd-mito-sub">{usuario.carga.dados.email}</p> : null}
      </CabecalhoMitoVoltar>

      <div className="pd-corpo">
        <MeusNumeros />
        <Autorizacao />
        {usuario.carga.tipo === "pronto" ? <TravaComPin email={usuario.carga.dados.email} /> : null}
        <ContatoDeConfianca />
        <SeletorTema />
        <div className="app-largura-toda">
          <ApagarTudo />
        </div>
        <Botao variante="fantasma" onClick={() => void sairDaConta()}>
          Sair da conta
        </Botao>
      </div>
    </>
  );
}

function MeusNumeros() {
  const { carga, tentarDeNovo } = useCarregar(obterPerfil);
  const { Cartao } = usePandora();
  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Seus números" onTentar={tentarDeNovo} />;
  return (
    <Cartao sobre="Opcional" titulo="Seus números">
      <p>
        Completam o que o extrato não mostra e entram na previsão, no score, no plano e na reserva. Deixe em branco o
        que não souber.
      </p>
      {carga.tipo === "carregando" ? <Carregando texto="Buscando o que você já informou…" /> : null}
      {carga.tipo === "pronto" ? <FormularioPerfil perfil={carga.dados} /> : null}
    </Cartao>
  );
}

const VALORES = [
  ["renda_mensal_centavos", "Renda de um mês comum (R$)"],
  ["gasto_essencial_centavos", "Gastos essenciais de um mês (R$)"],
  ["reserva_centavos", "Quanto já está guardado (R$)"],
  ["saldo_atual_centavos", "Saldo na conta hoje (R$)"],
] as const;

type CampoDeValor = (typeof VALORES)[number][0];

function FormularioPerfil({ perfil }: { perfil: Perfil }) {
  const acao = useAcao();
  const [tipoRenda, setTipoRenda] = useState<string>(perfil.tipo_renda ?? "");
  const [valores, setValores] = useState(
    () =>
      Object.fromEntries(VALORES.map(([campo]) => [campo, textoDeCentavos(perfil[campo])])) as Record<
        CampoDeValor,
        string
      >,
  );
  const [salvo, setSalvo] = useState(false);

  function salvar(evento: FormEvent) {
    evento.preventDefault();
    setSalvo(false);
    // Campo vazio vai como `null`, que apaga o que estava guardado.
    const mudancas: PerfilEntrada = { tipo_renda: (tipoRenda || null) as PerfilEntrada["tipo_renda"] };
    for (const [campo, rotulo] of VALORES) {
      const texto = valores[campo].trim();
      const centavos = texto ? centavosDeTexto(texto) : null;
      if (texto && centavos === null) {
        acao.setErro(`Confira o valor de "${rotulo.replace(" (R$)", "")}". Exemplo: 1.250,00.`);
        return;
      }
      mudancas[campo] = centavos;
    }
    void acao.executar(async () => {
      await atualizarPerfil(mudancas);
      setSalvo(true);
    });
  }

  return (
    <form className="app-formulario" onSubmit={salvar} noValidate>
      <Selecao rotulo="Sua renda é" value={tipoRenda} onChange={(e) => setTipoRenda(e.target.value)}>
        <option value="">Prefiro não dizer</option>
        <option value="fixa">Fixa, parecida todo mês</option>
        <option value="variavel">Variável, muda de um mês para outro</option>
      </Selecao>
      {VALORES.map(([campo, rotulo]) => (
        <Campo
          key={campo}
          rotulo={rotulo}
          inputMode="decimal"
          value={valores[campo]}
          onChange={(e) => {
            setSalvo(false);
            setValores((atual) => ({ ...atual, [campo]: e.target.value }));
          }}
        />
      ))}
      <Erro>{acao.erro}</Erro>
      <p role="status" className="pd-apoio">
        {salvo ? "Salvo." : null}
      </p>
      <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Salvando…" : "Salvar"}</BotaoEnviar>
    </form>
  );
}

function Autorizacao() {
  const { Cartao, Botao } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarConsentimentos);
  const acao = useAcao();

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Autorização" onTentar={tentarDeNovo} />;
  const ativo =
    carga.tipo === "pronto"
      ? carga.dados.find((c) => c.ativo && c.finalidade === "diagnostico_financeiro")
      : undefined;

  return (
    <Cartao titulo="Uso dos seus dados">
      <p>
        Sem a autorização, o PANDORA não recebe extratos, conexões de banco, dívidas nem perfil, e a Elpis não usa os
        seus números. O que já foi guardado continua até você apagar.
      </p>
      <p>Com um banco conectado, a autorização também vale para a busca automática de lançamentos. Revogar para a busca.</p>
      {carga.tipo === "carregando" ? <Carregando texto="Conferindo a autorização…" /> : null}
      <Erro>{acao.erro}</Erro>
      {ativo ? (
        <>
          <p role="status">Autorizado em {dataCurta(ativo.aceito_em)} para o diagnóstico financeiro.</p>
          <BotaoConfirmado
            rotulo="Revogar a autorização"
            pergunta="Revogar agora? O app para de ler e calcular dados novos."
            confirmar="Revogar"
            desativado={acao.enviando}
            onConfirmar={() =>
              void acao.executar(async () => {
                await revogarConsentimento(ativo.id);
                recarregar();
              })
            }
          />
        </>
      ) : carga.tipo === "pronto" ? (
        <>
          <p role="status">Nenhuma autorização ativa.</p>
          <Botao
            variante="secundario"
            desativado={acao.enviando}
            onClick={() =>
              void acao.executar(async () => {
                await registrarConsentimento();
                recarregar();
              })
            }
          >
            Autorizar o uso dos meus dados
          </Botao>
        </>
      ) : null}
    </Cartao>
  );
}

function ApagarTudo() {
  const { Cartao } = usePandora();
  const router = useRouter();
  const acao = useAcao();
  return (
    <Cartao titulo="Apagar meus dados">
      <p>Remove a conta, extratos, conexões, dívidas, metas, travas, contatos e avisos. Não dá para desfazer.</p>
      <Erro>{acao.erro}</Erro>
      <BotaoConfirmado
        rotulo="Apagar minha conta e meus dados"
        pergunta="Apagar tudo agora? Esta ação não pode ser desfeita."
        confirmar="Apagar tudo"
        desativado={acao.enviando}
        onConfirmar={() =>
          void acao.executar(async () => {
            await apagarMeusDados();
            apagarSessao();
            removerPin();
            router.replace("/");
          })
        }
      />
    </Cartao>
  );
}
