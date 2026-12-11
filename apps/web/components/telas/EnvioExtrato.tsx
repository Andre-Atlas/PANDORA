"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { comoErroApi, useCarregar } from "@/components/useCarregar";
import { enviarExtrato, obterApostas, situacaoExtrato } from "@/lib/api/cliente";
import type { Extrato, ResumoApostas } from "@/lib/api/tipos";
import { dataCurta, reais } from "@/lib/formato";
import { comprimirImagem, eImagem } from "@/lib/imagens";
import { ROTA_PROTEGER_CONTA } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

type Envio =
  | { nome: string; tipo: "esperando" | "enviando" | "lendo" }
  | { nome: string; tipo: "pronto"; extrato: Extrato }
  | { nome: string; tipo: "erro"; mensagem: string };

/** Quantas vezes perguntar pela situação de um arquivo ainda em processamento, e de quanto em quanto. */
const CONSULTAS = { arquivo: { vezes: 10, ms: 1000 }, imagem: { vezes: 100, ms: 3000 } };
const esperar = (ms: number) => new Promise((pronto) => setTimeout(pronto, ms));
const emAndamento = (e: Extrato) => e.status === "recebido" || e.status === "processando";
const ACEITOS =
  ".csv,.ofx,.qfx,.xlsx,.pdf,text/csv,application/pdf,application/x-ofx," +
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,image/png,image/jpeg,image/webp";

/** Extrato ou fatura em arquivo, ou vários prints de uma vez (RF01). */
export function EnvioExtrato({ primeiro, onConcluido }: { primeiro: boolean; onConcluido: () => void }) {
  const { Cartao, Botao } = usePandora();
  const entrada = useRef<HTMLInputElement>(null);
  const idEntrada = useId();
  const [envios, setEnvios] = useState<Envio[]>([]);
  const [ocupado, setOcupado] = useState(false);
  // Muda a cada leva que trouxe lançamentos novos: o resumo das apostas é refeito.
  const [leva, setLeva] = useState(0);
  const [arrastando, setArrastando] = useState(false);
  const naTela = useRef(true);

  useEffect(() => {
    naTela.current = true;
    return () => {
      naTela.current = false;
    };
  }, []);

  const marcar = (indice: number, envio: Envio) =>
    setEnvios((atuais) => atuais.map((e, i) => (i === indice ? envio : e)));

  async function enviar(arquivos: File[]) {
    setOcupado(true);
    setEnvios(arquivos.map((a) => ({ nome: a.name, tipo: "esperando" })));
    let novos = 0;
    const pendentes = new Map<number, Extrato>();
    const guardar = (indice: number, extrato: Extrato) => {
      const nome = arquivos[indice].name;
      if (extrato.status === "falhou") {
        marcar(indice, { nome, tipo: "erro", mensagem: extrato.avisos?.[0] ?? "Não consegui ler esse arquivo." });
        return;
      }
      marcar(indice, { nome, tipo: "pronto", extrato });
      if (extrato.status === "concluido") {
        novos += extrato.transacoes_importadas ?? 0;
        onConcluido();
      }
    };

    try {
      // Um de cada vez: poupa a conexão, e o que se repete entre prints é descartado na ordem.
      for (const [i, arquivo] of arquivos.entries()) {
        marcar(i, { nome: arquivo.name, tipo: "enviando" });
        try {
          const extrato = await enviarExtrato(await comprimirImagem(arquivo));
          if (emAndamento(extrato)) {
            pendentes.set(i, extrato);
            marcar(i, { nome: arquivo.name, tipo: "lendo" });
          } else guardar(i, extrato);
        } catch (erro) {
          marcar(i, { nome: arquivo.name, tipo: "erro", mensagem: comoErroApi(erro).message });
        }
      }

      const ritmo = arquivos.some(eImagem) ? CONSULTAS.imagem : CONSULTAS.arquivo;
      for (let vez = 0; vez < ritmo.vezes && pendentes.size > 0 && naTela.current; vez++) {
        await esperar(ritmo.ms);
        for (const [i, extrato] of [...pendentes]) {
          try {
            const agora = await situacaoExtrato(extrato.id);
            if (emAndamento(agora)) continue;
            pendentes.delete(i);
            guardar(i, agora);
          } catch (erro) {
            pendentes.delete(i);
            marcar(i, { nome: arquivos[i].name, tipo: "erro", mensagem: comoErroApi(erro).message });
          }
        }
      }
      for (const [i, extrato] of pendentes) guardar(i, extrato);
      if (novos > 0) setLeva((n) => n + 1);
    } finally {
      setOcupado(false);
      // Permite enviar o mesmo arquivo de novo.
      if (entrada.current) entrada.current.value = "";
    }
  }

  const enviando = envios.find((e) => e.tipo === "enviando");
  const prontos = envios.filter((e) => e.tipo === "pronto");
  const erros = envios.filter((e) => e.tipo === "erro");

  return (
    <Cartao
      sobre={primeiro ? "Para começar" : "Mais um mês"}
      titulo={primeiro ? "Envie um extrato ou fatura" : "Enviar outro extrato"}
    >
      <p>
        Em OFX, CSV, planilha (XLSX) ou PDF, ou prints e fotos da tela do banco (pode escolher vários). Nome, CPF
        e conta são mascarados antes de qualquer análise.
      </p>
      <ComoBaixar />
      <label htmlFor={idEntrada} className="pd-oculto">
        Extrato ou fatura
      </label>
      <input
        id={idEntrada}
        ref={entrada}
        className="pd-oculto"
        type="file"
        multiple
        accept={ACEITOS}
        tabIndex={-1}
        onChange={(e) => {
          const arquivos = [...(e.target.files ?? [])];
          if (arquivos.length > 0) void enviar(arquivos);
        }}
      />
      <div
        className={`app-soltar-arquivo${arrastando ? " app-soltar-arquivo-ativo" : ""}`}
        data-testid="soltar-arquivo"
        onDragOver={(e) => {
          if (ocupado) return;
          e.preventDefault();
          setArrastando(true);
        }}
        onDragLeave={() => setArrastando(false)}
        onDrop={(e) => {
          e.preventDefault();
          setArrastando(false);
          const arquivos = [...(e.dataTransfer?.files ?? [])];
          if (!ocupado && arquivos.length > 0) void enviar(arquivos);
        }}
      >
        <Botao
          variante={primeiro ? "primario" : "secundario"}
          icone="upload"
          desativado={ocupado}
          onClick={() => entrada.current?.click()}
        >
          {ocupado ? "Enviando…" : "Escolher arquivo"}
        </Botao>
        <p className="pd-apoio">ou arraste o arquivo para cá</p>
      </div>
      <div role="status" aria-live="polite">
        {enviando ? (
          <p className="pd-apoio app-consultando">
            Enviando {enviando.nome}
            {envios.length > 1 ? ` (${envios.indexOf(enviando) + 1} de ${envios.length})` : ""}…
          </p>
        ) : ocupado ? (
          <p className="pd-apoio app-consultando">Lendo… Prints e fotos levam alguns minutos.</p>
        ) : null}
        {prontos.map((e, i) => (
          <ResultadoExtrato key={`${e.nome}-${i}`} extrato={e.extrato} />
        ))}
      </div>
      {erros.map((e, i) => (
        <Erro key={`${e.nome}-${i}`}>{envios.length > 1 ? `${e.nome}: ${e.mensagem}` : e.mensagem}</Erro>
      ))}
      {leva > 0 && !ocupado ? <ApostasEncontradas key={leva} /> : null}
    </Cartao>
  );
}

