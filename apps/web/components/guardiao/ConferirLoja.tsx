"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar, CabecalhoMitoVoltar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { Ouvir } from "@/components/Ouvir";
import { useAcao } from "@/components/useCarregar";
import { conferirLoja } from "@/lib/api/cliente";
import type { ConferenciaDeLoja, PagamentoDaLoja, SinalDaLoja } from "@/lib/api/tipos";
import { TAMANHO_MAXIMO_DO_ANEXO } from "@/lib/anexos";
import { compartilhado, esquecerCompartilhado, guardarCompartilhado } from "@/lib/guardiao/compartilhado";
import { comprimirImagem } from "@/lib/imagens";
import { voltarParaPaiOuHistorico } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

const PAGAMENTOS: [PagamentoDaLoja, string][] = [
  ["nao_sei", "Não sei"],
  ["so_pix_pessoa", "Só Pix, no nome de uma pessoa"],
  ["so_pix_empresa", "Só Pix, no nome de uma empresa"],
  ["aceita_cartao", "Aceitam cartão"],
];

/**
 * Antes de comprar: quatro sinais de loja falsa, cada um com o porquê (RF07). Recebe também o que foi
 * compartilhado de outro app. Quem confere é a API; para as bases públicas vão só o CNPJ e o domínio.
 */
export function ConferirLoja() {
  const router = useRouter();
  const [resultado, setResultado] = useState<ConferenciaDeLoja | null>(null);

  return (
    <>
      <CabecalhoMitoVoltar titulo="Conferir loja" onVoltar={() => voltarParaPaiOuHistorico(router, "/guardiao")}>
        <p className="pd-mito-sub">Antes de pagar, veja os sinais.</p>
      </CabecalhoMitoVoltar>
      <div className="pd-corpo">
        <div className="app-largura-toda">
          {resultado ? (
            <Resultado resultado={resultado} onOutra={() => setResultado(null)} />
          ) : (
            <Pedido onResultado={setResultado} />
          )}
        </div>
        <Link href="/guardiao" className="pd-botao pd-botao-fantasma">
          Voltar ao Guardião
        </Link>
      </div>
    </>
  );
}

function Pedido({ onResultado }: { onResultado: (r: ConferenciaDeLoja) => void }) {
  const { Cartao } = usePandora();
  const acao = useAcao();
  const idArquivo = useId();
  const idTexto = useId();
  // O que veio do "Compartilhar" preenche o formulário; os parâmetros saem do endereço em seguida.
  const [inicial] = useState(() => {
    guardarCompartilhado(window.location.search);
    return compartilhado();
  });
  const [link, setLink] = useState(inicial.link);
  const [texto, setTexto] = useState(inicial.texto);
  const [arquivo, setArquivo] = useState<File | undefined>();
  const [cnpj, setCnpj] = useState("");
  const [semCnpj, setSemCnpj] = useState(false);
  const [pagamento, setPagamento] = useState<PagamentoDaLoja>("nao_sei");
  const [desconto, setDesconto] = useState("");
  const [pressa, setPressa] = useState(false);

  useEffect(() => {
    if (window.location.search) window.history.replaceState(null, "", window.location.pathname);
  }, []);

  function conferir(evento: FormEvent) {
    evento.preventDefault();
    if (!link.trim() && !texto.trim() && !cnpj.trim() && !arquivo) {
      acao.setErro("Mande o link, o texto, o print do anúncio ou o CNPJ da loja.");
      return;
    }
    const percentual = desconto.trim() ? Number(desconto) : undefined;
    if (percentual !== undefined && !(Number.isInteger(percentual) && percentual >= 0 && percentual <= 100)) {
      acao.setErro("O desconto vai de 0 a 100.");
      return;
    }
    void acao.executar(async () => {
      const imagem = arquivo ? await comprimirImagem(arquivo) : undefined;
      if (imagem && imagem.size > TAMANHO_MAXIMO_DO_ANEXO) {
        acao.setErro("O arquivo passa de 5 MB. Envie um menor.");
        return;
      }
      const conferido = await conferirLoja({
        arquivo: imagem,
        link: link.trim(),
        texto: texto.trim(),
        cnpj: cnpj.trim(),
        semCnpj,
        pagamento,
        desconto: percentual,
        pressa,
      });
      esquecerCompartilhado();
      onResultado(conferido);
    });
  }

  return (
    <Cartao titulo="Antes de pagar">
      <p>Mande o que você tem. Quanto mais, mais sinais dá para conferir.</p>
      <form className="app-formulario" onSubmit={conferir} aria-label="Conferir loja" noValidate>
        <Campo rotulo="Endereço do site da loja" inputMode="url" maxLength={2048} value={link}
          onChange={(e) => setLink(e.target.value)} />
        <div className="app-campo-grupo">
          <label className="app-rotulo" htmlFor={idArquivo}>
            Print do anúncio
          </label>
          <input id={idArquivo} className="app-campo" type="file" accept="image/png,image/jpeg,image/webp"
            onChange={(e) => setArquivo(e.target.files?.[0])} />
        </div>
        <div className="app-campo-grupo">
          <label className="app-rotulo" htmlFor={idTexto}>
            Texto do anúncio ou da conversa
          </label>
          <textarea id={idTexto} className="app-campo" rows={3} maxLength={8000} value={texto}
            onChange={(e) => setTexto(e.target.value)} />
        </div>
        <Selecao rotulo="Como pedem para pagar?" value={pagamento}
          onChange={(e) => setPagamento(e.target.value as PagamentoDaLoja)}>
          {PAGAMENTOS.map(([valor, nome]) => (
            <option key={valor} value={valor}>
              {nome}
            </option>
          ))}
        </Selecao>
        <Campo rotulo="CNPJ da loja" dica="Costuma ficar no fim da página do site." inputMode="numeric" maxLength={20}
          value={cnpj} onChange={(e) => setCnpj(e.target.value)} />
        <label className="pd-consentimento">
          <input type="checkbox" checked={semCnpj} onChange={(e) => setSemCnpj(e.target.checked)} />
          <span>Procurei e não achei CNPJ</span>
        </label>
        <Campo rotulo="Desconto anunciado (%)" inputMode="numeric" maxLength={3} value={desconto}
          onChange={(e) => setDesconto(e.target.value)} />
        <label className="pd-consentimento">
          <input type="checkbox" checked={pressa} onChange={(e) => setPressa(e.target.checked)} />
          <span>Tem relógio correndo ou aviso de que acaba logo</span>
        </label>
        <Erro>{acao.erro}</Erro>
        <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Conferindo…" : "Conferir"}</BotaoEnviar>
      </form>
      <p className="pd-apoio">
        Para conferir, o PANDORA consulta o CNPJ na BrasilAPI e o endereço do site no RDAP. Só o CNPJ e o domínio saem
        para essas consultas. Nada é guardado.
      </p>
      <p role="status" className="pd-apoio">
        {acao.enviando ? "Conferindo. Com print, pode levar alguns segundos." : null}
      </p>
    </Cartao>
  );
}

