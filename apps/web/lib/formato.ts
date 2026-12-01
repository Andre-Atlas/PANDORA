/** Formatos de dinheiro e data em português do Brasil. A API manda valores em centavos e meses como "2026-10". */

const REAIS = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

/** 285000 → "R$ 2.850,00" (o Intl usa espaço não separável depois do "R$"). */
export const reais = (centavos: number) => REAIS.format(centavos / 100);

const MES = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "UTC" });

/** "2026-10" → "outubro de 2026". */
export function nomeDoMes(mes: string): string {
  const [ano, numero] = mes.split("-").map(Number);
  return MES.format(new Date(Date.UTC(ano, numero - 1, 1)));
}

/** Mês de uma data ISO da API, no fuso em que ela foi escrita: "2026-10-15T00:00:00-03:00" → "2026-10". */
export const mesDaData = (dataIso: string) => dataIso.slice(0, 7);

/** "2026-10-15T00:00:00-03:00" → "15/10". Lê o dia do próprio texto, sem converter fuso. */
export function diaEMes(dataIso: string): string {
  const [, mes, dia] = dataIso.slice(0, 10).split("-");
  return `${dia}/${mes}`;
}

/** Mês corrente no relógio do aparelho, no formato da API. */
export function mesAtual(agora: Date = new Date()): string {
  return `${agora.getFullYear()}-${String(agora.getMonth() + 1).padStart(2, "0")}`;
}

/**
 * Valor digitado em reais → centavos: "1.234,56", "1234,56", "R$ 80" ou "80.5".
 * Devolve `null` para o que não for um valor. Não arredonda por ponto flutuante.
 */
export function centavosDeTexto(texto: string): number | null {
  const limpo = texto.replace(/R\$|\s/g, "");
  const negativo = limpo.startsWith("-");
  const numero = negativo ? limpo.slice(1) : limpo;
  // Com vírgula, o ponto separa milhares; sem vírgula, "1.234" também é milhar e "80.5" é decimal.
  const normalizado = numero.includes(",")
    ? numero.replace(/\./g, "").replace(",", ".")
    : /^\d{1,3}(\.\d{3})+$/.test(numero)
      ? numero.replace(/\./g, "")
      : numero;
  const partes = /^(\d+)(?:\.(\d{1,2}))?$/.exec(normalizado);
  if (!partes) return null;
  const centavos = Number(partes[1]) * 100 + Number((partes[2] ?? "").padEnd(2, "0"));
  return negativo ? -centavos : centavos;
}

/** 285000 → "2850,00", para preencher um campo de valor. */
export const textoDeCentavos = (centavos: number | null | undefined) =>
  centavos == null ? "" : (centavos / 100).toFixed(2).replace(".", ",");

/** Taxa digitada em porcento ("112,5") → o texto decimal que a API lê ("112.5"). */
export function taxaDeTexto(texto: string): string | null {
  const limpo = texto.replace(/[%\s]/g, "").replace(",", ".");
  return /^\d+(\.\d+)?$/.test(limpo) ? limpo : null;
}

/** "112.5000" → "112,5%". */
export const porcento = (valor: string | number) =>
  `${Number(valor).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%`;

/** "2026-10-15" ou data ISO → "15/10/2026", lendo o próprio texto, sem converter fuso. */
export function dataCurta(dataIso: string): string {
  const [ano, mes, dia] = dataIso.slice(0, 10).split("-");
  return `${dia}/${mes}/${ano}`;
}

/** Data e hora no relógio do aparelho: "15/10 às 23:00". */
export function dataEHora(dataIso: string): string {
  const data = new Date(dataIso);
  const dia = data.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
  const hora = data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return `${dia} às ${hora}`;
}

/** 0 = segunda … 6 = domingo, como na API. */
export const DIAS_DA_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"] as const;
