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
  const [compartilhado] = useState(() => {
    // Quem compartilhou um anúncio quer conferir agora: vai direto, sem passar pela abertura.
    const { pathname, search } = window.location;
    if (pathname === ROTA_CONFERIR_LOJA && search) {
      guardarCompartilhado(search);
      return true;
    }
    return false;
  });
  // Lido a cada render, não só ao montar: com `cacheComponents`, o Next guarda escondido o layout de quem
  // caiu numa tela antes da abertura e o mostra de novo depois dela. Lendo só ao montar, a pessoa voltava
  // para "/" logo depois de "Abrir minha caixa" (teste de uso de 04/12/2026).
  const liberado = compartilhado || aberturaVista();

  useEffect(() => {
    if (!liberado) router.replace("/");
  }, [liberado, router]);

  return liberado ? children : null;
}
