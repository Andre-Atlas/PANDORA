"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ROTA_ENTRAR } from "@/components/conta/PortaoConta";
import { ConsentimentoControlado, EscalaSentimentoControlada, ProgressoFluxo } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { ErroApi, registrarConsentimento } from "@/lib/api/cliente";
import type { PerfilEntrada } from "@/lib/api/tipos";
import { guardarNoPerfil } from "@/lib/conta/consentimento";
import { guardarRespostas, lerToken, marcarConsentimentoPendente, pedirBanco } from "@/lib/conta/sessao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export const ROTA_DEPOIS_DAS_PERGUNTAS = "/inicio";

const PESOS = [
  ["balanca", "Dívidas que não fecham", "Cartão, empréstimo, contas atrasadas", "dividas"],
  ["pausa", "Apostas fora de controle", "Pix para bets que somem do mês", "apostas"],
  ["escudo", "Medo de golpes", "Boletos, Pix e ligações suspeitas", "golpes"],
  ["relogio", "Renda que muda todo mês", "Autônomo, MEI, aplicativo", "renda_variavel"],
  ["jarro", "Quero guardar e não voltar", "Saí das dívidas e quero segurança", "reserva"],
] as const;

type Peso = (typeof PESOS)[number][3];

const MODOS = [
  ["upload", "Enviar fatura ou extrato", "CSV, OFX ou PDF. Nada é conectado ao seu banco."],
  ["banco", "Conectar pelo Open Finance", "Ambiente de testes (sandbox), só leitura. Depois, busca lançamentos novos sozinho."],
] as const;

const COMBINADO = [
  "O PANDORA só lê. Nunca movimenta seu dinheiro.",
  "Nome, CPF e conta são mascarados antes de qualquer IA.",
  "Você apaga tudo quando quiser.",
] as const;

/**
 * Telas 1b a 1d da galeria: as três perguntas depois de "Começar".
 *
 * O aceite começa desmarcado, porque a LGPD exige que a pessoa marque por conta
 * própria; sem ele, "Abrir minha caixa" fica desativado. O aceite é registrado
 * em POST /consentimentos, na hora ou depois do login, e só então o sentimento
 * e o que pesa vão para o perfil. Pergunta pulada não é enviada.
 */
