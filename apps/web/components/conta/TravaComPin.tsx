"use client";

import { useState, type FormEvent } from "react";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { conferirPin, criarPin, EVENTO_TRANCAR, pinValido, podeTerPin, removerPin, temPin } from "@/lib/conta/pin";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const soNumeros = (texto: string) => texto.replace(/\D/g, "");

/** Em Minha conta: liga e desliga o PIN deste aparelho. */
export function TravaComPin({ email }: { email: string }) {
  const { Cartao } = usePandora();
  const [ligado, setLigado] = useState(temPin);

  return (
    <Cartao sobre="Para celular dividido com a família" titulo="PIN deste aparelho">
      <p>
        O PANDORA pede o PIN ao abrir e depois de um minuto fora da tela. Ele não manda notificações: nada com
        valores aparece no celular bloqueado.
      </p>
      <p className="pd-apoio">Vale só neste navegador e não substitui o bloqueio de tela do celular.</p>
      {!podeTerPin() ? (
        <p role="status">Este navegador não permite criar o PIN.</p>
      ) : ligado ? (
        <Ligado onDesligou={() => setLigado(false)} />
      ) : (
        <Criar email={email} onCriou={() => setLigado(true)} />
      )}
    </Cartao>
  );
}

function Criar({ email, onCriou }: { email: string; onCriou: () => void }) {
  const acao = useAcao();
  const [pin, setPin] = useState("");
  const [repetido, setRepetido] = useState("");

  function criar(evento: FormEvent) {
    evento.preventDefault();
    if (!pinValido(pin)) return acao.setErro("Escolha de 4 a 6 números.");
    if (pin !== repetido) return acao.setErro("Os dois PINs estão diferentes.");
    void acao.executar(async () => {
      await criarPin(pin, email);
      onCriou();
    });
  }

  const campo = { type: "password", inputMode: "numeric", autoComplete: "off", maxLength: 6 } as const;
  return (
    <form className="app-formulario" onSubmit={criar} aria-label="Criar o PIN" noValidate>
      <Campo rotulo="PIN novo (4 a 6 números)" {...campo} value={pin} onChange={(e) => setPin(soNumeros(e.target.value))} />
      <Campo rotulo="Repita o PIN" {...campo} value={repetido} onChange={(e) => setRepetido(soNumeros(e.target.value))} />
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>Criar o PIN</BotaoEnviar>
    </form>
  );
}

function Ligado({ onDesligou }: { onDesligou: () => void }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [pin, setPin] = useState("");

  function desligar(evento: FormEvent) {
    evento.preventDefault();
    if (!pin) return acao.setErro("Digite o PIN atual para desligar.");
    void acao.executar(async () => {
      const conferencia = await conferirPin(pin);
      setPin("");
      if (conferencia.resultado !== "ok") {
        // Quem erra demais aqui cai na tela de bloqueio, onde a regra das tentativas termina a sessão.
        if (conferencia.resultado === "bloqueado") window.dispatchEvent(new Event(EVENTO_TRANCAR));
        return acao.setErro("PIN errado.");
      }
      removerPin();
      onDesligou();
    });
  }

  return (
    <>
      <p role="status">PIN ligado neste aparelho.</p>
      <Botao variante="secundario" onClick={() => window.dispatchEvent(new Event(EVENTO_TRANCAR))}>
        Trancar agora
      </Botao>
      <form className="app-formulario" onSubmit={desligar} aria-label="Desligar o PIN" noValidate>
        <Campo
          rotulo="PIN atual"
          type="password"
          inputMode="numeric"
          autoComplete="off"
          maxLength={6}
          value={pin}
          onChange={(e) => setPin(soNumeros(e.target.value))}
        />
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>Desligar o PIN</BotaoEnviar>
      </form>
    </>
  );
}
