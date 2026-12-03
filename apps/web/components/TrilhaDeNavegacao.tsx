"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { infoDaRota } from "@/lib/navegacao";

/**
 * Barra superior de contexto (breadcrumb) para subpáginas do app:
 * mostra onde a pessoa está e oferece retorno direto para a seção pai.
 */
export function TrilhaDeNavegacao() {
  const caminho = usePathname();
  const info = infoDaRota(caminho);

  if (!info?.pai) return null;
  const { pai } = info;

  return (
    <nav aria-label="Caminho da página" className="app-trilha-nav">
      <ol className="app-trilha-caminho">
        <li>
          <Link href={pai.rota} className="app-trilha-link">
            {pai.titulo}
          </Link>
        </li>
        <li aria-hidden="true" className="app-trilha-sep">
          /
        </li>
        <li aria-current="page" className="app-trilha-atual">
          {info.titulo}
        </li>
      </ol>
    </nav>
  );
}
