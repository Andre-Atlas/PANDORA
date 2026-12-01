/** Valores de teste, só para o ambiente local. Cada rodada cria uma conta nova e a apaga no fim. */
export const SENHA_DE_TESTE = "teste-local-pandora";

export const emailDeTeste = () => `e2e-${Date.now()}@exemplo.com`;

/** Extrato sintético dos três meses anteriores: renda, contas fixas, mercado e apostas à noite. */
export function extratoSintetico(hoje = new Date()): string {
  const linhas = ["data;descricao;valor;forma_pagamento"];
  for (const atras of [3, 2, 1]) {
    const mes = new Date(hoje.getFullYear(), hoje.getMonth() - atras, 1);
    const lancar = (dia: number, hora: string, descricao: string, valor: string, forma: string) => {
      const data = `${mes.getFullYear()}-${String(mes.getMonth() + 1).padStart(2, "0")}-${String(dia).padStart(2, "0")}`;
      linhas.push(`${data}T${hora};${descricao};${valor};${forma}`);
    };
    lancar(5, "08:00:00", "PIX RECEBIDO SALARIO EMPRESA EXEMPLO", "2850.00", "PIX");
    lancar(6, "10:00:00", "ALUGUEL IMOBILIARIA CENTRAL", "-900.00", "BOLETO");
    lancar(10, "10:00:00", "CONTA DE LUZ ENERGIA", "-142.10", "DIRECT_DEBIT");
    lancar(12, "10:00:00", "PAGAMENTO FATURA CARTAO", "-310.00", "BOLETO");
    for (const dia of [3, 9, 16, 23]) lancar(dia, "18:20:00", "COMPRA DEBITO SUPERMERCADO BOM PRECO", "-123.40", "DEBIT_CARD");
    for (const dia of [4, 11, 18]) lancar(dia, "07:45:00", "UBER VIAGEM", "-24.90", "DEBIT_CARD");
    for (const dia of [5, 8, 21]) lancar(dia, "23:41:00", "PIX ENVIADO BETANO", "-60.00", "PIX");
    lancar(22, "21:10:00", "PIX RECEBIDO BETANO PREMIO", "35.00", "PIX");
  }
  return linhas.join("\n");
}
