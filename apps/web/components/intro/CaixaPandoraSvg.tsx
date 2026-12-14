import { useId } from "react";

interface CaixaPandoraSvgProps {
  className?: string;
  tampaClassName?: string;
  espiritosClassName?: string;
  fendaClassName?: string;
}

/**
 * Gravura em figura negra inspirada no vaso grego do PANDORA:
 * pedestal de pedra rachada, baú arqueado em perspectiva com pés de garra,
 * meandros, palmetas, painel com quatro figuras clássicas drapeadas,
 * fecho metálico e volutas claras de esperança emergindo na abertura.
 *
 * Arte puramente decorativa (`aria-hidden="true"`). Sem valores hex soltos:
 * todas as cores vêm dos tokens CSS do design system via variáveis locais.
 */
export function CaixaPandoraSvg({
  className,
  tampaClassName,
  espiritosClassName,
  fendaClassName,
}: CaixaPandoraSvgProps) {
  const uid = useId().replace(/:/g, "");
  const fendaId = `intro-fenda-luz-${uid}`;
  const meandroId = `intro-meandro-caixa-${uid}`;

  return (
    <svg
      viewBox="0 0 480 340"
      className={className}
      aria-hidden="true"
      focusable="false"
      xmlns="http://www.w3.org/2000/svg"
    >
      <defs>
        <radialGradient id={fendaId} cx="50%" cy="65%" r="55%">
          <stop offset="0%" stopColor="var(--traco)" stopOpacity="1" />
          <stop offset="48%" stopColor="var(--papiro)" stopOpacity="0.92" />
          <stop offset="82%" stopColor="var(--intro-caixa-realce)" stopOpacity="0.55" />
          <stop offset="100%" stopColor="var(--intro-caixa-realce)" stopOpacity="0" />
        </radialGradient>

        {/* Padrão de meandro grego para os frisos da caixa */}
        <pattern
          id={meandroId}
          width="14"
          height="10"
          patternUnits="userSpaceOnUse"
        >
          <path
            d="M0 1H14M0 9H14M2 7V3H11V6.5H5.5V4.8H8"
            fill="none"
            stroke="var(--intro-caixa-traco)"
            strokeWidth="1.25"
          />
        </pattern>
      </defs>

      {/* Estrelas sutis de 4 pontas no registro do vaso */}
      <g fill="var(--intro-caixa-realce)" opacity="0.65">
        <path d="M98 70L100.5 79L109.5 81.5L100.5 84L98 93L95.5 84L86.5 81.5L95.5 79Z" />
        <path d="M392 84L393.8 90L399.8 91.8L393.8 93.6L392 99.6L390.2 93.6L384.2 91.8L390.2 90Z" />
        <path d="M354 44L355.4 49L360.4 50.4L355.4 51.8L354 56.8L352.6 51.8L347.6 50.4L352.6 49Z" />
      </g>

      {/* Pedestal de pedra rachada */}
      <g>
        {/* Tampo em perspectiva do pedestal */}
        <polygon
          points="78,274 148,250 388,252 344,282"
          fill="var(--intro-pedestal-fundo)"
          stroke="var(--intro-pedestal-traco)"
          strokeWidth="2.4"
          strokeLinejoin="round"
        />
        {/* Face frontal do pedestal */}
        <polygon
          points="78,274 344,282 344,312 84,302"
          fill="var(--intro-pedestal-fundo)"
          stroke="var(--intro-pedestal-traco)"
          strokeWidth="2.4"
          strokeLinejoin="round"
        />
        {/* Face direita do pedestal */}
        <polygon
          points="344,282 388,252 386,282 344,312"
          fill="var(--intro-pedestal-fundo)"
          stroke="var(--intro-pedestal-traco)"
          strokeWidth="2.4"
          strokeLinejoin="round"
        />
        {/* Rachaduras clássicas na pedra */}
        <g
          fill="none"
          stroke="var(--intro-pedestal-traco)"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M164 277L172 289L168 305" />
          <path d="M172 289L184 293" />
          <path d="M276 280L268 294L275 309" />
          <path d="M362 270L356 286L363 298" />
          <path d="M106 275L132 266" />
        </g>
      </g>

      {/* Fenda luminosa interna quando a tampa levanta */}
      <ellipse
        cx="248"
        cy="158"
        rx="102"
        ry="32"
        fill={`url(#${fendaId})`}
        className={fendaClassName}
      />

      {/* Volutas / espíritos claros emergindo da abertura */}
      <g className={espiritosClassName} fill="none" strokeLinecap="round" strokeLinejoin="round">
        {/* Contorno em tinta (estilo caixa-esperanca.svg) */}
        <g stroke="var(--tinta)" strokeWidth="8.5">
          <path d="M214 162C186 140 162 158 134 142C112 130 108 106 122 96C134 88 144 98 136 108" />
          <path d="M234 156C222 126 244 106 226 78C214 60 192 64 196 80" />
          <path d="M254 156C262 124 248 92 268 62C282 42 308 48 302 68C298 80 284 78 286 68" />
          <path d="M274 158C298 138 318 116 342 94C358 78 378 88 370 106C364 118 350 112 356 102" />
          <path d="M292 162C324 150 356 164 382 146C398 134 396 114 382 112" />
        </g>
        {/* Miolo luminoso em traço */}
        <g stroke="var(--traco)" strokeWidth="4.6">
          <path d="M214 162C186 140 162 158 134 142C112 130 108 106 122 96C134 88 144 98 136 108" />
          <path d="M234 156C222 126 244 106 226 78C214 60 192 64 196 80" />
          <path d="M254 156C262 124 248 92 268 62C282 42 308 48 302 68C298 80 284 78 286 68" />
          <path d="M274 158C298 138 318 116 342 94C358 78 378 88 370 106C364 118 350 112 356 102" />
          <path d="M292 162C324 150 356 164 382 146C398 134 396 114 382 112" />
        </g>
      </g>

      {/* Corpo da Caixa de Pandora (perspectiva 3/4, pés de garra) */}
      <g>
        {/* Pés de garra leonina */}
        <g
          fill="var(--intro-caixa-corpo)"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="1.8"
          strokeLinejoin="round"
        >
          <path d="M126 242L120 258C118 263 125 266 132 264L142 258L142 246Z" />
          <path d="M174 258L168 274C166 280 175 282 184 280L192 272L190 259Z" />
          <path d="M332 258L326 274C324 280 334 282 343 279L350 270L348 256Z" />
        </g>

        {/* Face lateral esquerda do baú */}
        <polygon
          points="122,162 178,176 178,262 122,244"
          fill="var(--intro-caixa-corpo)"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="2.2"
          strokeLinejoin="round"
        />
        {/* Moldura e palmeta da face lateral */}
        <polygon
          points="129,172 170,183 170,251 129,236"
          fill="none"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="1.4"
        />
        <g fill="var(--intro-caixa-traco)">
          <path d="M150 232C146 218 146 202 150 194C154 202 154 218 150 232Z" />
          <path d="M150 232C142 222 137 210 139 202C144 208 148 220 150 232Z" />
          <path d="M150 232C158 222 163 210 161 202C156 208 152 220 150 232Z" />
          <path d="M150 232C139 228 134 220 135 214C140 216 146 224 150 232Z" />
          <path d="M150 232C161 228 166 220 165 214C160 216 154 224 150 232Z" />
        </g>

        {/* Face frontal principal do baú */}
        <rect
          x="178"
          y="174"
          width="174"
          height="88"
          fill="var(--intro-caixa-corpo)"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="2.2"
          strokeLinejoin="round"
        />

        {/* Frisos de meandro superior e inferior */}
        <rect x="182" y="177" width="166" height="10" fill={`url(#${meandroId})`} />
        <rect x="182" y="249" width="166" height="10" fill={`url(#${meandroId})`} />

        {/* Painel figurativo central */}
        <rect
          x="194"
          y="191"
          width="142"
          height="54"
          fill="none"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="1.4"
        />

        {/* Volutas laterais do painel */}
        <g fill="none" stroke="var(--intro-caixa-traco)" strokeWidth="1.4" strokeLinecap="round">
          <path d="M185 196C191 196 191 205 186 205M185 220C191 220 191 229 186 229" />
          <path d="M345 196C339 196 339 205 344 205M345 220C339 220 339 229 344 229" />
        </g>

        {/* 4 figuras gregas clássicas drapeadas no painel frontal (túnicas e ramo de oliveira) */}
        <g fill="var(--intro-caixa-traco)">
          {/* Figura 1: de pé em perfil com ramo */}
          <circle cx="212" cy="203" r="3.6" />
          <path d="M208 209L216 209L218 238L207 238Z" />
          <path d="M215 213L222 210" stroke="var(--intro-caixa-traco)" strokeWidth="1.6" strokeLinecap="round" />

          {/* Coluna baixa entre figuras 1 e 2 */}
          <rect x="225" y="220" width="5" height="18" />
          <rect x="223" y="218" width="9" height="2.5" />

          {/* Figura 2: de pé oferecendo coroa/ramo */}
          <circle cx="242" cy="202" r="3.6" />
          <path d="M237 208L247 208L249 238L236 238Z" />
          <ellipse cx="252" cy="214" rx="4" ry="2.2" fill="none" stroke="var(--intro-caixa-traco)" strokeWidth="1.4" />

          {/* Palmeta central separadora */}
          <path d="M265 237C262 228 262 218 265 213C268 218 268 228 265 237Z" />
          <path d="M265 237C259 230 256 223 258 219C262 222 264 230 265 237Z" />
          <path d="M265 237C271 230 274 223 272 219C268 222 266 230 265 237Z" />

          {/* Figura 3: sentada em perfil */}
          <circle cx="288" cy="208" r="3.6" />
          <path d="M284 214L293 214L296 226L301 238L285 238Z" />
          <rect x="282" y="227" width="10" height="11" fill="none" stroke="var(--intro-caixa-traco)" strokeWidth="1.3" />

          {/* Figura 4: de pé com cajado/ramo */}
          <circle cx="316" cy="202" r="3.6" />
          <path d="M311 208L321 208L323 238L310 238Z" />
          <path d="M306 206L306 238" stroke="var(--intro-caixa-traco)" strokeWidth="1.4" strokeLinecap="round" />
        </g>

        {/* Placa do fecho metálico no corpo */}
        <path
          d="M255 174H277V188C277 194 272 197 266 197C260 197 255 194 255 188Z"
          fill="var(--intro-caixa-realce)"
          stroke="var(--intro-caixa-corpo)"
          strokeWidth="2"
        />
        <circle cx="266" cy="186" r="2.8" fill="var(--intro-caixa-corpo)" />
      </g>

      {/* Tampa abobadada (animada na abertura) */}
      <g className={tampaClassName}>
        {/* Topo abobadado da tampa */}
        <path
          d="M120 158C124 128 144 114 176 114L332 114C348 114 358 128 354 158L178 164Z"
          fill="var(--intro-caixa-corpo)"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="2.2"
          strokeLinejoin="round"
        />

        {/* Arco lateral esquerdo da tampa */}
        <path
          d="M120 158C122 132 138 116 154 116C168 116 176 132 178 164Z"
          fill="var(--intro-caixa-corpo)"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="2"
        />
        {/* Palmeta do arco lateral */}
        <g fill="var(--intro-caixa-traco)">
          <path d="M150 154C147 142 147 132 150 126C153 132 153 142 150 154Z" />
          <path d="M150 154C143 145 140 137 142 132C146 136 148 144 150 154Z" />
          <path d="M150 154C157 145 160 137 158 132C154 136 152 144 150 154Z" />
        </g>

        {/* Borda inferior da tampa com meandro */}
        <polygon
          points="118,154 178,162 356,162 354,173 178,173 118,164"
          fill="var(--intro-caixa-corpo)"
          stroke="var(--intro-caixa-traco)"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <rect x="182" y="163" width="166" height="8" fill={`url(#${meandroId})`} />

        {/* 4 palmetas gregas decorando a abóbada da tampa */}
        <g fill="var(--intro-caixa-traco)">
          {[206, 246, 286, 326].map((cx) => (
            <g key={cx}>
              <path d={`M${cx} 152C${cx - 3} 139 ${cx - 3} 127 ${cx} 121C${cx + 3} 127 ${cx + 3} 139 ${cx} 152Z`} />
              <path d={`M${cx} 152C${cx - 8} 142 ${cx - 10} 133 ${cx - 8} 128C${cx - 4} 132 ${cx - 2} 141 ${cx} 152Z`} />
              <path d={`M${cx} 152C${cx + 8} 142 ${cx + 10} 133 ${cx + 8} 128C${cx + 4} 132 ${cx + 2} 141 ${cx} 152Z`} />
            </g>
          ))}
        </g>

        {/* Lingueta do fecho na tampa */}
        <path
          d="M259 158H273L271 178C271 181 269 183 266 183C263 183 261 181 261 178Z"
          fill="var(--intro-caixa-realce)"
          stroke="var(--intro-caixa-corpo)"
          strokeWidth="1.8"
        />
      </g>
    </svg>
  );
}
