"""O que a leitura de arquivo e a leitura de imagem têm em comum."""

from __future__ import annotations

from collections.abc import Iterable


def avisos_de_conferencia(
    avisos: Iterable[str], reconciliado: bool | None, divergencia_centavos: int, usou_ocr: bool
) -> tuple[str, ...]:
    """Diz o que a pessoa precisa conferir antes de confiar nos totais."""
    resultado = list(avisos)
    if usou_ocr:
        resultado.append("Lido por reconhecimento de imagem: confira os valores.")
    if usou_ocr and reconciliado is None:
        resultado.append(
            "Não achamos os saldos no documento para conferir a soma. Veja se entradas e saídas estão certas."
        )
    if reconciliado is False:
        reais, centavos = divmod(abs(divergencia_centavos), 100)
        resultado.append(
            "A soma dos lançamentos lidos não fecha com o saldo do documento "
            f"(diferença de R$ {reais},{centavos:02d}). Pode faltar ou sobrar algum lançamento."
        )
    return tuple(resultado)
