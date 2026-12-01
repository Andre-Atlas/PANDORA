import type { MetadataRoute } from "next";
import { ROTA_CONFERIR_LOJA } from "@/lib/navegacao";
import { corDoToken } from "@/lib/tokens";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "PANDORA",
    short_name: "PANDORA",
    description: "Copiloto financeiro com IA. Entenda suas dívidas e recupere o controle do seu dinheiro.",
    lang: "pt-BR",
    dir: "ltr",
    start_url: "/",
    scope: "/",
    // "Compartilhar → PANDORA" num anúncio abre a conferência de loja (app instalado, no Android).
    share_target: { action: ROTA_CONFERIR_LOJA, method: "get", params: { title: "titulo", text: "texto", url: "link" } },
    display: "standalone",
    orientation: "portrait",
    // O manifesto não lê variáveis CSS, então as cores vêm de tokens.json.
    background_color: corDoToken("superficie", "light"),
    theme_color: corDoToken("laranja-vaso"),
    icons: [
      { src: "/icons/icone-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icone-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icone-mascaravel-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
