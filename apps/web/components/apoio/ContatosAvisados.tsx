/** Transparência: quando um golpe avisa alguém, a pessoa fica sabendo (RF16). */
export function ContatosAvisados({ quantos }: { quantos: number | undefined }) {
  if (!quantos) return null;
  const quem = quantos === 1 ? "1 contato de confiança recebeu" : `${quantos} contatos de confiança receberam`;
  return (
    <p className="pd-apoio" role="note">
      {quem} um aviso de golpe, sem ver o documento nem valores.
    </p>
  );
}
