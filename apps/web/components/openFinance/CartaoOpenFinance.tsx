"use client";

import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { comoErroApi, useAcao, useCarregar } from "@/components/useCarregar";
import {
  ErroApi,
  atualizarConexao,
  criarTokenOpenFinance,
  listarConexoes,
  obterCredenciaisOpenFinance,
  registrarConexao,
  removerConexao,
  removerCredenciaisOpenFinance,
  salvarCredenciaisOpenFinance,
} from "@/lib/api/cliente";
import type { ConexaoOpenFinance, CredenciaisOpenFinance } from "@/lib/api/tipos";
import { dataEHora } from "@/lib/formato";
import { abrirTelaDoBanco } from "@/lib/openFinance/tela";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const SITUACAO: Record<ConexaoOpenFinance["status"], string> = {
  sincronizando: "Importando os lançamentos…",
  atualizada: "Atualizada",
  aguardando_pessoa: "O banco pediu mais um passo",
  falhou: "Não consegui importar",
};

/** Intervalo e limite das consultas enquanto a API importa em segundo plano. */
export const INTERVALO_DA_IMPORTACAO_MS = 3000;
const CONSULTAS_MAXIMAS = 60;

/** Open Finance (RF01) pessoal (bancos reais) ou sandbox: conectar, acompanhar a importação e desconectar. */
const SEM_CHAVES =
  "Para conectar, salve primeiro o Client ID e o Client Secret da sua conta Pluggy no formulário abaixo.";

