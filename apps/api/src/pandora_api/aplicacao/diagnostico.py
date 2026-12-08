"""As contas sobre a situação da pessoa: orçamento, apostas, score, plano, previsão e dossiê.

Nada aqui é guardado: cada pedido recalcula com os dados do momento.
"""

from __future__ import annotations

from datetime import date, timedelta
from uuid import UUID

from pandora_api.aplicacao.dividas import Dividas
from pandora_api.dominio.anomalia import LIMIAR, Atipica
from pandora_api.dominio.apostas import ResumoDeApostas, resumir
from pandora_api.dominio.calendario import SituacaoDoCalendario, montar_calendario
from pandora_api.dominio.cartao import (
    SERIE_DO_ROTATIVO,
    PrimeiraFatura,
    SimulacaoDoMinimo,
    assinaturas,
    dividir_renda,
    linha_do_tempo,
    pix_no_credito,
    simular_minimo,
)
from pandora_api.dominio.cartoes import faturas_previstas
from pandora_api.dominio.cheque_especial import (
    CODIGO_SGS,
    SituacaoDoCheque,
    TaxaDoCheque,
    analisar_cheque,
    contas_do_extrato,
)
from pandora_api.dominio.cofre import CreditoDeBeneficio, vigiar
from pandora_api.dominio.contraproposta import Contraproposta, montar_contraproposta
from pandora_api.dominio.divida import CEM, Modalidade
from pandora_api.dominio.dossie import montar_dossie
from pandora_api.dominio.envelopes import OrcamentoEmEnvelopes, ajustar, montar_envelopes
from pandora_api.dominio.erros import DadosInsuficientes, DividaNaoEncontrada, TaxasIndisponiveis
from pandora_api.dominio.financeiro import anual_para_mensal
from pandora_api.dominio.folego import PontoDePartida
from pandora_api.dominio.impulso import Impulso, analisar
from pandora_api.dominio.maiores_gastos import MaioresGastos, maiores_gastos
from pandora_api.dominio.orcamento import (
    MESES_NA_MEDIA,
    Orcamento,
    PisoDeRenda,
    montar_orcamento,
    montar_piso,
)
from pandora_api.dominio.parcelas import ComprometidoNoMes, comprometido
from pandora_api.dominio.plano import Metodo, PlanoCalculado, montar_plano
from pandora_api.dominio.previsao import HISTORICO_MINIMO_DIAS, PrevisaoDeCaixa, prever
from pandora_api.dominio.raio_x import RaioX, montar_raio_x
from pandora_api.dominio.repasse import AvisoDoRepasse, avisar
from pandora_api.dominio.resumo_semanal import ResumoSemanal, resumir_semana
from pandora_api.dominio.score import ScoreCalculado, calcular_score
from pandora_api.dominio.seguro_desemprego import seguro_no_extrato
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, Categoria, Transacao
from pandora_api.dominio.travas import Trava
from pandora_api.portas.motores import DetectorDeAnomalias, DetectorDeApostas, GeradorDeDossie
from pandora_api.portas.repositorios import (
    RepositorioCartoes,
    RepositorioPerfis,
    RepositorioTransacoes,
    RepositorioUsuarios,
)
from pandora_api.portas.servicos import Relogio

MESES_DE_HISTORICO = 13
SEM_RENDA = "Envie um extrato, conecte o banco ou informe sua renda no perfil."
SEM_CARTA_INFORMAL = (
    "Não há carta para empréstimo informal. Procure a Defensoria Pública antes de decidir o que fazer. "
    "Se houver ameaça, ligue 190."
)
DIVIDA_SEM_CADASTRO = (
    "O extrato tem parcelas ou juros, mas nenhuma dívida está cadastrada. Cadastre as suas dívidas para ver o score."
)


