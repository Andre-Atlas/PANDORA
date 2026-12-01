"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { ContatosAvisados } from "@/components/apoio/ContatosAvisados";
import { PedirContato } from "@/components/apoio/PedirContato";
import { Campo } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { DadosDoMed } from "@/components/DadosDoMed";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { conferirDocumento } from "@/lib/api/cliente";
import type { Conferencia } from "@/lib/api/tipos";
import { TAMANHO_MAXIMO_DO_ANEXO } from "@/lib/anexos";
import { reais } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/**
 * Estado E2 da galeria, em leitura ampliada: a pessoa envia um boleto, um print
 * ou um código Pix e recebe o veredito (RF08). Quem decide é a API; a tela mostra
 * e lê em voz alta.
 */
export function Verificacao() {
  const [resultado, setResultado] = useState<Conferencia | null>(null);
  return resultado ? (
    <Veredito resultado={resultado} onOutro={() => setResultado(null)} />
  ) : (
    <Pedido onResultado={setResultado} />
  );
}

function Pedido({ onResultado }: { onResultado: (r: Conferencia) => void }) {
  const { Botao } = usePandora();
  const router = useRouter();
  const acao = useAcao();
  const idArquivo = useId();
  const titulo = useRef<HTMLHeadingElement>(null);
  const [arquivo, setArquivo] = useState<File | undefined>();
  const [linha, setLinha] = useState("");
  const [pix, setPix] = useState("");

  useEffect(() => titulo.current?.focus(), []);

  function conferir(evento: FormEvent) {
    evento.preventDefault();
    const linhaDigitavel = linha.trim();
    const qrcodePix = pix.trim();
    if (!arquivo && !linhaDigitavel && !qrcodePix) {
      acao.setErro("Envie um arquivo, a linha digitável ou o código Pix.");
      return;
    }
    if (arquivo && arquivo.size > TAMANHO_MAXIMO_DO_ANEXO) {
      acao.setErro("O arquivo passa de 5 MB. Envie um menor.");
      return;
    }
    void acao.executar(async () => onResultado(await conferirDocumento({ arquivo, linhaDigitavel, qrcodePix })));
  }

  return (
    <div className="pd-ampliado pd-acessivel pd-contido">
      <h1 className="pd-ampliado-titulo" ref={titulo} tabIndex={-1}>
        Antes de pagar, confira
      </h1>
      <p>Envie uma foto, um print ou o PDF. Ou cole o código. Nada é guardado.</p>
      <form className="app-formulario" onSubmit={conferir} aria-label="Conferir documento" noValidate>
        <div className="app-campo-grupo">
          <label className="app-rotulo" htmlFor={idArquivo}>
            Foto, print ou PDF
          </label>
          <input
            id={idArquivo}
            className="app-campo"
            type="file"
            accept="image/png,image/jpeg,image/webp,application/pdf"
            onChange={(e) => setArquivo(e.target.files?.[0])}
          />
        </div>
        <Campo
          rotulo="Linha digitável do boleto"
          inputMode="numeric"
          maxLength={256}
          value={linha}
          onChange={(e) => setLinha(e.target.value)}
        />
        <Campo rotulo="Pix copia e cola" maxLength={4096} value={pix} onChange={(e) => setPix(e.target.value)} />
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Conferindo…" : "Conferir"}</BotaoEnviar>
      </form>
      <p role="status" className="pd-apoio">
        {acao.enviando ? "Lendo o documento. Pode levar alguns segundos." : null}
      </p>
      <Botao bloco variante="fantasma" onClick={() => router.push("/guardiao")}>
        Voltar ao Guardião
      </Botao>
    </div>
  );
}

const CABECALHO: Record<Conferencia["veredito"], { titulo: string; frase: string }> = {
  pare: { titulo: "PARE!", frase: "Não pague nem transfira." },
  sem_indicios: {
    titulo: "Não achei sinais de golpe",
    frase: "Isso não é um aval: confirme por um telefone que você já conhecia antes de pagar.",
  },
  nao_lido: {
    titulo: "Não consegui ler",
    frase: "Tente uma foto mais nítida, o PDF original ou digite a linha do boleto.",
  },
};

