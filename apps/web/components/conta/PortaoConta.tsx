"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { lerToken } from "@/lib/conta/sessao";

/** Tela de login e cadastro. */
export const ROTA_ENTRAR = "/entrar";

/** As telas do app pedem uma sessão: quem não tem vai para /entrar. */
export function PortaoConta({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [liberado] = useState(() => lerToken() !== null);

  useEffect(() => {
    if (!liberado) router.replace(ROTA_ENTRAR);
  }, [liberado, router]);

  return liberado ? children : null;
}
