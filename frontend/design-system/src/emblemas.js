// Emblemas dos brasões em figura negra, numa caixa de 240×240 com o disco interno de raio 88.
// cheio: silhueta. traco: linha grossa da figura. inciso: linha fina riscada em laranja.
const n = v => +v.toFixed(1);
function folha(x, y, ang, comp, larg) {
  const r = ang * Math.PI / 180, dx = Math.cos(r), dy = Math.sin(r), px = -dy, py = dx;
  const p = (a, b) => `${n(x + dx * a + px * b)} ${n(y + dy * a + py * b)}`;
  return { d: `M${p(0, 0)}C${p(comp * .3, larg)} ${p(comp * .75, larg)} ${p(comp, 0)}C${p(comp * .75, -larg)} ${p(comp * .3, -larg)} ${p(0, 0)}Z`, nervura: `M${p(4, 0)}L${p(comp - 6, 0)}` };
}
function oliveira() {
  const bez = t => { const a = [58, 186], b = [104, 170], c = [186, 60], u = 1 - t; return [u * u * a[0] + 2 * u * t * b[0] + t * t * c[0], u * u * a[1] + 2 * u * t * b[1] + t * t * c[1]]; };
  let cheio = '', inciso = '';
  [.12, .26, .4, .54, .68, .82].forEach((t, i) => {
    const [x, y] = bez(t), [x2, y2] = bez(t + .02), ang = Math.atan2(y2 - y, x2 - x) * 180 / Math.PI;
    for (const lado of [-1, 1]) {
      const f = folha(x, y, ang + lado * 42, 42 - i * 2.5, 10); cheio += f.d; inciso += f.nervura;
    }
  });
  const fim = folha(186, 60, -52, 26, 7); cheio += fim.d;
  return [{ tipo: 'traco', d: 'M58 186Q104 170 186 60', largura: 7 }, { tipo: 'cheio', d: cheio }, { tipo: 'inciso', d: inciso }];
}
function espiral() {
  // Crista da onda: a espiral fecha à direita e o rabo desce em curva até a base.
  const cx = 126, cy = 104, r0 = 7, rf = 52, voltas = 2.1, passos = 110;
  const ponto = t => { const a = -Math.PI / 2 + t * voltas * 2 * Math.PI, r = r0 + t * (rf - r0); return [cx + Math.cos(a) * r, cy + Math.sin(a) * r, a]; };
  let d = '';
  for (let i = 0; i <= passos; i++) { const [x, y] = ponto(i / passos); d += (i ? 'L' : 'M') + n(x) + ' ' + n(y); }
  const [xf, yf, af] = ponto(1), tx = -Math.sin(af), ty = Math.cos(af);
  d += `C${n(xf + tx * 34)} ${n(yf + ty * 34)} 124 184 52 180`;
  return [{ tipo: 'traco', d, largura: 11 }, { tipo: 'traco', d: 'M70 196H176', largura: 6 }];
}
const circulo = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`;
// Três espigas amarradas: o trigo de Deméter.
function trigo() {
  let graos = '';
  for (const [x, y, ang] of [[120, 70, -90], [83, 86, -116], [157, 86, -64]]) {
    const r = ang * Math.PI / 180, dx = Math.cos(r), dy = Math.sin(r);
    for (const recuo of [34, 17, 0]) {
      for (const lado of [-1, 1]) graos += folha(x - dx * recuo, y - dy * recuo, ang + lado * 40, 25, 8).d;
    }
    graos += folha(x, y, ang, 24, 7).d;
  }
  return [
    { tipo: 'traco', d: 'M114 190C114 150 104 114 83 86M120 192V72M126 190C126 150 136 114 157 86', largura: 6 },
    { tipo: 'cheio', d: graos },
    { tipo: 'cheio', d: 'M96 156H144V172H96Z' },
    { tipo: 'inciso', d: 'M100 164H140' }
  ];
}
// Máscara do teatro grego: a casca do rosto com olhos e boca vazados, cachos na testa e as fitas de amarrar.
// claro: recorte na cor do disco, para a face da máscara e os detalhes dentro da figura.
const espelho = d => d.replace(/(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)/g, (_, x, y) => `${n(240 - x)} ${y}`);
const par = d => d + espelho(d); // só para caminhos com coordenadas absolutas
const FACE = 'M70 92C70 66 92 56 120 56C148 56 170 66 170 92C171 118 167 138 159 156C149 178 137 192 120 192C103 192 91 178 81 156C73 138 69 118 70 92Z';
const FITAS = par('M74 114C56 118 70 136 56 146C48 153 52 164 60 166');
function mascara({ sobrancelhas, olhos, boca, sulcos, lagrimas }) {
  const cachos = [[76, 82], [83, 65], [99, 54], [120, 50], [141, 54], [157, 65], [164, 82]];
  const testa = 'M72 90C74 62 94 50 120 50C146 50 166 62 168 90C158 78 148 76 140 80C134 72 126 72 120 78C114 72 106 72 100 80C92 76 82 78 72 90Z';
  const voltas = cachos.map(([x, y]) => {
    const s = x < 120 ? 1 : -1;
    return `M${x - s * 6} ${y + 2}C${x - s * 7} ${y - 7} ${x + s * 7} ${y - 8} ${x + s * 6} ${y + 1}C${x + s * 5} ${y + 6} ${x - s} ${y + 5} ${x} ${y}`;
  }).join('');
  const partes = [
    { tipo: 'traco', d: FITAS, largura: 6 },
    { tipo: 'claro', d: FACE },
    { tipo: 'traco', d: FACE, largura: 6 },
    // Separados: num caminho só, a franja e os cachos se anulariam onde se cruzam.
    { tipo: 'cheio', d: testa },
    { tipo: 'cheio', d: cachos.map(([x, y]) => circulo(x, y, 12.5)).join('') },
    { tipo: 'inciso', d: voltas },
    { tipo: 'traco', d: sobrancelhas, largura: 5.5 },
    { tipo: 'cheio', d: olhos },
    // O nariz, com as narinas.
    { tipo: 'traco', d: 'M116 108L113 128C107 131 108 139 115 138Q120 143 125 138C132 139 133 131 127 128', largura: 3.5 },
    { tipo: 'cheio', d: boca }
  ];
  if (sulcos) partes.push({ tipo: 'traco', d: sulcos, largura: 3 });
  if (lagrimas) partes.push({ tipo: 'cheio', d: lagrimas });
  return partes;
}
const MASCARAS = {
  // A tragédia: testa franzida, boca caída e lágrimas.
  'mascara-1': mascara({
    sobrancelhas: par('M81 108C92 106 104 99 113 88'),
    olhos: par('M85 120C85 108 98 101 112 103C112 115 98 123 85 120Z'),
    boca: 'M97 176C93 160 104 148 120 148C136 148 147 160 143 176C136 167 128 164 120 164C112 164 104 167 97 176Z',
    sulcos: 'M112 92Q120 87 128 92' + par('M105 135C97 140 93 147 92 154'),
    lagrimas: par('M90 124C88 129 83 134 85 139C87 144 95 143 95 138C95 133 92 128 90 124Z')
  }),
  'mascara-2': mascara({
    sobrancelhas: par('M82 101C93 101 104 97 113 91'),
    olhos: par('M86 115C90 105 101 102 112 106C108 116 95 119 86 115Z'),
    boca: 'M99 171C103 156 111 151 120 151C129 151 137 156 141 171C134 164 127 162 120 162C113 162 106 164 99 171Z',
    sulcos: par('M105 136C98 141 95 147 94 153')
  }),
  'mascara-3': mascara({
    sobrancelhas: par('M83 96C92 92 103 92 112 96'),
    olhos: par('M86 110C92 101 106 101 112 110C106 118 92 118 86 110Z'),
    boca: 'M101 159C108 151 132 151 139 159C133 170 107 170 101 159Z'
  }),
  'mascara-4': mascara({
    sobrancelhas: par('M82 99C88 87 104 85 113 93'),
    olhos: par('M85 113C88 100 108 98 113 110C105 111 93 113 85 113Z'),
    boca: 'M94 149C103 157 111 159 120 159C129 159 137 157 146 149C143 166 133 176 120 176C107 176 97 166 94 149Z',
    sulcos: par('M104 134C97 137 92 141 89 146')
  }),
  // A comédia: sobrancelhas altas, olhos apertados de rir e a boca escancarada.
  'mascara-5': mascara({
    sobrancelhas: par('M81 100C85 85 105 82 114 93'),
    olhos: par('M84 115C86 96 112 96 115 113C106 104 93 105 84 115Z'),
    boca: 'M85 137C97 149 108 151 120 151C132 151 143 149 155 137C156 164 140 181 120 181C100 181 84 164 85 137Z',
    sulcos: par('M105 131C95 126 83 127 78 138')
  })
};
module.exports = {
  trigo: trigo(),
  // Gota d'água e o raio de Zeus: água e luz.
  raio: [
    { tipo: 'cheio', d: 'M88 66C88 66 54 115 54 142C54 163 69 178 88 178C107 178 122 163 122 142C122 115 88 66 88 66Z' },
    { tipo: 'cheio', d: 'M162 54L130 124H150L132 188L188 104H164L182 54Z' },
    { tipo: 'inciso', d: 'M68 142C68 156 75 164 85 166' }
  ],
  // Trípode com a chama.
  tripe: [
    { tipo: 'cheio', d: 'M62 118H178V129H62ZM70 129H170C166 154 146 166 120 166C94 166 74 154 70 129Z' },
    { tipo: 'traco', d: 'M86 154L74 192M120 164V192M154 154L166 192', largura: 10 },
    { tipo: 'cheio', d: 'M122 48C132 68 156 80 150 100C146 112 134 114 120 114C106 114 92 110 90 97C88 83 101 78 100 64C110 70 111 79 115 83C124 72 126 60 122 48ZM120 80C129 90 134 98 129 104C125 109 115 109 111 104C107 97 116 91 120 80Z', regra: 'evenodd' },
    { tipo: 'inciso', d: 'M82 140Q120 156 158 140' }
  ],
  // A coruja de Atena: estudo.
  coruja: [
    { tipo: 'cheio', d: 'M76 54L101 70C113 65 127 65 139 70L164 54C170 74 172 92 166 108C176 128 171 158 150 174C132 186 108 186 90 174C69 158 64 128 74 108C68 92 70 74 76 54Z' + circulo(99, 104, 19) + circulo(141, 104, 19) + 'M111 122H129L120 140Z', regra: 'evenodd' },
    { tipo: 'cheio', d: circulo(99, 104, 8) + circulo(141, 104, 8) },
    { tipo: 'traco', d: 'M104 178V192M136 178V192M76 194H164', largura: 7 },
    { tipo: 'inciso', d: 'M96 150Q104 160 112 150Q120 160 128 150Q136 160 144 150M108 163Q114 171 120 163Q126 171 132 163' }
  ],
  // Roda de carro de quatro raios: transporte.
  roda: [
    { tipo: 'cheio', d: circulo(120, 120, 72) + circulo(120, 120, 52), regra: 'evenodd' },
    { tipo: 'cheio', d: 'M112 62H128V178H112Z' },
    { tipo: 'cheio', d: 'M62 112H178V128H62Z' },
    { tipo: 'cheio', d: circulo(120, 120, 22) },
    { tipo: 'inciso', d: circulo(120, 120, 62) + circulo(120, 120, 9) }
  ],
  // Casa de frontão: moradia.
  casa: [
    { tipo: 'cheio', d: 'M120 52L192 110H48Z' + circulo(120, 51, 8) },
    { tipo: 'cheio', d: 'M64 116H176V186H64ZM104 186V150C104 130 136 130 136 150V186ZM74 130H92V148H74ZM148 130H166V148H148Z', regra: 'evenodd' },
    { tipo: 'inciso', d: 'M120 70L166 102H74Z' }
  ],
  // Bastão de Asclépio: saúde.
  asclepio: [
    { tipo: 'traco', d: 'M120 58V188', largura: 12 },
    { tipo: 'cheio', d: circulo(120, 54, 11) },
    { tipo: 'traco', d: 'M150 76C138 66 90 70 90 92C90 112 150 104 150 126C150 148 92 138 92 160C92 174 108 178 140 172', largura: 10 },
    { tipo: 'cheio', d: 'M140 68C150 56 176 62 178 76C174 88 154 88 142 82Z' + circulo(162, 72, 3.5), regra: 'evenodd' }
  ],
  // Cesto (kálathos): as outras contas.
  cesto: [
    { tipo: 'traco', d: 'M84 94C84 42 156 42 156 94', largura: 10 },
    { tipo: 'cheio', d: 'M52 92H188V108H52ZM60 108H180L164 180C146 192 94 192 76 180Z' },
    { tipo: 'inciso', d: 'M52 108H188M68 130H172M74 154H166M88 112L98 130L86 154L96 176M120 112L130 130L118 154L128 178M152 112L162 130L150 154L156 174' }
  ],
  ...MASCARAS,
  templo: [
    { tipo: 'cheio', d: 'M120 58L190 98H50ZM58 103H182V113H58ZM62 118H82V158H62ZM94 118H114V158H94ZM126 118H146V158H126ZM158 118H178V158H158ZM52 162H188V172H52ZM44 176H196V188H44Z' },
    { tipo: 'inciso', d: 'M66 124V154M72 124V154M78 124V154M98 124V154M104 124V154M110 124V154M130 124V154M136 124V154M142 124V154M162 124V154M168 124V154M174 124V154M120 76A8 8 0 1 0 120.1 76' }
  ],
  balanca: [
    { tipo: 'cheio', d: 'M116 62H124V168H116ZM120 44A10 10 0 1 1 120 64 10 10 0 1 1 120 44ZM96 180Q120 160 144 180ZM84 182H156V192H84ZM46 136H94Q90 160 70 160 50 160 46 136ZM146 136H194Q190 160 170 160 150 160 146 136Z' },
    { tipo: 'traco', d: 'M66 78Q120 62 174 78', largura: 8 },
    { tipo: 'traco', d: 'M70 78L48 136M70 78L92 136M170 78L148 136M170 78L192 136', largura: 3 },
    { tipo: 'inciso', d: 'M56 144Q70 150 84 144M156 144Q170 150 184 144' }
  ],
  espiral: espiral(),
  oliveira: oliveira(),
  elmo: [
    { tipo: 'cheio', d: 'M78 128C74 78 112 56 142 58 172 60 190 88 188 122L184 170C176 182 164 186 152 186L152 152 138 140 122 142 122 184C104 182 90 172 82 154ZM140 112C150 106 170 108 178 118L176 128C166 122 152 124 142 128Z', regra: 'evenodd' },
    { tipo: 'cheio', d: 'M64 134C44 88 76 34 136 36 164 37 182 48 192 64L180 72C168 56 152 50 136 50 96 50 72 90 80 128Z' },
    { tipo: 'inciso', d: 'M84 134C100 128 118 126 134 130M98 76Q118 64 142 66M100 150Q106 164 116 172' }
  ],
  anfora: [
    { tipo: 'cheio', d: 'M96 44H144V54H134V74C134 84 172 92 172 128 172 160 142 172 132 186H140V198H100V186H108C98 172 68 160 68 128 68 92 106 84 106 74V54H96Z' },
    { tipo: 'traco', d: 'M108 62C76 56 58 84 78 104M132 62C164 56 182 84 162 104', largura: 8 },
    { tipo: 'inciso', d: 'M72 116H168M71 144H169M78 138L90 122 102 138 114 122 126 138 138 122 150 138 162 122' }
  ]
};