class Diagnostico:
    def __init__(
        self,
        transacoes: RepositorioTransacoes,
        perfis: RepositorioPerfis,
        usuarios: RepositorioUsuarios,
        dividas: Dividas,
        detector_apostas: DetectorDeApostas,
        detector_anomalias: DetectorDeAnomalias,
        gerador_dossie: GeradorDeDossie,
        relogio: Relogio,
        cartoes: RepositorioCartoes | None = None,
    ) -> None:
        self._transacoes = transacoes
        self._perfis = perfis
        self._usuarios = usuarios
        self._dividas = dividas
        self._detector_apostas = detector_apostas
        self._detector_anomalias = detector_anomalias
        self._gerador_dossie = gerador_dossie
        self._relogio = relogio
        self._cartoes = cartoes

    def hoje(self) -> date:
        return self._relogio.agora().astimezone(FUSO_DA_PESSOA).date()

    def historico(self, usuario_id: UUID) -> list[Transacao]:
        """Os lançamentos da própria pessoa, dos últimos meses."""
        return self._historico(usuario_id)

    def orcamento(self, usuario_id: UUID) -> Orcamento | None:
        return self._orcamento(usuario_id, self._historico(usuario_id))

    def maiores_gastos(self, usuario_id: UUID) -> MaioresGastos | None:
        """Os maiores gastos por categoria, na média dos mesmos meses que o orçamento usa."""
        historico = self._historico(usuario_id)
        orcamento = self._orcamento(usuario_id, historico)
        if orcamento is None or not orcamento.meses:
            return None
        return maiores_gastos(montar_raio_x(mes, historico) for mes in orcamento.meses)

    def ponto_de_partida(self, usuario_id: UUID) -> PontoDePartida:
        """O que já se sabe para a conta do fôlego sem salário: perfil, orçamento e seguro no extrato."""
        historico = self._historico(usuario_id)
        perfil = self._perfis.do_usuario(usuario_id)
        caixa = None
        if perfil is not None:
            guardado = [v for v in (perfil.saldo_atual_centavos, perfil.reserva_centavos) if v is not None]
            caixa = max(0, sum(guardado)) if guardado else None
        orcamento = self._orcamento(usuario_id, historico)
        essencial = orcamento.minimo_existencial_centavos if orcamento else None
        return PontoDePartida(caixa, essencial or None, seguro_no_extrato(historico))

    def envelopes(self, usuario_id: UUID) -> OrcamentoEmEnvelopes:
        """O que separar para viver e, com o que sobra, a ordem das dívidas."""
        historico = self._historico(usuario_id)
        orcamento = self._orcamento(usuario_id, historico)
        if orcamento is None:
            raise DadosInsuficientes(SEM_RENDA)
        perfil = self._perfis.do_usuario(usuario_id)
        envelopes = montar_envelopes(orcamento, historico, (perfil and perfil.envelopes) or {})
        dividas = self._dividas.mapa(usuario_id)
        plano = None
        if any(a.divida.saldo_centavos for a in dividas):
            plano = montar_plano(dividas, orcamento, Metodo.AVALANCHE)
        return OrcamentoEmEnvelopes(orcamento, envelopes, tuple(dividas), plano)

    def resumo_semanal(self, usuario_id: UUID, ate: date | None) -> ResumoSemanal:
        return resumir_semana(self._historico(usuario_id), self._detector_apostas, ate or self.hoje())

    def cheque_especial(
        self, usuario_id: UUID, conta_id: str | None, saldo_centavos: int | None, meses: int
    ) -> SituacaoDoCheque:
        """O saldo de cada dia de uma conta e quanto custa o que fica negativo."""
        historico = self._historico(usuario_id)
        hoje = self.hoje()
        contas = contas_do_extrato(historico, hoje)
        if not contas:
            raise DadosInsuficientes("Envie um extrato ou conecte o banco para ver o raio-x do cheque especial.")
        conta = conta_id or contas[0].conta_id
        do_perfil = False
        if saldo_centavos is None and len(contas) == 1:
            # O perfil guarda um saldo só: com mais de uma conta não dá para saber de qual ele é.
            perfil = self._perfis.do_usuario(usuario_id)
            saldo_centavos = perfil.saldo_atual_centavos if perfil else None
            do_perfil = saldo_centavos is not None
        if saldo_centavos is None:
            return SituacaoDoCheque(contas, conta, False, None)
        taxa, media = self._taxas_do_cheque(usuario_id)
        analise = analisar_cheque(historico, conta, saldo_centavos, meses, hoje, taxa, media)
        return SituacaoDoCheque(contas, conta, do_perfil, analise)

    def calendario(
        self, usuario_id: UUID, contas_pedidas: list[str] | None, saldo_centavos: int | None
    ) -> SituacaoDoCalendario:
        """Plano de Saída do Vermelho (RF13): as contas somadas, dia a dia, e o que adiar."""
        historico = self._historico(usuario_id)
        hoje = self.hoje()
        contas = contas_do_extrato(historico, hoje)
        if not contas:
            raise DadosInsuficientes("Envie um extrato ou conecte o banco para montar o calendário.")
        usadas = [c for c in contas if contas_pedidas is None or c.conta_id in contas_pedidas]
        if not usadas:
            raise DadosInsuficientes("Nenhuma das contas pedidas aparece no extrato.")
        do_perfil = False
        if saldo_centavos is None and len(usadas) == len(contas):
            # O saldo do perfil é o total: só serve quando todas as contas entram.
            perfil = self._perfis.do_usuario(usuario_id)
            saldo_centavos = perfil.saldo_atual_centavos if perfil else None
            do_perfil = saldo_centavos is not None
        if saldo_centavos is None:
            return SituacaoDoCalendario(contas, False, None)
        taxa, _ = self._taxas_do_cheque(usuario_id)
        calendario = montar_calendario(historico, usadas, saldo_centavos, hoje, taxa)
        return SituacaoDoCalendario(contas, do_perfil, calendario)

    def _taxas_do_cheque(self, usuario_id: UUID) -> tuple[TaxaDoCheque | None, TaxaDoCheque | None]:
        """A taxa a usar (a da dívida da pessoa, se houver) e a média do Banco Central."""
        serie = self._dividas.serie_do_bcb(CODIGO_SGS)
        media = TaxaDoCheque(serie.valor, "media_bcb", serie.data) if serie else None
        informada = next(
            (
                a.divida.cet_anual
                for a in self._dividas.mapa(usuario_id)
                if a.divida.modalidade == Modalidade.CHEQUE_ESPECIAL and a.divida.cet_anual is not None
            ),
            None,
        )
        if informada is None:
            return media, media
        return TaxaDoCheque(anual_para_mensal(informada / CEM) * CEM, "sua_divida"), media

    def piso_de_renda(self, usuario_id: UUID) -> PisoDeRenda:
        piso = montar_piso(self._raios_x(self._historico(usuario_id)), f"{self.hoje():%Y-%m}")
        if piso is None:
            raise DadosInsuficientes("São precisos pelo menos dois meses fechados com renda nos extratos.")
        return piso

    def parcelas_comprometidas(self, usuario_id: UUID, mes: str | None) -> ComprometidoNoMes:
        """O que do mês pedido (padrão: o próximo) já está contratado em parcelas, frente ao piso de renda."""
        hoje = self.hoje()
        mes = mes or _mes_seguinte(hoje)
        historico = self._historico(usuario_id)
        piso = montar_piso(self._raios_x(historico), mes)
        dividas = [a.divida for a in self._dividas.mapa(usuario_id)]
        return comprometido(historico, dividas, mes, piso.piso_centavos if piso else None)

    def primeira_fatura(self, usuario_id: UUID) -> PrimeiraFatura:
        """Assinaturas, parcelas dos próximos meses e um ponto de partida para dividir a renda."""
        historico = self._historico(usuario_id)
        dividas = [a.divida for a in self._dividas.mapa(usuario_id)]
        if not historico and not dividas:
            raise DadosInsuficientes("Envie um extrato ou a fatura do cartão, ou cadastre a compra parcelada.")
        hoje = self.hoje()
        orcamento = self._orcamento(usuario_id, historico)
        renda = orcamento.renda_centavos if orcamento else None
        divisao = dividir_renda(renda, orcamento.minimo_existencial_centavos) if renda else None
        return PrimeiraFatura(
            renda,
            assinaturas(historico, hoje),
            linha_do_tempo(historico, dividas, hoje, renda),
            divisao,
            pix_no_credito(historico, hoje),
        )

    def pagando_o_minimo(self, fatura_centavos: int, minimo_centavos: int | None) -> SimulacaoDoMinimo:
        serie = self._dividas.serie_do_bcb(SERIE_DO_ROTATIVO)
        if serie is None:
            raise TaxasIndisponiveis("Sem a taxa do Banco Central agora. Tente de novo em alguns minutos.")
        return simular_minimo(fatura_centavos, serie.valor, serie.data, minimo_centavos)

    def impulso(self, usuario_id: UUID) -> Impulso:
        return analisar(self._historico(usuario_id), self.hoje())

    def apostas(self, usuario_id: UUID, meses: int) -> ResumoDeApostas:
        hoje = self.hoje()
        quais = _meses_ate(hoje, meses)
        desde = date.fromisoformat(f"{quais[0]}-01")
        return resumir(self._transacoes.dos_meses(usuario_id, quais), self._detector_apostas, desde, hoje)

    def apostas_se_houver_dados(self, usuario_id: UUID, meses: int) -> ResumoDeApostas | None:
        """`None` sem lançamentos no período: "nenhuma aposta" só vale quando há extrato para olhar."""
        if not self._transacoes.dos_meses(usuario_id, _meses_ate(self.hoje(), meses)):
            return None
        return self.apostas(usuario_id, meses)

    def aviso_do_repasse(self, usuario_id: UUID, travas: list[Trava]) -> AvisoDoRepasse | None:
        """O que mostrar quando o dinheiro entra; `None` quando não há por que avisar."""
        return avisar(
            self._historico(usuario_id),
            self._detector_apostas,
            travas,
            [a.divida for a in self._dividas.mapa(usuario_id)],
            self._relogio.agora(),
        )

    def cofre_do_beneficio(self, usuario_id: UUID) -> tuple[CreditoDeBeneficio, ...]:
        return vigiar(self._historico(usuario_id), self._detector_apostas, self._relogio.agora())

    def atipicas(self, usuario_id: UUID, dias: int) -> list[tuple[Transacao, Atipica]]:
        """Saídas recentes fora do padrão da própria pessoa, da mais nova para a mais antiga."""
        historico = self._historico(usuario_id)
        desde = self.hoje() - timedelta(days=dias)
        novas = {
            t.id: t
            for t in historico
            if t.valor_centavos < 0 and t.data_hora.astimezone(FUSO_DA_PESSOA).date() >= desde
        }
        if not novas:
            return []
        achadas = [
            (novas[a.transacao_id], a)
            for a in self._detector_anomalias.avaliar(historico, frozenset(novas))
            if a.pontuacao >= LIMIAR and a.transacao_id in novas
        ]
        return sorted(achadas, key=lambda item: item[0].data_hora, reverse=True)

    def score(self, usuario_id: UUID) -> ScoreCalculado:
        historico = self._historico(usuario_id)
        hoje = self.hoje()
        desde = date.fromisoformat(f"{_meses_ate(hoje, 6)[0]}-01")
        apostas = resumir(historico, self._detector_apostas, desde, hoje) if historico else None
        orcamento = self._orcamento(usuario_id, historico)
        dividas = self._dividas.mapa(usuario_id)
        recentes = set(_meses_ate(hoje, MESES_NA_MEDIA + 1))
        paga_dividas = any(
            t.categoria == Categoria.DIVIDA_JUROS and t.valor_centavos < 0 and t.mes in recentes for t in historico
        )
        score = calcular_score(
            orcamento,
            dividas,
            self._perfis.do_usuario(usuario_id),
            apostas,
            paga_dividas,
            dias_de_extrato=(hoje - min(t.data_hora.astimezone(FUSO_DA_PESSOA).date() for t in historico)).days
            if historico
            else 0,
        )
        if score is None:
            falta_so_o_cadastro = orcamento is not None and paga_dividas and not dividas
            raise DadosInsuficientes(DIVIDA_SEM_CADASTRO if falta_so_o_cadastro else SEM_RENDA)
        return score

    def plano(self, usuario_id: UUID, metodo: Metodo) -> PlanoCalculado:
        orcamento = self.orcamento(usuario_id)
        if orcamento is None:
            raise DadosInsuficientes(SEM_RENDA)
        dividas = self._dividas.mapa(usuario_id)
        if not any(a.divida.saldo_centavos for a in dividas):
            raise DadosInsuficientes("Cadastre uma dívida ou conecte o banco para montar o plano.")
        return montar_plano(dividas, orcamento, metodo)

    def contraproposta(self, usuario_id: UUID, divida_id: UUID) -> Contraproposta:
        """Carta para o credor com o que o método Avalanche reserva para esta dívida (RF17)."""
        divida = next((a for a in self._dividas.mapa(usuario_id) if a.divida.id == divida_id), None)
        if divida is None:
            raise DividaNaoEncontrada()
        if divida.divida.modalidade == Modalidade.INFORMAL:
            raise DadosInsuficientes(SEM_CARTA_INFORMAL)
        if not divida.divida.saldo_centavos:
            raise DadosInsuficientes("Esta dívida está com saldo zero.")
        return montar_contraproposta(divida, self.plano(usuario_id, Metodo.AVALANCHE), self.hoje())

    def previsao(
        self, usuario_id: UUID, horizonte: int, a_partir_de: date | None, saldo_na_partida: int | None = None
    ) -> PrevisaoDeCaixa:
        inicio = a_partir_de or self.hoje()
        saldo = saldo_na_partida
        if saldo is None and inicio == self.hoje():
            # O saldo do perfil é o de hoje: não serve de partida para outra data.
            perfil = self._perfis.do_usuario(usuario_id)
            saldo = perfil.saldo_atual_centavos if perfil else None
        quais = _meses_ate(inicio, MESES_DE_HISTORICO)
        historico = self._transacoes.dos_meses(usuario_id, quais)
        cartoes = self._cartoes.do_usuario(usuario_id) if self._cartoes is not None else []
        faturas = faturas_previstas(cartoes, historico, inicio, horizonte)
        previsao = prever(historico, inicio, horizonte, saldo, faturas)
        if previsao is None:
            raise DadosInsuficientes(
                f"A previsão precisa de pelo menos {HISTORICO_MINIMO_DIAS} dias de lançamentos. "
                "Envie extratos de mais meses ou conecte o banco."
            )
        return previsao

    def dossie(self, usuario_id: UUID) -> bytes:
        historico = self._historico(usuario_id)
        raios_x = self._raios_x(historico)
        orcamento = self._orcamento(usuario_id, historico)
        if orcamento is None:
            raise DadosInsuficientes(SEM_RENDA)
        dividas = self._dividas.mapa(usuario_id)
        if not any(a.divida.saldo_centavos for a in dividas):
            raise DadosInsuficientes("Cadastre uma dívida ou conecte o banco para montar o dossiê.")
        usuario = self._usuarios.por_id(usuario_id)
        email = usuario.email if usuario else ""
        agora = self._relogio.agora().astimezone(FUSO_DA_PESSOA)
        return self._gerador_dossie.gerar(montar_dossie(agora, email, orcamento, raios_x, dividas))

    def _historico(self, usuario_id: UUID) -> list[Transacao]:
        return self._transacoes.dos_meses(usuario_id, _meses_ate(self.hoje(), MESES_DE_HISTORICO))

    def _raios_x(self, historico: list[Transacao]) -> list[RaioX]:
        return [montar_raio_x(mes, historico) for mes in sorted({t.mes for t in historico})]

    def _orcamento(self, usuario_id: UUID, historico: list[Transacao]) -> Orcamento | None:
        perfil = self._perfis.do_usuario(usuario_id)
        orcamento = montar_orcamento(self._raios_x(historico), f"{self.hoje():%Y-%m}", perfil)
        if orcamento is None or perfil is None:
            return orcamento
        return ajustar(orcamento, historico, perfil.envelopes or {})


def _mes_seguinte(dia: date) -> str:
    return f"{dia.year + dia.month // 12:04d}-{dia.month % 12 + 1:02d}"


def _meses_ate(dia: date, quantos: int) -> list[str]:
    """Os `quantos` meses que terminam no de `dia`, do mais antigo para o mais novo."""
    indice = dia.year * 12 + dia.month - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(indice - quantos + 1, indice + 1)]
