/**
 * A intro animada aparece só na primeira visita da sessão.
 * Espelha o padrão de `apps/web/lib/abertura/portao.ts`: quando o
 * armazenamento está indisponível (modo privado restrito), retorna `true`
 * para não prender a pessoa na entrada.
 */
export const CHAVE_INTRO = "pandora-intro-vista";

export function introVista(): boolean {
  try {
    return sessionStorage.getItem(CHAVE_INTRO) === "1";
  } catch {
    return true;
  }
}

export function marcarIntroVista(): void {
  try {
    sessionStorage.setItem(CHAVE_INTRO, "1");
  } catch {
    // Sem armazenamento: introVista() já libera a abertura.
  }
}

export function prefereMovimentoReduzido(): boolean {
  try {
    return (
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  } catch {
    return false;
  }
}

/** "Economizar dados" ligado no navegador: a intro não baixa o vídeo. */
export function economizaDados(): boolean {
  try {
    const conexao = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    return Boolean(conexao?.saveData);
  } catch {
    return false;
  }
}
