import { render, screen, waitFor } from "@testing-library/react";
import { StrictMode, type ReactNode } from "react";
import { expect } from "vitest";
import { CriseProvider } from "@/components/crise/CriseProvider";
import { TemaProvider } from "@/components/TemaProvider";
import { PandoraProvider } from "@/lib/pandora/PandoraProvider";

/** Monta uma tela com o bundle real do design system e os provedores do app. */
export async function renderizar(tela: ReactNode) {
  // StrictMode como no `next dev`: monta, desmonta e monta de novo, o que expõe efeitos mal limpos
  render(
    <StrictMode>
      <TemaProvider>
        <PandoraProvider>
          <CriseProvider>{tela}</CriseProvider>
        </PandoraProvider>
      </TemaProvider>
    </StrictMode>,
  );
  // Espera o bundle: enquanto carrega, "Carregando o PANDORA" também tem role="status".
  await waitFor(() => expect(screen.queryByText("Carregando o PANDORA")).not.toBeInTheDocument());
}
