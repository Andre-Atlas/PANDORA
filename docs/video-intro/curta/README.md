# Vídeo curto de abertura

O vídeo dura 7 s e é quadrado (1080×1080). Ele toca uma vez por sessão antes da Abertura do app (`apps/web/components/intro/IntroPandora.tsx`).

## O que ele conta

A cena é a mesma ilustração da Abertura (`frontend/design-system/assets/Cena/pandora-cena.svg`). Ela é animada por camadas:

1. **0–1 s.** No escuro, só uma brasa acende onde está a caixa.
2. **1–3,5 s.** A luz que sai da caixa revela a cena. A câmera começa colada na caixa e vai abrindo. A fumaça (os males) brota.
3. **3–4,5 s.** Os males se espalham e somem. Legenda: "Da caixa saíram os males."
4. **4–6,5 s.** Fica uma luz dourada sobre a caixa: Elpis, a esperança. Legenda: "No fundo, ficou a esperança."
5. **6,5–7 s.** A tela escurece e a Abertura entra com o mesmo tema ("Ainda há esperança…").

## Como regerar

```bash
npm ci
node docs/video-intro/curta/render.mjs /tmp/quadros 30 7.0
ffmpeg -framerate 30 -i /tmp/quadros/q%04d.png -c:v libvpx-vp9 -crf 40 -b:v 0 -row-mt 1 -pix_fmt yuv420p -an apps/web/public/intro/pandora-intro.webm
ffmpeg -framerate 30 -i /tmp/quadros/q%04d.png -c:v libx264 -crf 26 -preset slow -pix_fmt yuv420p -movflags +faststart -an apps/web/public/intro/pandora-intro.mp4
```

O tempo de cada etapa está na função `quadro(t)` de `cena.html`. O WebM tem cerca de 0,9 MB e o MP4, que fica de reserva para o Safari antigo, cerca de 1,1 MB.
