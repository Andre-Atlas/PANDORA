/**
 * Abre o Pluggy Connect, a tela do agregador onde a pessoa escolhe o banco e
 * autoriza a leitura. A senha do banco é digitada lá: o PANDORA recebe só o
 * identificador da conexão.
 *
 * O SDK usa `window` ao ser carregado, então só entra no navegador, no toque.
 */
export interface AberturaDaTela {
  /** Chave de uso único criada pela API (`POST /open-finance/token`). */
  token: string;
  /** Para atualizar uma conexão que já existe. */
  itemId?: string;
  aoConectar: (itemId: string) => void;
  /** Recebe o que a pessoa pode fazer a respeito (já em português). */
  aoFalhar: (mensagem: string) => void;
  /** A pessoa fechou a tela sem terminar. */
  aoFechar?: () => void;
}

export const MENSAGEM_PADRAO_DA_FALHA = "A conexão com o banco não terminou. Tente de novo.";

/**
 * O que dizer quando a tela do agregador devolve um erro. O texto dele vem em inglês e sem contexto
 * ("An unexpected error occurred"), então só reconhecemos os casos que a pessoa consegue resolver.
 */
export function mensagemDaFalha(erro: { message?: string } | undefined): string {
  const texto = (erro?.message ?? "").toLowerCase();
  if (/pop-?up|blocked/.test(texto)) {
    return "O navegador bloqueou a janela do banco. Libere os pop-ups deste site e tente de novo.";
  }
  if (/already_exists|already exists/.test(texto)) {
    return "Esta conta já tem uma conexão no agregador. Apague a conexão antiga no painel da Pluggy e tente de novo.";
  }
  if (/consent|authoriz|expired|expir/.test(texto)) {
    return "A autorização com o banco venceu. Toque em Conectar um banco para autorizar de novo.";
  }
  if (/credential|password|invalid_credentials|login/.test(texto)) {
    return "O banco não aceitou o acesso. Confira os dados na tela do banco e tente de novo.";
  }
  return MENSAGEM_PADRAO_DA_FALHA;
}

export async function abrirTelaDoBanco({
  token,
  itemId,
  aoConectar,
  aoFalhar,
  aoFechar,
}: AberturaDaTela): Promise<void> {
  const { PluggyConnect } = await import("pluggy-connect-sdk");
  const tela = new PluggyConnect({
    connectToken: token,
    updateItem: itemId,
    includeSandbox: true,
    language: "pt",
    theme: document.documentElement.dataset.theme === "dark" ? "dark" : "light",
    onSuccess: ({ item }) => aoConectar(item.id),
    onError: (erro) => {
      // Fica no console para quem for investigar: o motivo e a situação da conexão, nunca dado da pessoa.
      console.warn("Pluggy Connect recusou a conexão:", erro.message, erro.data?.item?.status ?? "");
      aoFalhar(mensagemDaFalha(erro));
    },
    onClose: () => aoFechar?.(),
  });
  await tela.init();
}
