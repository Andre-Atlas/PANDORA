/**
 * As respostas de cada questão ficam neste navegador, como o progresso: dá para rever a lição depois,
 * com a alternativa escolhida e as explicações. Os índices são os da API (antes de embaralhar).
 */
export const CHAVE_RESPOSTAS = "pandora-trilha-respostas";

export interface RespostaGuardada {
  opcao: number;
  em: string;
}

type Guardadas = Record<string, Record<string, RespostaGuardada>>;

/** A lição fixa usa o próprio id; a de um ciclo do "Aprender mais", `ciclo/lição`. */
export const chaveDaLicao = (licaoId: string, cicloId?: string | null) => (cicloId ? `${cicloId}/${licaoId}` : licaoId);

function lerTudo(): Guardadas {
  try {
    const valor: unknown = JSON.parse(localStorage.getItem(CHAVE_RESPOSTAS) ?? "{}");
    return valor && typeof valor === "object" && !Array.isArray(valor) ? (valor as Guardadas) : {};
  } catch {
    return {};
  }
}

/** `{índice da pergunta: índice da opção}` da última vez que a pessoa respondeu. */
export function lerRespostas(chave: string): Record<number, number> {
  const daLicao = lerTudo()[chave] ?? {};
  const saida: Record<number, number> = {};
  for (const [pergunta, r] of Object.entries(daLicao)) {
    if (r && Number.isInteger(r.opcao)) saida[Number(pergunta)] = r.opcao;
  }
  return saida;
}

export function guardarResposta(chave: string, pergunta: number, opcao: number, agora: Date = new Date()): void {
  try {
    const tudo = lerTudo();
    tudo[chave] = { ...tudo[chave], [pergunta]: { opcao, em: agora.toISOString() } };
    localStorage.setItem(CHAVE_RESPOSTAS, JSON.stringify(tudo));
  } catch {
    // Sem armazenamento: a resposta vale até recarregar a página.
  }
}

/** Lições com pelo menos uma resposta guardada. */
export function licoesRespondidas(): string[] {
  return Object.entries(lerTudo())
    .filter(([, respostas]) => respostas && Object.keys(respostas).length > 0)
    .map(([chave]) => chave);
}

/** Uma ordem nova para as alternativas (Fisher–Yates). `aleatorio` entra nos testes. */
export function embaralhar(n: number, aleatorio: () => number = Math.random): number[] {
  const ordem = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(aleatorio() * (i + 1));
    [ordem[i], ordem[j]] = [ordem[j], ordem[i]];
  }
  return ordem;
}
