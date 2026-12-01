"use client";

import { useRouter } from "next/navigation";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { useAcao } from "@/components/useCarregar";
import { registrarConsentimento, type ErroApi } from "@/lib/api/cliente";
import { ROTA_CONTA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function Carregando({ texto }: { texto: string }) {
  return (
    <p className="pd-apoio app-consultando" role="status">
      {texto}
    </p>
  );
}

export function Erro({ children }: { children: string | null | undefined }) {
  return children ? (
    <p role="alert" className="app-erro">
      {children}
    </p>
  ) : null;
}

interface FalhaProps {
  erro: ErroApi;
  titulo: string;
  onTentar: () => void;
}

/**
 * Uma busca que falhou, com o próximo passo de cada caso: entrar de novo (401),
 * autorizar o uso dos dados (403), informar o que falta (409) ou tentar de novo.
 */
export function Falha({ erro, titulo, onTentar }: FalhaProps) {
  const { Cartao, Botao } = usePandora();
  const router = useRouter();
  const autorizacao = useAcao();

  if (erro.status === 409) {
    return (
      <Cartao sobre={titulo} titulo="Ainda faltam dados">
        <p role="status">{erro.message}</p>
        <Botao variante="secundario" onClick={() => router.push(ROTA_CONTA)}>
          Informar meus números
        </Botao>
      </Cartao>
    );
  }

  return (
    <Cartao tom="alerta" titulo={titulo}>
      <p role="alert">{erro.message}</p>
      {erro.status === 401 ? (
        <Botao variante="secundario" onClick={() => router.replace(ROTA_ENTRAR)}>
          Entrar de novo
        </Botao>
      ) : erro.status === 403 ? (
        <>
          <p>Para continuar, o PANDORA precisa da sua autorização para usar os seus dados neste diagnóstico.</p>
          <Erro>{autorizacao.erro}</Erro>
          <Botao
            variante="secundario"
            desativado={autorizacao.enviando}
            onClick={() =>
              void autorizacao.executar(async () => {
                await registrarConsentimento();
                onTentar();
              })
            }
          >
            Autorizar o uso dos meus dados
          </Botao>
        </>
      ) : (
        <Botao variante="secundario" onClick={onTentar}>
          Tentar de novo
        </Botao>
      )}
    </Cartao>
  );
}
