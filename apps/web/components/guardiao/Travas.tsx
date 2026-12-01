"use client";

import { useState } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { AlternadorControlado } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { ligarTrava, listarTravas, manterTrava, pedirDesligamento } from "@/lib/api/cliente";
import type { TipoTrava, Trava, TravaEntrada } from "@/lib/api/tipos";
import { dataEHora, DIAS_DA_SEMANA as DIAS } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const hora = (valor: string | null) => (valor ?? "").slice(0, 5);

const NOME: Record<TipoTrava, string> = {
  pausa_noturna: "Pausa noturna",
  aviso_pos_renda: "Aviso no dia da renda",
  cofre_do_beneficio: "Cofre do Benefício",
};

const CONVITE: Record<TipoTrava, string> = {
  pausa_noturna: "Um lembrete firme nas horas que você escolher.",
  aviso_pos_renda: "Um lembrete no dia em que o dinheiro costuma entrar.",
  cofre_do_beneficio: "Mostra o que saiu acima de R$ 50 nas 48 horas depois de o benefício cair.",
};

/**
 * Travas voluntárias (RF11). Ligar vale na hora; desligar só depois da espera
 * que a pessoa escolheu. A situação vem da API, não do botão.
 */
export function Travas() {
  const { Cartao } = usePandora();
  const { carga, recarregar, tentarDeNovo } = useCarregar(listarTravas);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Travas" onTentar={tentarDeNovo} />;
  return (
    <Cartao titulo="Travas que você escolhe">
      {carga.tipo === "carregando" ? <Carregando texto="Buscando as suas travas…" /> : null}
      {carga.tipo === "pronto"
        ? (["pausa_noturna", "aviso_pos_renda", "cofre_do_beneficio"] as const).map((tipo) => (
            <ControleDeTrava
              key={tipo}
              tipo={tipo}
              // Uma trava já desligada conta como inexistente: ligar de novo a substitui.
              trava={carga.dados.find((t) => t.tipo === tipo && t.situacao !== "desligada")}
              onMudou={recarregar}
            />
          ))
        : null}
      <p className="pd-apoio">O PANDORA avisa e cria espera. O bloqueio é feito no banco ou na plataforma.</p>
    </Cartao>
  );
}

export function ControleDeTrava({ tipo, trava, onMudou }: { tipo: TipoTrava; trava?: Trava; onMudou: () => void }) {
  const { Botao, Selo } = usePandora();
  const acao = useAcao();
  const [avisados, setAvisados] = useState(0);
  const [inicio, setInicio] = useState("23:00");
  const [fim, setFim] = useState("03:00");
  const [dia, setDia] = useState(0);
  const [espera, setEspera] = useState<24 | 48>(48);
  const noturna = tipo === "pausa_noturna";

  const agir = (pedido: () => Promise<unknown>) =>
    void acao.executar(async () => {
      await pedido();
      onMudou();
    });

  function alternar() {
    if (trava) {
      // Pedir de novo não muda o prazo; quem quiser ficar usa "Manter ligada".
      if (trava.situacao === "ativa") {
        agir(async () => setAvisados((await pedirDesligamento(trava.id)).contatos_avisados ?? 0));
      }
      return;
    }
    const dados: TravaEntrada = noturna
      ? { tipo, resfriamento_horas: espera, inicio, fim }
      : tipo === "aviso_pos_renda"
        ? { tipo, resfriamento_horas: espera, dia_da_semana: dia }
        : { tipo, resfriamento_horas: espera };
    agir(() => ligarTrava(dados));
  }

  const descricao = !trava
    ? CONVITE[tipo]
    : trava.situacao === "desligando" && trava.desliga_em
      ? `Desliga em ${dataEHora(trava.desliga_em)}. Até lá continua valendo.`
      : `${
          noturna
            ? `${hora(trava.inicio)} às ${hora(trava.fim)}`
            : tipo === "aviso_pos_renda"
              ? `Toda ${DIAS[trava.dia_da_semana ?? 0]}`
              : "Ligado"
        }. Para desligar, há ${trava.resfriamento_horas}h de espera.`;

  return (
    <div className="app-trava">
      <AlternadorControlado
        titulo={NOME[tipo]}
        descricao={descricao}
        ligado={Boolean(trava)}
        desativado={acao.enviando}
        onAlternar={alternar}
      />
      {trava?.valendo_agora ? (
        <div>
          <Selo tom="alerta" icone="relogio">
            Valendo agora
          </Selo>
        </div>
      ) : null}
      {trava?.situacao === "desligando" ? (
        <Botao variante="secundario" desativado={acao.enviando} onClick={() => agir(() => manterTrava(trava.id))}>
          Manter ligada
        </Botao>
      ) : null}
      {!trava ? (
        <details className="app-detalhes">
          <summary>Ajustar antes de ligar: {NOME[tipo].toLowerCase()}</summary>
          <div className="app-formulario">
            {noturna ? (
              <>
                <Campo rotulo="Começa às" type="time" value={inicio} onChange={(e) => setInicio(e.target.value)} />
                <Campo rotulo="Termina às" type="time" value={fim} onChange={(e) => setFim(e.target.value)} />
              </>
            ) : tipo === "aviso_pos_renda" ? (
              <Selecao
                rotulo="Dia em que o dinheiro entra"
                value={dia}
                onChange={(e) => setDia(Number(e.target.value))}
              >
                {DIAS.map((nome, i) => (
                  <option key={nome} value={i}>
                    {nome}
                  </option>
                ))}
              </Selecao>
            ) : null}
            <Selecao
              rotulo="Espera para desligar"
              value={espera}
              onChange={(e) => setEspera(Number(e.target.value) as 24 | 48)}
            >
              <option value={24}>24 horas</option>
              <option value={48}>48 horas</option>
            </Selecao>
          </div>
        </details>
      ) : null}
      {avisados > 0 && trava?.situacao === "desligando" ? (
        <p className="pd-apoio" role="status">
          {avisados === 1 ? "1 contato de confiança foi avisado" : `${avisados} contatos de confiança foram avisados`}{" "}
          deste pedido.
        </p>
      ) : null}
      <Erro>{acao.erro}</Erro>
    </div>
  );
}
