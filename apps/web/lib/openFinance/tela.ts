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
  aoFalhar: () => void;
}

export async function abrirTelaDoBanco({ token, itemId, aoConectar, aoFalhar }: AberturaDaTela): Promise<void> {
  const { PluggyConnect } = await import("pluggy-connect-sdk");
  const tela = new PluggyConnect({
    connectToken: token,
    updateItem: itemId,
    includeSandbox: true,
    language: "pt",
    theme: document.documentElement.dataset.theme === "dark" ? "dark" : "light",
    onSuccess: ({ item }) => aoConectar(item.id),
    onError: () => aoFalhar(),
  });
  await tela.init();
}