/** Onde achar o arquivo no banco: o OFX é o que chega mais completo. */
function ComoBaixar() {
  return (
    <details className="app-detalhes">
      <summary>Como baixar o extrato do seu banco</summary>
      <ol className="app-passos">
        <li>No app ou no site do banco, abra o extrato da conta ou a fatura do cartão.</li>
        <li>
          Procure <strong>Exportar</strong>, <strong>Baixar</strong>, <strong>Salvar</strong> ou{" "}
          <strong>Compartilhar</strong> e escolha o período. Três meses dão um retrato melhor do que um.
        </li>
        <li>
          Se der para escolher o formato, prefira <strong>OFX</strong> (às vezes aparece como Money, Quicken ou
          gerenciador financeiro). Depois, CSV ou Excel (XLSX). PDF também serve.
        </li>
        <li>PDF com senha não abre aqui: baixe de novo sem senha, ou mande prints da tela.</li>
        <li>Planilha do Excel antigo (.xls): abra e salve como .xlsx ou .csv antes de enviar.</li>
      </ol>
    </details>
  );
}

function ResultadoExtrato({ extrato }: { extrato: Extrato }) {
  if (extrato.status !== "concluido") {
    return <p className="pd-apoio">{extrato.nome_arquivo} ainda está sendo lido. Volte em instantes.</p>;
  }
  const n = extrato.transacoes_importadas ?? 0;
  const avisos = extrato.avisos ?? [];
  return (
    <>
      <p className="pd-apoio">
        {extrato.nome_arquivo}: {n} {n === 1 ? "transação lida" : "transações lidas"}.
      </p>
      {avisos.length > 0 ? (
        <ul className="pd-lista">
          {avisos.map((aviso) => (
            <li key={aviso}>
              <span className="pd-lista-texto pd-apoio">{aviso}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

export function fraseDasApostas(r: ResumoApostas): string {
  const envios = r.quantidade === 1 ? "1 envio" : `${r.quantidade} envios`;
  const noite =
    r.noturnas > 0 ? ` ${r.noturnas === 1 ? "1 foi" : `${r.noturnas} foram`} entre 23h e 6h.` : "";
  return (
    `Encontrei ${envios} para sites de aposta entre ${dataCurta(r.desde)} e ${dataCurta(r.ate)}, ` +
    `somando ${reais(r.apostado_centavos)}.${noite} Você reconhece esses envios?`
  );
}

// Um print mandado agora pode ser de meses atrás: a pergunta olha um ano, não só o trimestre do Guardião.
const apostasDoUltimoAno = (sinal: AbortSignal) => obterApostas(sinal, 12);

/** Depois do envio, o que merece uma pergunta: envios para apostas (RF04). Sem acusar ninguém. */
function ApostasEncontradas() {
  const { Botao } = usePandora();
  const router = useRouter();
  const { carga } = useCarregar(apostasDoUltimoAno);
  const [reconhecidos, setReconhecidos] = useState(false);

  // Sem resposta ou sem apostas, nada a perguntar: o Guardião mostra o retrato e os erros.
  if (carga.tipo !== "pronto" || carga.dados.quantidade === 0) return null;
  const frase = fraseDasApostas(carga.dados);
  if (reconhecidos) {
    return (
      <p className="pd-apoio" role="status">
        Certo. O retrato completo das apostas fica no Guardião.
      </p>
    );
  }
  return (
    <div className="app-pergunta-apostas">
      <p>{frase}</p>
      <Ouvir texto={frase} />
      <Botao variante="primario" onClick={() => router.push(ROTA_PROTEGER_CONTA)}>
        Não fui eu
      </Botao>
      <Botao variante="secundario" onClick={() => setReconhecidos(true)}>
        Reconheço
      </Botao>
    </div>
  );
}
