"use client";

import { useEffect, useRef, useState } from "react";
import { BotaoConfirmado } from "@/components/Campos";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  ErroApi,
  atualizarConexao,
  criarTokenOpenFinance,
  listarConexoes,
  registrarConexao,
  removerConexao,
} from "@/lib/api/cliente";
import type { ConexaoOpenFinance } from "@/lib/api/tipos";
import { dataEHora } from "@/lib/formato";
import { abrirTelaDoBanco } from "@/lib/openFinance/tela";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const SITUACAO: Record<ConexaoOpenFinance["status"], string> = {
  sincronizando: "Importando os lançamentos…",
  atualizada: "Atualizada",
  aguardando_pessoa: "O banco pede uma ação sua",
  falhou: "Não consegui importar",
};

/** Intervalo e limite das consultas enquanto a API importa em segundo plano. */
export const INTERVALO_DA_IMPORTACAO_MS = 3000;
const CONSULTAS_MAXIMAS = 60;

/** Open Finance (RF01) no ambiente de testes: conectar, acompanhar a importação e desconectar. */
export function CartaoOpenFinance({ onMudanca }: { onMudanca: () => void }) {
  const { Cartao, Botao, Selo } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarConexoes);
  const acao = useAcao();
  // Separado de `acao`: o banco pode avisar que conectou antes de a abertura da tela terminar.
  const registro = useAcao();
  const ocupado = acao.enviando || registro.enviando;
  const consultas = useRef(0);
  const estavaImportando = useRef(false);
  const [demorou, setDemorou] = useState(false);

  const conexoes = carga.tipo === "pronto" ? carga.dados : null;
  const importando = conexoes?.some((c) => c.status === "sincronizando") ?? false;

  useEffect(() => {
    if (!conexoes) return;
    if (!importando) {
      consultas.current = 0;
      // A importação acabou agora: quem mostra o Raio-X precisa ler de novo.
      if (estavaImportando.current) {
        estavaImportando.current = false;
        onMudanca();
      }
      return;
    }
    estavaImportando.current = true;
    const espera = setTimeout(() => {
      consultas.current += 1;
      if (consultas.current >= CONSULTAS_MAXIMAS) setDemorou(true);
      else recarregar();
    }, INTERVALO_DA_IMPORTACAO_MS);
    return () => clearTimeout(espera);
  }, [conexoes, importando, recarregar, onMudanca]);

  /** A tela da Pluggy: nova conexão, ou, com `conexao`, a autorização de uma que já existe. */
  async function abrirTela(conexao?: ConexaoOpenFinance) {
    const { token } = await criarTokenOpenFinance(conexao?.id);
    await abrirTelaDoBanco({
      token,
      itemId: conexao?.item_id,
      aoConectar: (itemId) => {
        acao.setErro(null);
        void registro.executar(async () => {
          await registrarConexao(itemId);
          setDemorou(false);
          recarregar();
        });
      },
      aoFalhar: (mensagem) => acao.setErro(mensagem),
    });
  }

  function abrir() {
    registro.setErro(null);
    void acao.executar(() => abrirTela());
  }

  /**
   * "Atualizar" pede a busca nova direto à API. A tela da Pluggy só abre quando o banco exige a pessoa
   * (autorização vencida, senha ou código): reabri-la sempre falhava para conexões que não precisavam dela.
   */
  function atualizar(conexao: ConexaoOpenFinance) {
    registro.setErro(null);
    void acao.executar(async () => {
      try {
        await atualizarConexao(conexao.id);
        setDemorou(false);
        recarregar();
      } catch (falha) {
        if (!(falha instanceof ErroApi && falha.status === 409)) throw falha;
        await abrirTela(conexao);
      }
    });
  }

  if (carga.tipo === "erro") {
    return <Falha erro={carga.erro} titulo="Open Finance" onTentar={tentarDeNovo} />;
  }

  return (
    <Cartao sobre="Open Finance" titulo="Conectar o banco">
      <p>
        Ambiente de testes (sandbox), só leitura. A senha é digitada na tela da Pluggy e não passa pelo PANDORA.
      </p>
      {carga.tipo === "carregando" ? <Carregando texto="Procurando conexões…" /> : null}
      {conexoes && conexoes.length > 0 ? (
        <ul className="pd-lista">
          {conexoes.map((c) => (
            <li key={c.id} className="app-conexao">
              <span className="pd-lista-texto">
                <strong>{c.instituicao}</strong>
                <br />
                <span className="pd-apoio" role="status">
                  {SITUACAO[c.status]}
                  {c.status === "atualizada" && c.transacoes_importadas != null
                    ? `: ${c.transacoes_importadas} lançamentos`
                    : null}
                  {c.sincronizada_em ? ` em ${dataEHora(c.sincronizada_em)}` : null}
                </span>
                {(c.avisos ?? []).map((aviso) => (
                  <span key={aviso} className="pd-apoio app-linha-propria">
                    {aviso}
                  </span>
                ))}
              </span>
              {c.ambiente_de_testes ? (
                <Selo tom="neutro" icone="info">
                  Teste
                </Selo>
              ) : null}
              <div className="app-acoes">
                {c.status !== "sincronizando" ? (
                  <Botao variante="fantasma" desativado={ocupado} onClick={() => atualizar(c)}>
                    Atualizar
                  </Botao>
                ) : null}
                <BotaoConfirmado
                  rotulo="Desconectar"
                  pergunta={`Desconectar ${c.instituicao} e apagar os lançamentos que vieram por ela?`}
                  confirmar="Desconectar e apagar"
                  desativado={ocupado}
                  onConfirmar={() =>
                    void acao.executar(async () => {
                      await removerConexao(c.id);
                      recarregar();
                      onMudanca();
                    })
                  }
                />
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      {demorou && importando ? (
        <p className="pd-apoio">A importação está demorando. Volte a esta tela em alguns minutos.</p>
      ) : null}
      <Erro>{acao.erro ?? registro.erro}</Erro>
      <Botao variante="secundario" icone="banco" desativado={ocupado} onClick={abrir}>
        {acao.enviando ? "Abrindo…" : registro.enviando ? "Registrando…" : "Conectar um banco"}
      </Botao>
    </Cartao>
  );
}
