"use client";

import { useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { apagarCartao, criarCartao, obterCartoes } from "@/lib/api/cliente";
import type { Cartoes } from "@/lib/api/tipos";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Fechamento e vencimento dos cartões (RF13): com eles a previsão põe cada fatura no dia certo. */
export function MeusCartoes({ onMudou }: { onMudou?: () => void }) {
  const { Cartao } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(obterCartoes);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Seus cartões" onTentar={tentarDeNovo} />;
  const mudou = () => {
    recarregar();
    onMudou?.();
  };
  return (
    <Cartao titulo="Seus cartões">
      {carga.tipo === "carregando" ? <Carregando texto="Buscando os cartões…" /> : null}
      {carga.tipo === "pronto" ? <Conteudo dados={carga.dados} onMudou={mudou} /> : null}
    </Cartao>
  );
}

function Conteudo({ dados, onMudou }: { dados: Cartoes; onMudou: () => void }) {
  const acao = useAcao();
  return (
    <>
      {dados.cartoes.length === 0 ? (
        <p className="pd-apoio">
          Informe o dia em que a fatura fecha e o dia em que vence, e a previsão passa a contar cada fatura na data certa.
        </p>
      ) : null}
      <ul className="pd-lista">
        {dados.cartoes.map((c) => (
          <li key={c.id} className="app-conexao">
            <span className="pd-lista-texto">
              <strong>{c.apelido}</strong>
              <span className="pd-apoio app-linha-propria">
                Fecha no dia {c.dia_fechamento} e vence no dia {c.dia_vencimento}
              </span>
            </span>
            <BotaoConfirmado
              rotulo={`Apagar ${c.apelido}`}
              pergunta={`Apagar o cartão ${c.apelido}?`}
              confirmar="Apagar"
              desativado={acao.enviando}
              onConfirmar={() =>
                void acao.executar(async () => {
                  await apagarCartao(c.id);
                  onMudou();
                })
              }
            />
          </li>
        ))}
      </ul>
      <Erro>{acao.erro}</Erro>
      {dados.contas_para_cadastrar.length > 0 ? (
        <NovoCartao contas={dados.contas_para_cadastrar.map((c) => c.conta_id)} onCriado={onMudou} />
      ) : null}
    </>
  );
}

function NovoCartao({ contas, onCriado }: { contas: string[]; onCriado: () => void }) {
  const acao = useAcao();
  const [conta, setConta] = useState(contas[0] ?? "");
  const [apelido, setApelido] = useState("");
  const [fecha, setFecha] = useState("");
  const [vence, setVence] = useState("");

  function criar(evento: FormEvent) {
    evento.preventDefault();
    const dia_fechamento = Number(fecha);
    const dia_vencimento = Number(vence);
    const valido = (d: number) => Number.isInteger(d) && d >= 1 && d <= 31;
    if (!apelido.trim() || !valido(dia_fechamento) || !valido(dia_vencimento)) {
      acao.setErro("Dê um nome ao cartão e informe dias entre 1 e 31.");
      return;
    }
    void acao.executar(async () => {
      await criarCartao({ apelido: apelido.trim(), conta_id: conta || contas[0], dia_fechamento, dia_vencimento });
      setApelido("");
      setFecha("");
      setVence("");
      onCriado();
    });
  }

  return (
    <form className="app-formulario" onSubmit={criar} aria-label="Novo cartão" noValidate>
      <h3 className="app-subtitulo">Novo cartão</h3>
      <Selecao rotulo="Conta do cartão" value={conta || contas[0]} onChange={(e) => setConta(e.target.value)}>
        {contas.map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </Selecao>
      <Campo rotulo="Nome do cartão" maxLength={60} value={apelido} onChange={(e) => setApelido(e.target.value)} />
      <Campo rotulo="Dia em que a fatura fecha" inputMode="numeric" value={fecha} onChange={(e) => setFecha(e.target.value)} />
      <Campo rotulo="Dia em que a fatura vence" inputMode="numeric" value={vence} onChange={(e) => setVence(e.target.value)} />
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>Salvar cartão</BotaoEnviar>
    </form>
  );
}
