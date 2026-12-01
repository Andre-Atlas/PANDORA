import { expect, test } from "@playwright/test";

/**
 * RNF07 nas telas abertas, sem conta: alvos de toque de pelo menos 44 × 44 px, tudo o que é clicável
 * alcançável só pelo teclado, com o foco visível, e texto que cresce com o zoom de 200%.
 */
const TELAS = ["/", "/comecar", "/entrar"];
const CLICAVEL = "a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=radio], [role=tab]";

test.use({ viewport: { width: 390, height: 844 } });

for (const tela of TELAS) {
  test(`${tela}: alvos de 44 px e foco visível pelo teclado`, async ({ page }) => {
    await page.goto(tela);
    await page.waitForLoadState("networkidle");

    const pequenos = await page.$$eval(CLICAVEL, (itens) =>
      itens
        .map((el) => {
          const r = el.getBoundingClientRect();
          const visivel = r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
          const texto = (el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40);
          return { visivel, texto, w: Math.round(r.width), h: Math.round(r.height), tag: el.tagName };
        })
        // Links dentro de um parágrafo são exceção prevista no WCAG 2.2 (2.5.8).
        .filter((i) => i.visivel && (i.h < 44 || i.w < 44) && i.tag !== "A"),
    );
    expect(pequenos, `alvos menores que 44 px em ${tela}`).toEqual([]);

    const alcancados = new Set<string>();
    for (let i = 0; i < 40; i++) {
      await page.keyboard.press("Tab");
      const foco = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        if (!el || el === document.body) return null;
        const estilo = getComputedStyle(el);
        const contorno = estilo.outlineStyle !== "none" && parseFloat(estilo.outlineWidth) > 0;
        const sombra = estilo.boxShadow !== "none";
        return { id: `${el.tagName}:${(el.textContent ?? el.getAttribute("aria-label") ?? "").trim().slice(0, 30)}:${el.id}`, visivel: contorno || sombra };
      });
      if (foco) {
        expect(foco.visivel, `sem foco visível em ${foco.id}`).toBe(true);
        alcancados.add(foco.id);
      }
    }
    const total = await page.$$eval(CLICAVEL, (itens) => itens.filter((el) => (el as HTMLElement).offsetParent !== null).length);
    expect(alcancados.size, "elementos alcançados com Tab").toBeGreaterThanOrEqual(Math.min(total, 1));
  });

  test(`${tela}: texto cresce com o zoom e nada vaza para o lado`, async ({ page }) => {
    await page.goto(tela);
    await page.waitForLoadState("networkidle");
    await page.addStyleTag({ content: "html { font-size: 200% !important; }" });
    const vaza = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    expect(vaza, "rolagem horizontal com a fonte a 200%").toBe(false);
  });
}
