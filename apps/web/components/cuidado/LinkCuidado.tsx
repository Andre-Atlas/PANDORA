"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ROTA_CUIDADO } from "@/lib/navegacao";
import { usePandora } from "@/lib/pandora/PandoraProvider";

export function LinkCuidado() {
  const { LinkCartao } = usePandora();
  const router = useRouter();

  useEffect(() => {
    router.prefetch(ROTA_CUIDADO);
  }, [router]);

  return (
    <LinkCartao
      icone="coracao"
      titulo="Cuidar de alguém"
      descricao="Somar o custo do cuidado, mostrar o essencial a quem cuida de você e ver a conta de quem você cuida"
      onClick={() => router.push(ROTA_CUIDADO)}
    />
  );
}
