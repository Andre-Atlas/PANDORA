/**
 * PIN do app neste aparelho (persona 06, celular dividido com os filhos).
 *
 * É uma trava de tela, não uma segunda senha: vale só neste navegador, e quem esquece entra de novo com
 * e-mail e senha. O PIN não é guardado, só um resumo dele com sal (PBKDF2).
 */
export const CHAVE_PIN = "pandora-pin";
export const TENTATIVAS = 5;
/** Tempo fora da tela que pede o PIN de novo. Dá para abrir a câmera ou um arquivo sem perder o lugar. */
export const SEGUNDOS_FORA = 60;
export const EVENTO_TRANCAR = "pandora-trancar";
const REPETICOES = 200_000;

interface PinGuardado {
  dono: string;
  sal: string;
  resumo: string;
  erros: number;
}

export const pinValido = (pin: string) => /^\d{4,6}$/.test(pin);

function ler(): PinGuardado | null {
  try {
    const bruto = localStorage.getItem(CHAVE_PIN);
    if (!bruto) return null;
    const guardado = JSON.parse(bruto) as Partial<PinGuardado>;
    return guardado.sal && guardado.resumo ? (guardado as PinGuardado) : null;
  } catch {
    return null;
  }
}

const gravar = (pin: PinGuardado) => localStorage.setItem(CHAVE_PIN, JSON.stringify(pin));

export const temPin = () => ler() !== null;

const paraTexto = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));
const paraBytes = (texto: string) => Uint8Array.from(atob(texto), (c) => c.charCodeAt(0));

async function resumir(pin: string, sal: Uint8Array<ArrayBuffer>): Promise<string> {
  const chave = await crypto.subtle.importKey("raw", new TextEncoder().encode(pin), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt: sal, iterations: REPETICOES },
    chave,
    256,
  );
  return paraTexto(new Uint8Array(bits));
}

/** Só em conexão segura (https ou localhost) o navegador oferece a criptografia. */
export const podeTerPin = () => typeof crypto !== "undefined" && Boolean(crypto.subtle);

export async function criarPin(pin: string, email: string): Promise<void> {
  const sal = crypto.getRandomValues(new Uint8Array(16));
  gravar({ dono: email.trim().toLowerCase(), sal: paraTexto(sal), resumo: await resumir(pin, sal), erros: 0 });
}

export type Conferencia =
  | { resultado: "ok" }
  | { resultado: "bloqueado" }
  | { resultado: "errado"; restam: number };

/** Na quinta vez errada o resultado é `bloqueado`: quem chamou encerra a sessão. */
export async function conferirPin(pin: string): Promise<Conferencia> {
  const guardado = ler();
  if (!guardado) return { resultado: "ok" };
  // O erro é contado antes da conta demorada: recarregar a página no meio não devolve a tentativa.
  const erros = guardado.erros + 1;
  gravar({ ...guardado, erros });
  if ((await resumir(pin, paraBytes(guardado.sal))) === guardado.resumo) {
    gravar({ ...guardado, erros: 0 });
    return { resultado: "ok" };
  }
  return erros >= TENTATIVAS ? { resultado: "bloqueado" } : { resultado: "errado", restam: TENTATIVAS - erros };
}

export function removerPin(): void {
  try {
    localStorage.removeItem(CHAVE_PIN);
  } catch {
    // Nada guardado.
  }
}

/** Quem entra com outra conta não herda o PIN da anterior. */
export function esquecerPinDeOutraConta(email: string): void {
  const guardado = ler();
  if (guardado && guardado.dono !== email.trim().toLowerCase()) removerPin();
}

/** Recarrega na tela de entrada: nada do que estava aberto fica na memória. */
export const navegador = {
  irParaEntrar: () => window.location.replace("/entrar"),
};
