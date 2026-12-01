"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { aberturaVista } from "@/lib/abertura/portao";
import { guardarCompartilhado } from "@/lib/guardiao/compartilhado";
import { ROTA_CONFERIR_LOJA } from "@/lib/navegacao";

/**
 * Manda para a abertura quem abre o site direto numa tela do app.
 * Só roda no navegador (fica dentro do PandoraProvider), então dá para ler
 * o `sessionStorage` já no primeiro render, sem piscar a tela de destino.
 */
export function PortaoAbertura({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [liberado] = useState(() => {
    // Quem compartilhou um anúncio quer conferir agora: vai direto, sem passar pela abertura.
    const { pathname, search } = window.location;
    if (pathname === ROTA_CONFERIR_LOJA && search) {
      guardarCompartilhado(search);
      return true;
    }
    return aberturaVista();
  });

  useEffect(() => {
    if (!liberado) router.replace("/");
  }, [liberado, router]);

  return liberado ? children : null;
}
