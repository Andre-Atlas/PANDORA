/** Maior lado da imagem enviada: é o que a leitura usa, e menos que isso poupa o plano de dados. */
export const LADO_MAXIMO = 1800;
const QUALIDADE = 0.8;

export const eImagem = (arquivo: File) => arquivo.type.startsWith("image/");

/**
 * Reduz um print ou foto antes do envio. Se o navegador não souber abrir a imagem, ou se a cópia
 * reduzida ficar maior, vai o arquivo original.
 */
export async function comprimirImagem(arquivo: File): Promise<File> {
  if (!eImagem(arquivo) || typeof createImageBitmap !== "function") return arquivo;
  try {
    // Foto de celular vem deitada com a rotação anotada: a cópia já sai de pé.
    const imagem = await createImageBitmap(arquivo, { imageOrientation: "from-image" });
    const escala = Math.min(1, LADO_MAXIMO / Math.max(imagem.width, imagem.height));
    const tela = document.createElement("canvas");
    tela.width = Math.round(imagem.width * escala);
    tela.height = Math.round(imagem.height * escala);
    const pincel = tela.getContext("2d");
    if (!pincel) return arquivo;
    // Fundo branco: JPEG não tem transparência.
    pincel.fillStyle = "#fff";
    pincel.fillRect(0, 0, tela.width, tela.height);
    pincel.drawImage(imagem, 0, 0, tela.width, tela.height);
    imagem.close();
    const copia = await new Promise<Blob | null>((pronto) => tela.toBlob(pronto, "image/jpeg", QUALIDADE));
    if (!copia || copia.size >= arquivo.size) return arquivo;
    return new File([copia], arquivo.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch {
    return arquivo;
  }
}
