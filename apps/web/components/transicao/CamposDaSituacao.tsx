"use client";

import { Campo } from "@/components/Campos";
import type { Situacao } from "./situacao";

export function CamposDaSituacao({ valor, onChange }: { valor: Situacao; onChange: (s: Situacao) => void }) {
  const campo = (nome: keyof Situacao) => ({
    value: valor[nome],
    onChange: (e: { target: { value: string } }) => onChange({ ...valor, [nome]: e.target.value }),
  });
  return (
    <>
      <Campo rotulo="Dinheiro disponível hoje (R$)" dica="Conta, rescisão e multa que já entraram, e reserva."
        inputMode="decimal" maxLength={14} {...campo("caixa")} />
      <Campo rotulo="Despesas essenciais por mês (R$)" dica="Moradia, saúde, comida, escola e contas."
        inputMode="decimal" maxLength={14} {...campo("essencial")} />
      <Campo rotulo="Parcela do seguro-desemprego (R$)" dica="Em branco se não houver." inputMode="decimal"
        maxLength={14} {...campo("seguro")} />
      <Campo rotulo="Parcelas do seguro que ainda vão entrar" inputMode="numeric" maxLength={2}
        {...campo("parcelas")} />
    </>
  );
}
