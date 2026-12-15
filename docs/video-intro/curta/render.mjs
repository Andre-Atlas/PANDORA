// Gera os quadros do vídeo curto de abertura a partir da cena do design system.
// Uso (na raiz do repositório, depois de `npm ci`):
//   node docs/video-intro/curta/render.mjs [pasta-de-saida] [fps] [duracao-s]
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const aqui = path.dirname(fileURLToPath(import.meta.url));
const raiz = path.resolve(aqui, "../../..");
const { chromium } = createRequire(path.join(raiz, "apps/web/package.json"))("playwright");

const [, , saida = path.join(aqui, "quadros"), fps = "30", dur = "7.0"] = process.argv;
const cena = fs.readFileSync(path.join(raiz, "frontend/design-system/assets/Cena/pandora-cena.svg"), "utf8");

const navegador = await chromium.launch();
const pagina = await navegador.newPage({ viewport: { width: 1080, height: 1080 } });
await pagina.goto(pathToFileURL(path.join(aqui, "cena.html")).href);
await pagina.evaluate(async (svg) => {
  montar(svg);
  await document.fonts.load('700 40px "Cinzel Decorative"');
  await document.fonts.ready;
}, cena);

fs.mkdirSync(saida, { recursive: true });
const total = Math.round(Number(dur) * Number(fps));
for (let i = 0; i < total; i++) {
  await pagina.evaluate((t) => quadro(t), i / Number(fps));
  await pagina.screenshot({ path: path.join(saida, `q${String(i).padStart(4, "0")}.png`) });
}
await navegador.close();
console.log(`${total} quadros em ${saida}`);
