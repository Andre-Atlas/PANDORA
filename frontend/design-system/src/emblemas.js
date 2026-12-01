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
// Máscara de teatro: o mesmo rosto, com olhos e boca vazados em cada ânimo.
function mascara(olhos, boca) {
  const cabelo = [[76, 82], [84, 66], [99, 55], [120, 51], [141, 55], [156, 66], [164, 82]].map(([x, y]) => circulo(x, y, 12)).join('');
  return [
    { tipo: 'cheio', d: cabelo },
    { tipo: 'cheio', d: 'M72 82C72 56 168 56 168 82V126C168 166 144 192 120 192C96 192 72 166 72 126Z' + olhos + boca, regra: 'evenodd' },
    { tipo: 'inciso', d: 'M84 74Q120 58 156 74' }
  ];
}
const OLHOS_CAIDOS = 'M85 117C88 103 101 96 113 97C112 109 99 119 85 117ZM155 117C152 103 139 96 127 97C128 109 141 119 155 117Z';
const OLHOS_ABERTOS = circulo(99, 108, 11) + circulo(141, 108, 11);
const OLHOS_RISONHOS = 'M85 114C89 93 111 93 115 114L106 114C104 105 96 105 94 114ZM125 114C129 93 151 93 155 114L146 114C144 105 136 105 134 114Z';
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
  'mascara-1': mascara(OLHOS_CAIDOS, 'M93 168C97 133 143 133 147 168C133 154 107 154 93 168Z'),
  'mascara-2': mascara(OLHOS_CAIDOS, 'M97 160C108 142 132 142 143 160L135 164C127 154 113 154 105 164Z'),
  'mascara-3': mascara(OLHOS_ABERTOS, 'M97 144H143V155H97Z'),
  'mascara-4': mascara(OLHOS_ABERTOS, 'M95 140C108 152 132 152 145 140L152 148C136 170 104 170 88 148Z'),
  'mascara-5': mascara(OLHOS_RISONHOS, 'M88 134H152C150 164 136 176 120 176C104 176 90 164 88 134Z'),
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
