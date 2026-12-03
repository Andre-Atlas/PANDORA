"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { BotaoLink } from "@/components/BotaoLink";
import { CabecalhoMitoVoltar } from "@/components/Controlados";
import { LinkApoio } from "@/components/crise/LinkApoio";
import { Carregando, Falha } from "@/components/Estados";
import { SaidasDoBeneficio } from "@/components/guardiao/CofreDoBeneficio";
import { ControleDeTrava } from "@/components/guardiao/Travas";
import { Ouvir } from "@/components/Ouvir";
import { useCarregar } from "@/components/useCarregar";
import { listarTravas, obterCofre } from "@/lib/api/cliente";
import { FONTES, LINKS, type Fonte } from "@/lib/guardiao/fontes";
import { voltarParaPaiOuHistorico } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const PASSOS_DA_CONTA = [
  "Troque a senha do app do banco e a senha do celular. Não use data de nascimento.",
  "Se a digital ou o rosto de outra pessoa abre o seu celular, apague esse cadastro.",
  "No app do banco, em aparelhos ou dispositivos autorizados, remova os que não são seus.",
  "Se não achar essas opções, ligue para o banco pelo número que está no cartão.",
];

export const ROTEIRO_DA_CONVERSA = [
  "Escolha uma hora calma, e não o momento em que você descobriu.",
  "Comece pelo que você viu, sem rótulos: “Vi envios para sites de aposta saindo da conta de madrugada.”",
  "Diga o que isso mexe na casa: “Esse dinheiro era do mercado e da água.”",
  "Pergunte e escute: “O que está acontecendo com você?”",
  "Combinem proteção, não castigo: a senha da sua conta é só sua, e os sites podem ser bloqueados no celular.",
  "Ofereça ir junto buscar ajuda. O SUS atende de graça na unidade de saúde e no CAPS.",
];

function Passos({ itens }: { itens: string[] }) {
  return (
    <ol className="pd-lista">
      {itens.map((passo, i) => (
        <li key={passo}>
          <span className="pd-divida-ordem app-ordem-pequena" aria-hidden="true">
            {i + 1}
          </span>
          <span className="pd-lista-texto">{passo}</span>
        </li>
      ))}
    </ol>
  );
}

function Citacao({ fonte }: { fonte: Fonte }) {
  const { CitacaoCartao } = usePandora();
  return <CitacaoCartao norma={fonte.norma} href={fonte.href} rotuloLink={fonte.rotuloLink} />;
}

/**
 * Proteger a própria conta quando outra pessoa da casa tem a senha (RF11). O PANDORA não vigia nem
 * bloqueia a conta de ninguém: orienta o que a titular pode fazer na dela e como conversar.
 */
export function ProtegerConta() {
  const { Cartao } = usePandora();
  const router = useRouter();

  return (
    <>
      <CabecalhoMitoVoltar titulo="Proteger a conta" onVoltar={() => voltarParaPaiOuHistorico(router, "/guardiao")}>
        <p className="pd-mito-sub">O dinheiro é seu. Estes passos são na sua conta.</p>
      </CabecalhoMitoVoltar>
      <div className="pd-corpo">
        <Cartao sobre="Passo 1" titulo="Deixe a senha só com você">
          <Passos itens={PASSOS_DA_CONTA} />
          <Ouvir texto={PASSOS_DA_CONTA.join(" ")} rotulo="Ouvir os passos" />
        </Cartao>

        <Cartao sobre="Passo 2" titulo="Baixe o limite do Pix">
          <p>
            No app do banco, na área de limites do Pix, deixe o limite do dia e o da noite no valor que você costuma
            usar. Para aumentar de novo, o banco só libera depois de pelo menos 24 horas.
          </p>
          <Citacao fonte={FONTES.limiteNoturno} />
        </Cartao>

        <Cofre />

        <Cartao tom="apoio" sobre="Sem briga" titulo="Como conversar em casa">
          <Passos itens={ROTEIRO_DA_CONVERSA} />
          <Ouvir texto={ROTEIRO_DA_CONVERSA.join(" ")} rotulo="Ouvir o roteiro" />
          <p className="pd-apoio">
            Se houver ameaça ou risco para alguém, ligue 190. Para conversar a qualquer hora, o CVV atende no 188.
          </p>
          <Citacao fonte={FONTES.sus} />
        </Cartao>

        <Cartao sobre="No celular de quem aposta" titulo="Bloqueio dos sites">
          <p>
            O BetBlocker é gratuito e não pede cadastro. Só funciona se a própria pessoa aceitar instalar no aparelho
            dela.
          </p>
          <BotaoLink href={LINKS.betblocker} icone="escudo">
            Abrir o BetBlocker
          </BotaoLink>
          <p className="pd-apoio">O PANDORA não tem ligação com o BetBlocker.</p>
        </Cartao>

        <LinkApoio />

        <p className="pd-apoio">
          O que você vê aqui fica na sua conta: o PANDORA não informa nada a órgão público nem a outra pessoa.
        </p>
        <Link href="/guardiao" className="pd-botao pd-botao-fantasma">
          Voltar ao Guardião
        </Link>
      </div>
    </>
  );
}

function Cofre() {
  const { Cartao } = usePandora();
  const travas = useCarregar(listarTravas);
  const cofre = useCarregar(obterCofre);
  const trava =
    travas.carga.tipo === "pronto"
      ? travas.carga.dados.find((t) => t.tipo === "cofre_do_beneficio" && t.situacao !== "desligada")
      : undefined;

  return (
    <Cartao sobre="Passo 3" titulo="Cofre do Benefício">
      <p>
        O aviso aparece quando você abre o PANDORA, com os extratos que você enviou ou conectou. Ele não bloqueia
        nenhuma saída.
      </p>
      {travas.carga.tipo === "erro" ? (
        <Falha erro={travas.carga.erro} titulo="Aviso do benefício" onTentar={travas.tentarDeNovo} />
      ) : travas.carga.tipo === "pronto" ? (
        <ControleDeTrava tipo="cofre_do_beneficio" trava={trava} onMudou={travas.recarregar} />
      ) : (
        <Carregando texto="Buscando o seu aviso…" />
      )}
      {cofre.carga.tipo === "erro" ? (
        <Falha erro={cofre.carga.erro} titulo="Saídas depois do benefício" onTentar={cofre.tentarDeNovo} />
      ) : null}
      {cofre.carga.tipo === "pronto" ? (
        cofre.carga.dados.creditos.length > 0 ? (
          <SaidasDoBeneficio
            credito={cofre.carga.dados.creditos[0]}
            horas={cofre.carga.dados.horas}
            limite={cofre.carga.dados.limite_centavos}
          />
        ) : (
          <p className="pd-apoio">Não achei um benefício recente nos extratos.</p>
        )
      ) : null}
    </Cartao>
  );
}
