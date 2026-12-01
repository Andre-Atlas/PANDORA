"use client";

import { useState, type FormEvent } from "react";
import { BotaoConfirmado, Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Carregando, Erro, Falha } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import {
  aceitarCuidado,
  autorizarCuidado,
  consultarConviteDeCuidado,
  encerrarAcessoDeCuidado,
  obterAcessosDeCuidado,
} from "@/lib/api/cliente";
import type { AcessosDeCuidado, ConviteDeCuidadoPrevia } from "@/lib/api/tipos";
import { usePandora } from "@/lib/pandora/PandoraProvider";
import { PainelDoCuidado } from "./PainelDoCuidado";

/** Do lado de quem cuida: aceitar o convite e ver só o essencial que a pessoa escolheu mostrar. */
export function QuemEuCuido() {
  const { carga, recarregar, tentarDeNovo } = useCarregar(obterAcessosDeCuidado);

  if (carga.tipo === "erro") return <Falha erro={carga.erro} titulo="Quem eu cuido" onTentar={tentarDeNovo} />;
  if (carga.tipo === "carregando") return <Carregando texto="Buscando as contas que você acompanha…" />;
  return (
    <>
      {carga.dados.recebidos.map((r) => (
        <Conta key={r.id} acesso={r} onSaiu={recarregar} />
      ))}
      <Convite dados={carga.dados} onMudou={recarregar} />
    </>
  );
}

function Conta({ acesso, onSaiu }: { acesso: AcessosDeCuidado["recebidos"][number]; onSaiu: () => void }) {
  const { Cartao } = usePandora();
  const acao = useAcao();
  return (
    <Cartao sobre="Cuidado" titulo={acesso.nome_da_titular}>
      <PainelDoCuidado acessoId={acesso.id} />
      <Erro>{acao.erro}</Erro>
      <BotaoConfirmado
        rotulo={`Deixar de ver a conta de ${acesso.nome_da_titular}`}
        pergunta={`Deixar de ver? ${acesso.nome_da_titular} vê que você saiu.`}
        confirmar="Deixar de ver"
        desativado={acao.enviando}
        onConfirmar={() =>
          void acao.executar(async () => {
            await encerrarAcessoDeCuidado(acesso.id);
            onSaiu();
          })
        }
      />
    </Cartao>
  );
}

function Convite({ dados, onMudou }: { dados: AcessosDeCuidado; onMudou: () => void }) {
  const { Cartao, Botao } = usePandora();
  const acao = useAcao();
  const [codigo, setCodigo] = useState("");
  const [previa, setPrevia] = useState<ConviteDeCuidadoPrevia | null>(null);

  function ver(evento: FormEvent) {
    evento.preventDefault();
    if (!codigo.trim()) {
      acao.setErro("Cole o código que a pessoa passou.");
      return;
    }
    void acao.executar(async () => setPrevia(await consultarConviteDeCuidado(codigo.trim())));
  }

  return (
    <Cartao sobre="Cuidado" titulo="Tenho um convite">
      {previa ? (
        <div role="group" aria-label={`Convite de ${previa.de}`}>
          <p>
            <strong>{previa.de}</strong> quer que você veja o essencial da conta. Você vai ver:
          </p>
          <ul className="pd-lista">
            {previa.aparece.map((a) => (
              <li key={a.item}>
                <span className="pd-lista-texto">{a.texto}</span>
              </li>
            ))}
          </ul>
          <p className="pd-apoio">{previa.nao_aparece}</p>
          <Botao
            variante="secundario"
            desativado={acao.enviando}
            onClick={() =>
              void acao.executar(async () => {
                // Aceitar também pede a autorização de quem cuida, e o texto acima diz o que ela cobre.
                if (!dados.consentimento_ativo) await autorizarCuidado();
                await aceitarCuidado(codigo.trim());
                setPrevia(null);
                setCodigo("");
                onMudou();
              })
            }
          >
            {dados.consentimento_ativo ? "Aceitar" : "Autorizar e aceitar"}
          </Botao>
          <Botao variante="fantasma" onClick={() => setPrevia(null)}>
            Agora não
          </Botao>
        </div>
      ) : (
        <form className="app-formulario" onSubmit={ver} aria-label="Ver convite de cuidado" noValidate>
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
    </Cartao>
  );
}
