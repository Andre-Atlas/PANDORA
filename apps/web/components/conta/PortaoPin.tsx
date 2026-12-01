"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { BotaoLink } from "@/components/BotaoLink";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { sair } from "@/lib/api/cliente";
import { conferirPin, EVENTO_TRANCAR, navegador, removerPin, SEGUNDOS_FORA, temPin } from "@/lib/conta/pin";
import { apagarSessao, lerToken } from "@/lib/conta/sessao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Sem sessão aberta não há o que proteger. */
const precisaDePin = () => temPin() && lerToken() !== null;

async function encerrar() {
  try {
    await sair();
  } catch {
    // Mesmo sem resposta da API, a sessão some deste aparelho.
  }
  apagarSessao();
  removerPin();
  navegador.irParaEntrar();
}

/**
 * Trava do app neste aparelho. Antes do primeiro PIN certo nada é montado; ao trancar de novo, a tela fica
 * escondida para a pessoa não perder o que estava fazendo.
 */
export function PortaoPin({ children }: { children: ReactNode }) {
  const [trancado, setTrancado] = useState(() => typeof window !== "undefined" && precisaDePin());
  const [abriu, setAbriu] = useState(!trancado);
  /** Fora da tela, o conteúdo some também da lista de apps abertos. */
  const [coberto, setCoberto] = useState(false);

  useEffect(() => {
    let saiuEm: number | null = null;
    function mudou() {
      if (document.visibilityState === "hidden") {
        saiuEm = Date.now();
        setCoberto(precisaDePin());
        return;
      }
      setCoberto(false);
      if (saiuEm !== null && Date.now() - saiuEm >= SEGUNDOS_FORA * 1000 && precisaDePin()) setTrancado(true);
      saiuEm = null;
    }
    const trancar = () => setTrancado(precisaDePin());
    document.addEventListener("visibilitychange", mudou);
    window.addEventListener(EVENTO_TRANCAR, trancar);
    return () => {
      document.removeEventListener("visibilitychange", mudou);
      window.removeEventListener(EVENTO_TRANCAR, trancar);
    };
  }, []);

  return (
    <>
      {abriu ? (
        <div className="app-portao" hidden={trancado || coberto}>
          {children}
        </div>
      ) : null}
      {trancado ? (
        <TelaDoPin
          onAbrir={() => {
            setAbriu(true);
            setTrancado(false);
          }}
        />
      ) : null}
    </>
  );
}

function TelaDoPin({ onAbrir }: { onAbrir: () => void }) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const [pin, setPin] = useState("");

  function abrir(evento: FormEvent) {
    evento.preventDefault();
    if (!pin) return acao.setErro("Digite o seu PIN.");
    void acao.executar(async () => {
      const conferencia = await conferirPin(pin);
      setPin("");
      if (conferencia.resultado === "ok") return onAbrir();
      if (conferencia.resultado === "bloqueado") return encerrar();
      const { restam } = conferencia;
      acao.setErro(`PIN errado. ${restam === 1 ? "Resta 1 tentativa" : `Restam ${restam} tentativas`}.`);
    });
  }

  return (
    <div className="pd-fluido">
      <div className="pd-tela app-tela app-tela-fluxo">
        <div className="pd-tela-interior">
          <main className="pd-tela-conteudo app-conteudo">
            <div className="pd-pergunta-tela">
              <h1 className="pd-pergunta-titulo">PANDORA trancado</h1>
              <form className="app-formulario" onSubmit={abrir} aria-label="Abrir com o PIN" noValidate>
                <Campo
                  rotulo="Seu PIN"
                  type="password"
                  inputMode="numeric"
                  autoComplete="off"
                  maxLength={6}
                  value={pin}
                  onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
                />
                <Erro>{acao.erro}</Erro>
                <BotaoEnviar desativado={acao.enviando}>Abrir</BotaoEnviar>
              </form>
              <Botao variante="fantasma" desativado={acao.enviando} onClick={() => void encerrar()}>
                Esqueci o PIN: entrar com a senha
              </Botao>
              <BotaoLink href="tel:188" variante="fantasma">
                Precisa de apoio agora? CVV 188
              </BotaoLink>
            </div>
          </main>
        </div>
      </div>
    </div>
  );
}