function Veredito({ resultado, onOutro }: { resultado: Conferencia; onOutro: () => void }) {
  const { Disco, Botao } = usePandora();
  const router = useRouter();
  const titulo = useRef<HTMLHeadingElement>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const cabecalho = CABECALHO[resultado.veredito];
  const pare = resultado.veredito === "pare";
  const pontos = [...new Set([...resultado.motivos, ...resultado.sinais])];
  const { boleto, pix } = resultado;

  useEffect(() => {
    titulo.current?.focus();
    return () => window.speechSynthesis?.cancel();
  }, []);

  // A síntese de voz do próprio navegador lê o veredito.
  function ouvir() {
    const sintese = typeof window !== "undefined" ? window.speechSynthesis : undefined;
    if (!sintese || typeof SpeechSynthesisUtterance === "undefined") {
      setAviso("Este navegador não lê texto em voz alta.");
      return;
    }
    sintese.cancel();
    const fala = new SpeechSynthesisUtterance([cabecalho.titulo, cabecalho.frase, ...pontos].join(". "));
    fala.lang = "pt-BR";
    fala.rate = 0.9;
    sintese.speak(fala);
  }

  return (
    <div className="pd-ampliado pd-acessivel pd-contido">
      <div className="pd-ampliado-veredito">
        {pare ? (
          <span role="img" aria-label="Alerta">
            <Disco tom="alerta" icone="alerta" tamanho="grande" />
          </span>
        ) : null}
        <h1 className="pd-ampliado-titulo" ref={titulo} tabIndex={-1}>
          {cabecalho.titulo}
        </h1>
        <p style={{ fontWeight: 700 }}>{cabecalho.frase}</p>
      </div>

      {pontos.length > 0 ? (
        <ul className="pd-lista" aria-label="O que chamou atenção">
          {pontos.map((p) => (
            <li key={p}>
              <span className="pd-lista-texto">{p}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {boleto ? (
        <p>
          Boleto{boleto.codigo_banco ? ` do banco ${boleto.codigo_banco}` : ""}
          {boleto.valor_centavos != null ? `, de ${reais(boleto.valor_centavos)}` : ""}.{" "}
          {boleto.linha_valida ? "Os dígitos da linha conferem." : "Os dígitos da linha não conferem."}
        </p>
      ) : null}
      {pix ? (
        <p>
          Pix{pix.recebedor ? ` para ${pix.recebedor}` : ""}
          {pix.valor_centavos != null ? `, de ${reais(pix.valor_centavos)}` : ""}.
        </p>
      ) : null}
      {resultado.instrucao_oculta_bloqueada ? (
        <p>O documento trazia um texto tentando dar ordens ao assistente. Ele foi ignorado.</p>
      ) : null}

      {resultado.roteiro_med.length > 0 ? (
        <details className="app-detalhes" open={pare}>
          <summary>Se o Pix já foi feito</summary>
          <p>O pedido de devolução (MED) pode ser feito em até {resultado.prazo_med_dias} dias.</p>
          {/* Os passos já chegam numerados. */}
          {resultado.roteiro_med.map((passo) => (
            <p key={passo}>{passo}</p>
          ))}
          <DadosDoMed idFimAFim={resultado.id_fim_a_fim} />
        </details>
      ) : null}
      {resultado.explicacao ? (
        <details className="app-detalhes">
          <summary>Explicação completa</summary>
          <p className="app-texto-resposta">{resultado.explicacao}</p>
        </details>
      ) : null}

      <ContatosAvisados quantos={resultado.contatos_avisados} />

      <div className="pd-empurra" />
      <p role="status">{aviso}</p>
      {pare ? <PedirContato ampliado /> : null}
      <Botao bloco ampliado icone="som" onClick={ouvir}>
        Ouvir o resultado
      </Botao>
      <Botao bloco ampliado variante="secundario" icone="upload" onClick={onOutro}>
        Conferir outro
      </Botao>
      <Botao bloco ampliado variante="secundario" icone="microfone" onClick={() => router.push("/elpis")}>
        Falar com Elpis
      </Botao>
      <Botao bloco variante="fantasma" onClick={() => router.push("/guardiao")}>
        Voltar ao Guardião
      </Botao>
    </div>
  );
}
