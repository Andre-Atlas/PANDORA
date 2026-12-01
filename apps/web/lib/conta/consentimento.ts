import { atualizarPerfil, listarConsentimentos, registrarConsentimento } from "@/lib/api/cliente";
import { consentimentoPendente, limparConsentimentoPendente, retirarRespostas } from "./sessao";
import type { PerfilEntrada } from "@/lib/api/tipos";

export type Destino = "inicio" | "perguntas";

/**
 * Grava no perfil o que a pessoa respondeu na abertura. São respostas
 * opcionais: se falhar, ela segue e pode informar em "Minha conta".
 */
export async function guardarNoPerfil(respostas: PerfilEntrada | null): Promise<void> {
  if (!respostas || Object.keys(respostas).length === 0) return;
  try {
    await atualizarPerfil(respostas);
  } catch {
    // Opcional: não bloqueia a entrada.
  }
}

/**
 * Depois do login, decide para onde a pessoa vai.
 *
 * - Já tem consentimento ativo na API: Início.
 * - Aceitou "O combinado" nas perguntas antes de entrar: registra o aceite e vai ao Início.
 * - Nenhum dos dois: volta às perguntas, que pedem o aceite (a LGPD exige que ela marque).
 */
export async function destinoDepoisDeEntrar(): Promise<Destino> {
  const consentimentos = await listarConsentimentos();
  const ativo = consentimentos.some((c) => c.ativo);
  if (!ativo && !consentimentoPendente()) return "perguntas";
  if (!ativo) await registrarConsentimento();
  limparConsentimentoPendente();
  await guardarNoPerfil(retirarRespostas());
  return "inicio";
}
