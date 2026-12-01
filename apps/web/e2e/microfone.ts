import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";

/**
 * Troca só o aparelho: `getUserMedia` passa a devolver o som de um arquivo de
 * voz sintética do repositório. A gravação (`MediaRecorder`), o envio e a
 * transcrição são os de verdade. O microfone falso do Chromium
 * (`--use-fake-device-for-media-stream`) não respondia no navegador sem janela
 * do macOS usado na homologação.
 */
export async function microfoneDeArquivo(page: Page, caminho: string) {
  await page.addInitScript((base64) => {
    navigator.mediaDevices.getUserMedia = async () => {
      const contexto = new AudioContext();
      const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
      const fonte = contexto.createBufferSource();
      fonte.buffer = await contexto.decodeAudioData(bytes.buffer);
      const destino = contexto.createMediaStreamDestination();
      fonte.connect(destino);
      await contexto.resume();
      // Uma folga para a gravação começar antes da fala.
      fonte.start(contexto.currentTime + 0.3);
      return destino.stream;
    };
  }, readFileSync(caminho).toString("base64"));
}
