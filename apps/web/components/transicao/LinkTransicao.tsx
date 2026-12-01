"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ROTA_TRANSICAO } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function LinkTransicao() {
  const { LinkCartao } = usePandora();
  const router = useRouter();

  useEffect(() => {
    router.prefetch(ROTA_TRANSICAO);
  }, [router]);

  return (
    <LinkCartao
      icone="documento"
      titulo="Saí do emprego"
      descricao="Conferir a rescisão, ver quanto o dinheiro dura e comparar decisões"
      onClick={() => router.push(ROTA_TRANSICAO)}
    />
  );
}