export function Perguntas() {
  const { OpcaoCartao, Cartao, Icone, Botao } = usePandora();
  const router = useRouter();
  const [passo, setPasso] = useState<1 | 2 | 3>(1);
  const [sentimento, setSentimento] = useState(5);
  const [peso, setPeso] = useState<Peso>(PESOS[0][3]);
  const [respondidas, setRespondidas] = useState({ sentimento: false, peso: false });
  const [modo, setModo] = useState<string>(MODOS[0][0]);
  const [aceite, setAceite] = useState(false);
  const titulo = useRef<HTMLHeadingElement>(null);
  const primeiraVez = useRef(true);

  // A cada passo, o foco vai para a pergunta (o primeiro passo segue o foco normal da página).
  useEffect(() => {
    if (primeiraVez.current) {
      primeiraVez.current = false;
      return;
    }
    titulo.current?.focus();
  }, [passo]);

  const [registrando, setRegistrando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  // Com `cacheComponents`, o Next guarda esta tela escondida depois de "Abrir minha caixa". Quem voltava
  // a ela achava o botão desativado para sempre, porque `registrando` ficava ligado. Ao esconder, desliga.
  useEffect(() => () => setRegistrando(false), []);

  /** As respostas dadas, no formato do perfil: a escala de 1 a 10 tem cinco rótulos, e a API guarda 1 a 5. */
  function respostas(): PerfilEntrada {
    return {
      ...(respondidas.sentimento ? { sentimento: Math.ceil(sentimento / 2) } : {}),
      ...(respondidas.peso ? { preocupacao: peso } : {}),
    };
  }

  function entrarDepois() {
    marcarConsentimentoPendente();
    guardarRespostas(respostas());
    router.push(ROTA_ENTRAR);
  }

  async function abrirCaixa() {
    if (modo === "banco") pedirBanco();
    if (!lerToken()) {
      entrarDepois();
      return;
    }
    setRegistrando(true);
    setErro(null);
    try {
      await registrarConsentimento();
    } catch (falha) {
      if (falha instanceof ErroApi && falha.status === 401) {
        entrarDepois();
        return;
      }
      setErro(falha instanceof ErroApi ? falha.message : "Algo deu errado. Tente de novo.");
      setRegistrando(false);
      return;
    }
    await guardarNoPerfil(respostas());
    router.push(ROTA_DEPOIS_DAS_PERGUNTAS);
  }

  function avancar(de: 1 | 2, respondeu: boolean) {
    const campo = de === 1 ? "sentimento" : "peso";
    setRespondidas((atual) => ({ ...atual, [campo]: respondeu }));
    setPasso(de === 1 ? 2 : 3);
  }

  if (passo === 1) {
    return (
      <div className="pd-pergunta-tela">
        <ProgressoFluxo passo={1} total={3} onVoltar={() => router.push("/")} onPular={() => avancar(1, false)} />
        <h1 className="pd-pergunta-titulo" ref={titulo} tabIndex={-1}>
          Como você se sente sobre seu dinheiro hoje?
        </h1>
        <p className="pd-pergunta-sub">Nenhuma resposta é errada. Isso só mostra de onde partimos.</p>
        <div className="pd-empurra" />
        <EscalaSentimentoControlada valor={sentimento} onChange={setSentimento} />
        <div className="pd-empurra" />
        <Botao bloco seta onClick={() => avancar(1, true)}>
          Continuar
        </Botao>
      </div>
    );
  }

  if (passo === 2) {
    return (
      <div className="pd-pergunta-tela">
        <ProgressoFluxo passo={2} total={3} onVoltar={() => setPasso(1)} onPular={() => avancar(2, false)} />
        <h1 className="pd-pergunta-titulo" ref={titulo} tabIndex={-1}>
          O que mais pesa hoje?
        </h1>
        <div role="radiogroup" aria-label="O que mais pesa hoje" className="pd-demo-coluna">
          {PESOS.map(([icone, nome, descricao, valor]) => (
            <OpcaoCartao
              key={valor}
              icone={icone}
              titulo={nome}
              descricao={descricao}
              marcada={peso === valor}
              onClick={() => setPeso(valor)}
            />
          ))}
        </div>
        <div className="pd-empurra" />
        <Botao bloco seta onClick={() => avancar(2, true)}>
          Continuar
        </Botao>
      </div>
    );
  }

  return (
    <div className="pd-pergunta-tela">
      <ProgressoFluxo passo={3} total={3} onVoltar={() => setPasso(2)} />
      <h1 className="pd-pergunta-titulo" ref={titulo} tabIndex={-1}>
        Como quer começar?
      </h1>
      <div role="radiogroup" aria-label="Como quer começar" className="pd-demo-coluna">
        {MODOS.map(([icone, nome, descricao]) => (
          <OpcaoCartao
            key={nome}
            icone={icone}
            titulo={nome}
            descricao={descricao}
            marcada={modo === icone}
            onClick={() => setModo(icone)}
          />
        ))}
      </div>
      <Cartao tom="apoio" titulo="O combinado">
        <ul className="pd-lista">
          {COMBINADO.map((item) => (
            <li key={item}>
              <Icone nome="check" tamanho={20} />
              <span className="pd-lista-texto">{item}</span>
            </li>
          ))}
        </ul>
      </Cartao>
      <ConsentimentoControlado marcado={aceite} onChange={setAceite}>
        Concordo com o uso dos meus dados para este diagnóstico.
      </ConsentimentoControlado>
      <Erro>{erro}</Erro>
      <div className="pd-empurra" />
      <Botao bloco seta desativado={!aceite || registrando} onClick={abrirCaixa}>
        Abrir minha caixa
      </Botao>
    </div>
  );
}
