import type { RespostaChat } from "@/lib/api/tipos";
import { reais } from "@/lib/formato";

type Simulacao = NonNullable<RespostaChat["simulacao"]>;

const prazo = (meses: number) =>
  meses % 12 ? `${meses} meses` : meses === 12 ? "1 ano" : `${meses / 12} anos`;

/**
 * A projeção que a pergunta pediu (RF14): uma barra por classe, na mesma escala em todos os prazos e
 * partindo de zero. Todo valor aparece escrito; a barra só ajuda a comparar. Os números são da API.
 */
export function GraficoDaSimulacao({ simulacao }: { simulacao: Simulacao }) {
  const maior = Math.max(...simulacao.cenarios.flatMap((c) => c.classes.map((x) => x.liquido_centavos)), 1);
  return (
    <figure className="app-grafico">
      <figcaption>Quanto ficaria, já descontado o imposto</figcaption>
      {simulacao.cenarios.map((cenario) => (
        <div key={cenario.meses}>
          <p className="app-grafico-prazo">
            Em {prazo(cenario.meses)}, depositando <span className="pd-num">{reais(cenario.aportado_centavos)}</span>
          </p>
          <ul aria-label={`Resultado em ${prazo(cenario.meses)}`}>
            {cenario.classes.map((c) => (
              <li key={c.classe}>
                <span>{c.nome}</span>
                <strong className="pd-num">{reais(c.liquido_centavos)}</strong>
                <span className="app-grafico-trilho" aria-hidden="true">
                  <span style={{ width: `${(c.liquido_centavos * 100) / maior}%` }} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="pd-apoio">
        Com as taxas de hoje. Conteúdo educativo sobre classes gerais, não é recomendação de investimento.
      </p>
    </figure>
  );
}
