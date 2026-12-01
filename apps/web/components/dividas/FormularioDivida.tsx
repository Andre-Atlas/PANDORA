"use client";

import { useState, type FormEvent } from "react";
import { Campo, Selecao } from "@/components/Campos";
import { BotaoEnviar } from "@/components/Controlados";
import { Erro } from "@/components/Estados";
import { useAcao } from "@/components/useCarregar";
import { alterarDivida, criarDivida } from "@/lib/api/cliente";
import type { Divida, DividaEntrada, Modalidade } from "@/lib/api/tipos";
import { NOME_DA_MODALIDADE } from "@/lib/dividas/nomes";
import { centavosDeTexto, taxaDeTexto, textoDeCentavos } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

interface Props {
  /** Presente ao editar; ausente ao cadastrar. */
  divida?: Divida;
  onSalva: () => void;
  onCancelar: () => void;
}

const texto = (valor: string | number | null | undefined) => (valor == null ? "" : String(valor).replace(".", ","));

/**
 * Cadastro e edição de uma dívida. Campo opcional em branco não é inventado: vai como `null`.
 * Numa dívida que veio do banco, credor, tipo e saldos são dele: só o resto é editado.
 */
export function FormularioDivida({ divida, onSalva, onCancelar }: Props) {
  const { Botao } = usePandora();
  const acao = useAcao();
  const doBanco = divida?.origem === "open_finance";
  const [campos, setCampos] = useState(() => ({
    credor: divida?.credor ?? "",
    modalidade: (divida?.modalidade ?? "rotativo_cartao") as Modalidade,
    saldo: textoDeCentavos(divida?.saldo_centavos),
    cet: divida?.cet_anual ? texto(Number(divida.cet_anual)) : "",
    juros: "",
    parcela: textoDeCentavos(divida?.parcela_mensal_centavos),
    parcelas: texto(divida?.parcelas_restantes),
    original: textoDeCentavos(divida?.saldo_original_centavos),
    atraso: texto(divida?.dias_atraso ?? 0),
  }));
  const mudar = (nome: keyof typeof campos) => (e: { target: { value: string } }) =>
    setCampos((atual) => ({ ...atual, [nome]: e.target.value }));
  const informal = campos.modalidade === "informal";

  /** Os campos que a pessoa pode completar em qualquer dívida, ou a frase que diz o que corrigir. */
  function lerComplemento(): Partial<DividaEntrada> | string {
    const opcionais = {
      parcela_mensal_centavos: [campos.parcela, centavosDeTexto, "parcela do mês"],
      cet_anual: [campos.cet, taxaDeTexto, "CET ao ano"],
      juros_mensal: [campos.juros, taxaDeTexto, "juros ao mês"],
      parcelas_restantes: [campos.parcelas, inteiro, "parcelas que faltam"],
    } as const;
    const lidos: Record<string, string | number | null> = {};
    for (const [campo, [valor, converter, nome]] of Object.entries(opcionais)) {
      const limpo = valor.trim();
      const convertido = limpo ? converter(limpo) : null;
      if (limpo && (convertido === null || Number(convertido) < 0)) return `Confira o campo "${nome}".`;
      lidos[campo] = convertido;
    }
    // Ao editar, taxa mensal em branco não apaga a anual que veio calculada.
    if (lidos.juros_mensal === null) delete lidos.juros_mensal;

    const atraso = campos.atraso.trim() ? inteiro(campos.atraso.trim()) : 0;
    if (atraso === null) return 'Confira o campo "dias em atraso".';
    return { dias_atraso: atraso, ...lidos };
  }

  /** Os dados de uma dívida cadastrada à mão: o essencial mais o complemento. */
  function lerCompleta(): DividaEntrada | string {
    const credor = campos.credor.trim();
    if (!credor) return "Informe para quem você deve.";
    const saldo = centavosDeTexto(campos.saldo.trim());
    if (saldo === null || saldo < 0) return "Informe quanto falta pagar. Exemplo: 1.250,00.";
    const original = campos.original.trim() ? centavosDeTexto(campos.original.trim()) : null;
    if (campos.original.trim() && (original === null || original < 0)) return 'Confira o campo "valor original".';
    const complemento = lerComplemento();
    if (typeof complemento === "string") return complemento;
    return {
      dias_atraso: 0,
      ...complemento,
      credor,
      modalidade: campos.modalidade,
      saldo_centavos: saldo,
      saldo_original_centavos: original,
    };
  }

  /** O que gravar, ou a frase que diz o que corrigir. */
  function preparar(): (() => Promise<unknown>) | string {
    if (divida && doBanco) {
      const dados = lerComplemento();
      return typeof dados === "string" ? dados : () => alterarDivida(divida.id, dados);
    }
    const dados = lerCompleta();
    if (typeof dados === "string") return dados;
    return divida ? () => alterarDivida(divida.id, dados) : () => criarDivida(dados);
  }

  function salvar(evento: FormEvent) {
    evento.preventDefault();
    const gravar = preparar();
    if (typeof gravar === "string") {
      acao.setErro(gravar);
      return;
    }
    void acao.executar(async () => {
      await gravar();
      onSalva();
    });
  }

  return (
    <form
      className="app-formulario"
      onSubmit={salvar}
      aria-label={divida ? `Editar ${divida.credor}` : "Nova dívida"}
      noValidate
    >
      {doBanco ? (
        <p className="pd-apoio">
          Credor, tipo e saldo vêm do banco. Complete a taxa, a parcela e os dias de atraso.
        </p>
      ) : (
        <>
          <Campo rotulo="Para quem você deve" value={campos.credor} maxLength={120} onChange={mudar("credor")} />
          <Selecao rotulo="Tipo de dívida" value={campos.modalidade} onChange={mudar("modalidade")}>
            {Object.entries(NOME_DA_MODALIDADE).map(([valor, nome]) => (
              <option key={valor} value={valor}>
                {nome}
              </option>
            ))}
          </Selecao>
          <Campo rotulo="Quanto falta pagar (R$)" inputMode="decimal" value={campos.saldo} onChange={mudar("saldo")} />
        </>
      )}
      <Campo
        rotulo="CET ao ano (%)"
        dica="Está no contrato ou na fatura. Deixe em branco se não souber."
        inputMode="decimal"
        value={campos.cet}
        onChange={mudar("cet")}
      />
      <Campo
        rotulo="Ou os juros ao mês (%)"
        dica={
          informal
            ? "Se paga R$ 160 por mês só de juros num empréstimo de R$ 800, são 20 por cento."
            : undefined
        }
        inputMode="decimal"
        value={campos.juros}
        onChange={mudar("juros")}
      />
      <Campo rotulo="Parcela do mês (R$)" inputMode="decimal" value={campos.parcela} onChange={mudar("parcela")} />
      <Campo rotulo="Parcelas que faltam" inputMode="numeric" value={campos.parcelas} onChange={mudar("parcelas")} />
      {doBanco ? null : (
        <Campo
          rotulo={informal ? "Quanto você pegou emprestado (R$)" : "Valor original (R$)"}
          dica={
            informal
              ? "Serve para calcular quanto do que você já pagou foi só juros."
              : "No rotativo e no cheque especial, ajuda a conferir o teto de juros."
          }
          inputMode="decimal"
          value={campos.original}
          onChange={mudar("original")}
        />
      )}
      <Campo rotulo="Dias em atraso" inputMode="numeric" value={campos.atraso} onChange={mudar("atraso")} />
      <Erro>{acao.erro}</Erro>
      <BotaoEnviar desativado={acao.enviando}>{acao.enviando ? "Salvando…" : "Salvar dívida"}</BotaoEnviar>
      <Botao variante="fantasma" onClick={onCancelar}>
        Cancelar
      </Botao>
    </form>
  );
}

function inteiro(valor: string): number | null {
  return /^\d+$/.test(valor) ? Number(valor) : null;
}