export function CartaoOpenFinance({ onMudanca }: { onMudanca: () => void }) {
  const { Cartao, Botao, Selo } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarConexoes);
  const acao = useAcao();
  // Separado de `acao`: o banco pode avisar que conectou antes de a abertura da tela terminar.
  const registro = useAcao();
  const credAcao = useAcao();
  const ocupado = acao.enviando || registro.enviando || credAcao.enviando;
  const consultas = useRef(0);
  const estavaImportando = useRef(false);
  const onMudancaRef = useRef(onMudanca);
  const controleCredenciais = useRef<AbortController | null>(null);
  const [demorou, setDemorou] = useState(false);
  const [credenciais, setCredenciais] = useState<CredenciaisOpenFinance | null>(null);
  const [erroCredenciais, setErroCredenciais] = useState<string | null>(null);
  const [configAberta, setConfigAberta] = useState(false);
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const idFormulario = useId();

  useEffect(() => {
    onMudancaRef.current = onMudanca;
  }, [onMudanca]);

  const carregarCredenciais = useCallback(async () => {
    controleCredenciais.current?.abort();
    const controle = new AbortController();
    controleCredenciais.current = controle;
    try {
      const dados = await obterCredenciaisOpenFinance(controle.signal);
      if (!controle.signal.aborted) {
        setCredenciais(dados);
        setErroCredenciais(null);
      }
    } catch (erro) {
      if (!controle.signal.aborted) {
        setErroCredenciais(comoErroApi(erro).message);
      }
    }
  }, []);

  useEffect(() => {
    const controle = new AbortController();
    controleCredenciais.current = controle;
    obterCredenciaisOpenFinance(controle.signal).then(
      (dados) => {
        if (!controle.signal.aborted) {
          setCredenciais(dados);
          setErroCredenciais(null);
        }
      },
      (erro: unknown) => {
        if (!controle.signal.aborted) {
          setErroCredenciais(comoErroApi(erro).message);
        }
      },
    );
    return () => controle.abort();
  }, []);

  const conexoes = carga.tipo === "pronto" ? carga.dados : null;
  const importando = conexoes?.some((c) => c.status === "sincronizando") ?? false;

  useEffect(() => {
    if (!conexoes) return;
    if (!importando) {
      consultas.current = 0;
      // A importação acabou agora: quem mostra o Raio-X precisa ler de novo.
      if (estavaImportando.current) {
        estavaImportando.current = false;
        onMudancaRef.current();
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
  }, [conexoes, importando, recarregar]);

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
    credAcao.setErro(null);
    if (credenciais?.origem === "nenhuma") {
      // Sem chave nenhuma a API só responderia "indisponível": mostra o que falta e abre o formulário.
      setConfigAberta(true);
      acao.setErro(SEM_CHAVES);
      return;
    }
    void acao.executar(() => abrirTela());
  }

  /**
   * "Atualizar" pede a busca nova direto à API. A tela da Pluggy só abre quando o banco exige a pessoa
   * (autorização vencida, senha ou código): reabri-la sempre falhava para conexões que não precisavam dela.
   */
  function atualizar(conexao: ConexaoOpenFinance) {
    registro.setErro(null);
    credAcao.setErro(null);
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

  function alternarConfig() {
    setConfigAberta((aberta) => {
      if (aberta) {
        setClientId("");
        setClientSecret("");
        credAcao.setErro(null);
      }
      return !aberta;
    });
  }

  function salvarChaves(evento: FormEvent) {
    evento.preventDefault();
    const cid = clientId.trim();
    const csec = clientSecret.trim();
    if (!cid || !csec) {
      credAcao.setErro("Informe o Client ID e o Client Secret da Pluggy.");
      return;
    }
    setErroCredenciais(null);
    void credAcao.executar(async () => {
      const resumo = await salvarCredenciaisOpenFinance(cid, csec);
      setCredenciais(resumo);
      acao.setErro(null);
      setClientId("");
      setClientSecret("");
      setConfigAberta(false);
    });
  }

  function removerChaves() {
    setErroCredenciais(null);
    void credAcao.executar(async () => {
      await removerCredenciaisOpenFinance();
      setClientId("");
      setClientSecret("");
      await carregarCredenciais();
    });
  }

  if (carga.tipo === "erro") {
    return <Falha erro={carga.erro} titulo="Open Finance" onTentar={tentarDeNovo} />;
  }

  return (
    <Cartao sobre="Open Finance" titulo="Conectar o banco">
      <p>
        Conecte sua conta bancária real (Open Finance) ou ambiente de testes (sandbox), só leitura. A senha do banco é
        digitada na tela da Pluggy e não passa pelo PANDORA.
      </p>
      <p className="pd-apoio">
        Com o banco conectado, o PANDORA busca lançamentos novos sozinho, em geral a cada 6 horas, sem você abrir o app.
        Para parar, desconecte o banco (isso apaga o que veio dele) ou revogue a autorização em Minha conta.
      </p>
      <p className="pd-apoio">
        O CPF ou CNPJ de quem pagou ou recebeu uma transferência não é guardado. No lugar dele pode ficar um código
        embaralhado, para a categoria que você corrigir não passar para outra pessoa ou empresa.
      </p>
      <p className="pd-apoio" aria-live="polite">
        {credenciais
          ? credenciais.origem === "pessoal"
            ? `Usando sua conta Pluggy pessoal (${credenciais.client_id_dica ?? "***"}).`
            : credenciais.origem === "servidor"
              ? "Usando a conta Pluggy do servidor."
              : "Configure sua conta Pluggy pessoal abaixo para conectar seu banco."
          : null}
      </p>
      {carga.tipo === "carregando" ? <Carregando texto="Procurando conexões…" /> : null}
      {conexoes && conexoes.length > 0 ? (
        <ul className="pd-lista">
          {conexoes.map((c) => (
            <li key={c.id} className="app-conexao">
              <span className="pd-lista-texto">
                <strong>{c.instituicao}</strong>
                <br />
                <span className="pd-apoio">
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
                      if (c.status === "sincronizando") estavaImportando.current = false;
                      recarregar();
                      onMudancaRef.current();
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
      <div className="app-acoes">
        <Botao variante="secundario" icone="banco" desativado={ocupado} onClick={abrir}>
          {acao.enviando ? "Abrindo…" : registro.enviando ? "Registrando…" : "Conectar um banco"}
        </Botao>
        <button
          type="button"
          className="pd-botao pd-botao-fantasma"
          aria-expanded={configAberta}
          aria-controls={idFormulario}
          disabled={ocupado}
          onClick={alternarConfig}
        >
          {configAberta ? "Fechar chaves Pluggy" : "Usar minha conta Pluggy pessoal"}
        </button>
      </div>
      {configAberta ? (
        <form
          id={idFormulario}
          className="app-formulario"
          aria-label="Credenciais pessoais da Pluggy"
          noValidate
          onSubmit={salvarChaves}
        >
          <p className="pd-apoio">
            Cada pessoa pode usar as próprias chaves da Pluggy (crie em <strong>dashboard.pluggy.ai</strong>). Elas
            ficam cifradas no banco de dados deste servidor e são usadas apenas nas suas conexões.
          </p>
          <Campo
            rotulo="Client ID da Pluggy"
            name="client_id"
            type="text"
            autoComplete="off"
            maxLength={200}
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
          />
          <Campo
            rotulo="Client Secret da Pluggy"
            name="client_secret"
            type="password"
            autoComplete="off"
            maxLength={200}
            value={clientSecret}
            onChange={(e) => setClientSecret(e.target.value)}
          />
          <Erro>{credAcao.erro ?? erroCredenciais}</Erro>
          <div className="app-acoes">
            <BotaoEnviar desativado={ocupado}>
              {credAcao.enviando ? "Validando…" : "Salvar chaves pessoais"}
            </BotaoEnviar>
            {credenciais?.origem === "pessoal" ? (
              <Botao variante="fantasma" desativado={ocupado} onClick={removerChaves}>
                Remover chaves pessoais
              </Botao>
            ) : null}
          </div>
        </form>
      ) : (
        <Erro>{erroCredenciais}</Erro>
      )}
    </Cartao>
  );
}
