"use client";

import { Erro } from "@/components/Estados";
import { useAcao, useCarregar } from "@/components/useCarregar";
import { listarAvisos, marcarAvisoComoLido } from "@/lib/api/cliente";
import { dataEHora } from "@/lib/formato";
import { usePandora } from "@/lib/pandora/PandoraProvider";

/** Avisos de quem escolheu esta pessoa como contato de confiança (RF16). Só os ainda não vistos. */
export function AvisosRecebidos() {
  const { Cartao, Botao } = usePandora();
  const { carga, recarregar } = useCarregar(listarAvisos);
  const acao = useAcao();

  // Sem resposta, nada aparece aqui: a tela continua funcionando.
  const novos = carga.tipo === "pronto" ? carga.dados.filter((a) => !a.lido_em) : [];
  if (novos.length === 0) return null;
  return (
    <Cartao tom="alerta" sobre="Contato de confiança" titulo="Alguém pode precisar de você">
      <ul className="app-contatos" aria-label="Avisos novos">
        {novos.map((a) => (
          <li key={a.id}>
            <p>
              <span className="pd-apoio app-linha-propria">{dataEHora(a.criado_em)}</span>
              {a.texto}
            </p>
            <Botao
              variante="secundario"
              desativado={acao.enviando}
              onClick={() =>
                void acao.executar(async () => {
                  await marcarAvisoComoLido(a.id);
                  recarregar();
                })
              }
            >
              Já vi o aviso de {a.de}
            </Botao>
          </li>
        ))}
      </ul>
      <Erro>{acao.erro}</Erro>
    </Cartao>
  );
}