const SITUACAO: Record<SinalDaLoja["situacao"], { nome: string; tom: "alerta" | "neutro" | "ok" }> = {
  encontrado: { nome: "Sinal de golpe", tom: "alerta" },
  nao_conferido: { nome: "Não conferido", tom: "neutro" },
  nao_encontrado: { nome: "Não apareceu", tom: "ok" },
};

const falado = (r: ConferenciaDeLoja) =>
  [r.veredito, r.conselho, ...r.sinais.filter((s) => s.situacao === "encontrado").map((s) => s.detalhe)].join(" ");

function Resultado({ resultado, onOutra }: { resultado: ConferenciaDeLoja; onOutra: () => void }) {
  const { Cartao, Selo, Botao } = usePandora();
  const consultados = [
    resultado.cnpj_consultado ? `o CNPJ ${resultado.cnpj_consultado}` : null,
    resultado.dominio_consultado ? `o domínio ${resultado.dominio_consultado}` : null,
  ].filter(Boolean);
  const comRisco = resultado.risco === "alto" || resultado.risco === "medio";

  return (
    <>
      <div role="status">
        <Cartao tom={comRisco ? "alerta" : "apoio"} titulo={resultado.veredito}>
          <p>{resultado.conselho}</p>
          <Ouvir texto={falado(resultado)} rotulo="Ouvir o resultado" />
        </Cartao>
      </div>
      <Cartao titulo="Os quatro sinais">
        <ul className="pd-lista" aria-label="Sinais conferidos">
          {resultado.sinais.map((s) => (
            <li key={s.codigo}>
              <span className="pd-lista-texto">
                <strong>{s.titulo}</strong>
                <br />
                <Selo tom={SITUACAO[s.situacao].tom}>{SITUACAO[s.situacao].nome}</Selo>
                <br />
                {s.detalhe}
                <br />
                <span className="pd-apoio">Por que importa: {s.porque}</span>
              </span>
            </li>
          ))}
        </ul>
        {consultados.length ? (
          <p className="pd-apoio">Para a consulta pública saiu só {consultados.join(" e ")}.</p>
        ) : null}
      </Cartao>
      <Botao bloco variante="secundario" onClick={onOutra}>
        Conferir outra loja
      </Botao>
    </>
  );
}
