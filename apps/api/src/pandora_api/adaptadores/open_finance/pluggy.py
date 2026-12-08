"""Pluggy (https://docs.pluggy.ai), o agregador de Open Finance usado em homologação.

Cliente HTTP próprio, só com o que o PANDORA usa. As chaves ficam no servidor: o front recebe apenas
a chave de conexão, que dura 30 minutos. Nenhuma mensagem de erro daqui carrega chave ou dado do extrato.
"""

from __future__ import annotations

import time as relogio_monotonico
import unicodedata
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from threading import Lock
from uuid import UUID

import httpx
from pandora_ingestion.mascara import mascarar
from pandora_ingestion.normalizar import forma_de_pagamento, mcc_valido, parcela_da_descricao

from pandora_api.dominio.cnae import mcc_do_cnae
from pandora_api.dominio.divida import Modalidade
from pandora_api.dominio.erros import OpenFinanceIndisponivel, RespostaInvalida
from pandora_api.dominio.financeiro import mensal_para_anual
from pandora_api.dominio.transacao import FUSO_DA_PESSOA, FormaPagamento, Parcela, TransacaoLida
from pandora_api.portas.ingestao import LeituraExtrato
from pandora_api.portas.open_finance import DividaNoBanco, ItemNoAgregador, LeituraDividas, SituacaoNoBanco

URL = "https://api.pluggy.ai"
VALIDADE_DA_CHAVE_S = 110 * 60
"""A chave de API vale 2 h; renova um pouco antes."""
PAGINAS_NO_MAXIMO = 200
DIAS_ANTES_DO_VENCIMENTO = 25
"""O pagamento da fatura costuma vir entre o fechamento (7 a 10 dias antes do vencimento) e o vencimento.
Com 25 dias, o pagamento da fatura anterior (cerca de 30 dias antes) fica de fora."""
"""500 lançamentos por página: bem acima de um ano de qualquer pessoa. Evita laço sem fim."""

CNPJ_DO_INSS = "29979036000140"

_SITUACOES = {
    "UPDATING": SituacaoNoBanco.ATUALIZANDO,
    "UPDATED": SituacaoNoBanco.PRONTA,
    "OUTDATED": SituacaoNoBanco.DESATUALIZADA,
    "WAITING_USER_INPUT": SituacaoNoBanco.AGUARDANDO_PESSOA,
    "LOGIN_ERROR": SituacaoNoBanco.RECUSADA,
}


class PluggyHttp:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        url_webhook: str | None = None,
        cliente: httpx.Client | None = None,
        segundos: Callable[[], float] = relogio_monotonico.monotonic,
        agora: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._url_webhook = url_webhook
        self._dono_do_cliente = cliente is None
        self._cliente = cliente or httpx.Client(base_url=URL, timeout=httpx.Timeout(30.0, connect=5.0))
        self._segundos = segundos
        self._agora = agora
        self._chave: str | None = None
        self._chave_expira = 0.0
        self._trava = Lock()

    def __repr__(self) -> str:  # nunca mostrar as chaves em log ou traceback
        return "PluggyHttp(***)"

    # --- porta BancoAberto ---

    def validar(self) -> None:
        r = self._enviar("POST", "/auth", json={"clientId": self._client_id, "clientSecret": self._client_secret})
        if r.status_code in (400, 401, 403):
            raise RespostaInvalida("Client ID ou Client Secret da Pluggy não foram aceitos.")
        if r.status_code != 200:
            raise OpenFinanceIndisponivel(f"as chaves do agregador não foram aceitas ({r.status_code})")
        with self._trava:
            self._chave = _texto(_corpo(r), "apiKey")
            self._chave_expira = self._segundos() + VALIDADE_DA_CHAVE_S

    def fechar(self) -> None:
        if self._dono_do_cliente:
            self._cliente.close()

    def token_de_conexao(self, dono: str, item_id: UUID | None = None) -> str:
        opcoes = {"clientUserId": dono, "avoidDuplicates": True}
        if self._url_webhook:
            opcoes["webhookUrl"] = self._url_webhook
        corpo: dict = {"options": opcoes}
        if item_id:
            corpo["itemId"] = str(item_id)
        return _texto(self._json("POST", "/connect_token", json=corpo), "accessToken")

    def item(self, item_id: UUID) -> ItemNoAgregador | None:
        d = self._json("GET", f"/items/{item_id}", ausente_ok=True)
        if d is None:
            return None
        try:
            conector = d.get("connector") or {}
            execucao = d.get("executionStatus")
            situacao = _SITUACOES.get(d["status"], SituacaoNoBanco.ATUALIZANDO)
            return ItemNoAgregador(
                id=UUID(d["id"]),
                dono=d.get("clientUserId"),
                instituicao=str(conector.get("name") or "Instituição")[:100],
                ambiente_de_testes=bool(conector.get("isSandbox")),
                situacao=situacao,
                incompleto=execucao == "PARTIAL_SUCCESS",
            )
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise OpenFinanceIndisponivel("resposta inesperada ao consultar a conexão") from exc

    def atualizar_item(self, item_id: UUID) -> bool:
        # `PATCH /items/{id}` sem corpo refaz a busca com a autorização que já existe. Sem ela (banco que pede
        # senha, código ou consentimento novo), a Pluggy recusa com 4xx: aí a pessoa precisa passar pela tela.
        item = self.item(item_id)
        if item is not None and _e_meu_pluggy(item.instituicao):
            # O MeuPluggy só é atualizado pelo app dele, uma vez por dia, e recusa o PATCH. A tela da Pluggy
            # também recusa. O que dá para fazer é reler o que a Pluggy já tem.
            return True
        caminho = f"/items/{item_id}"
        r = self._enviar("PATCH", caminho, headers={"X-API-KEY": self._chave_de_api()}, json={})
        if r.status_code in (401, 403):  # chave vencida antes da hora: renova uma vez
            r = self._enviar("PATCH", caminho, headers={"X-API-KEY": self._chave_de_api(renovar=True)}, json={})
        if r.is_success or r.status_code == 409:  # 409: já está sendo atualizada
            return True
        if r.status_code in (400, 401, 403, 422):
            return False
        raise OpenFinanceIndisponivel(f"o agregador respondeu {r.status_code}")

    def transacoes(self, item_id: UUID, desde: date) -> LeituraExtrato:
        contas = self._json("GET", "/accounts", params={"itemId": str(item_id)})
        lidas: list[TransacaoLida] = []
        ignoradas = {"futuras": 0, "ilegiveis": 0, "moeda": 0}
        try:
            for conta in contas["results"]:
                if conta.get("type") not in ("BANK", "CREDIT"):
                    continue
                titular = conta.get("owner")
                for d in self._paginas(str(UUID(conta["id"])), desde):
                    lida = self._converter(item_id, conta, titular, d, ignoradas)
                    if lida:
                        lidas.append(lida)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise OpenFinanceIndisponivel("resposta inesperada ao listar os lançamentos") from exc
        return LeituraExtrato(tuple(lidas), _avisos(ignoradas))

    def dividas(self, item_id: UUID) -> LeituraDividas:
        hoje = self._agora().astimezone(FUSO_DA_PESSOA).date()
        contas = self._json("GET", "/accounts", params={"itemId": str(item_id)})
        emprestimos = self._lista("/loans", {"itemId": str(item_id)})
        item = self.item(item_id)
        instituicao = item.instituicao if item else "Instituição"
        dividas: list[DividaNoBanco] = []
        sem_saldo = 0
        try:
            for d in emprestimos:
                divida = _emprestimo(item_id, instituicao, d)
                if divida is None:
                    sem_saldo += 1
                elif divida.saldo_centavos > 0:
                    dividas.append(divida)
            for conta in contas["results"]:
                fatura = _fatura_vencida(item_id, instituicao, conta, hoje)
                if fatura and not self._fatura_paga(conta["id"], hoje - timedelta(days=fatura.dias_atraso), hoje):
                    dividas.append(fatura)
        except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError) as exc:
            raise OpenFinanceIndisponivel("resposta inesperada ao listar as dívidas") from exc
        avisos = ()
        if sem_saldo:
            avisos = (f"{sem_saldo} contrato(s) vieram sem saldo devedor: cadastre-os na tela de dívidas.",)
        return LeituraDividas(tuple(dividas), avisos)

    def _fatura_paga(self, conta_id: str, vencimento: date, hoje: date) -> bool:
        """O banco manda o vencimento da última fatura e o saldo de hoje, que já soma as compras da próxima.

        Sem um pagamento no cartão desde pouco antes do vencimento, a fatura ficou em aberto. Pagar antes do
        vencimento também conta: muita gente paga assim que a fatura fecha.
        """
        desde = vencimento - timedelta(days=DIAS_ANTES_DO_VENCIMENTO)
        for d in self._paginas(conta_id, desde):
            dia = _data_hora(d["date"]).astimezone(FUSO_DA_PESSOA).date()
            texto = unicodedata.normalize("NFKD", str(d.get("description") or "")).encode("ascii", "ignore").decode()
            # No cartão, a Pluggy manda o pagamento negativo.
            if desde <= dia <= hoje and Decimal(str(d["amount"])) < 0 and "PAGAMENTO" in texto.upper():
                return True
        return False

    def apagar_item(self, item_id: UUID) -> None:
        self._pedir("DELETE", f"/items/{item_id}", ausente_ok=True)

    def _lista(self, caminho: str, params: dict) -> list:
        resultados: list = []
        for pagina in range(1, PAGINAS_NO_MAXIMO + 1):
            d = self._json("GET", caminho, params=params if pagina == 1 else {**params, "page": pagina})
            lote, total = d.get("results"), d.get("totalPages", 1)
            if not isinstance(lote, list):
                raise OpenFinanceIndisponivel("resposta inesperada do agregador")
            resultados += lote
            if not isinstance(total, int | Decimal) or pagina >= total:
                return resultados
        raise OpenFinanceIndisponivel("contratos demais para uma conexão")

    # --- conversão ---

    def _paginas(self, conta_id: str, desde: date):
        caminho = "/v2/transactions"
        params: dict | None = {"accountId": conta_id, "dateFrom": desde.isoformat()}
        for _ in range(PAGINAS_NO_MAXIMO):
            d = self._json("GET", caminho, params=params)
            yield from d["results"]
            proxima = d.get("next")
            if not proxima:
                return
            if not isinstance(proxima, str) or not proxima.startswith("?"):
                raise OpenFinanceIndisponivel("paginação inesperada")
            # `next` é a continuação pronta da consulta: só se junta ao mesmo caminho.
            caminho, params = f"/v2/transactions{proxima}", None
        raise OpenFinanceIndisponivel("lançamentos demais para uma conexão")

    def _converter(
        self, item_id: UUID, conta: dict, titular: str | None, d: dict, ignoradas: dict[str, int]
    ) -> TransacaoLida | None:
        cartao = conta["type"] == "CREDIT"
        try:
            data_hora = _data_hora(d["date"])
            valor = _valor_em_reais(d)
            if valor is None:
                ignoradas["moeda"] += 1
                return None
            centavos = _centavos(valor)
            identificador = str(d["id"])
        except (KeyError, TypeError, ValueError, ArithmeticError):
            ignoradas["ilegiveis"] += 1
            return None
        # Parcela a vencer e débito agendado ainda não aconteceram.
        if data_hora.date() > self._agora().astimezone(FUSO_DA_PESSOA).date():
            ignoradas["futuras"] += 1
            return None
        if cartao:
            centavos = -centavos  # no cartão, a Pluggy manda a compra positiva e o pagamento negativo
        elif d.get("type") == "DEBIT":
            centavos = -abs(centavos)
        elif d.get("type") == "CREDIT":
            centavos = abs(centavos)

        original = " ".join(str(d.get("descriptionRaw") or d.get("description") or "").split())
        pagamento = d.get("paymentData") or {}
        metodo = str(pagamento.get("paymentMethod") or "")
        fatura = d.get("creditCardMetadata") or {}
        forma = FormaPagamento.CARTAO_CREDITO if cartao else _forma(metodo, original)
        return TransacaoLida(
            conta_id=f"openfinance:{item_id}:{conta['id']}",
            data_hora=data_hora,
            valor_centavos=centavos,
            forma_pagamento=forma,
            descricao_mascarada=mascarar(original, _nomes_de_pessoas(titular, pagamento)),
            mcc=mcc_valido(str(fatura.get("payeeMCC") or "").zfill(4))
            or (mcc_do_cnae((d.get("merchant") or {}).get("cnae")) if centavos < 0 else None),
            parcela=_parcela(fatura) or parcela_da_descricao(original),
            descricao_original=original[:200],
            id_externo=f"pluggy:{identificador}",
            documento_da_contraparte=_documento_da_contraparte(pagamento, centavos),
        )

    # --- HTTP ---

    def _chave_de_api(self, renovar: bool = False) -> str:
        with self._trava:
            if renovar or self._chave is None or self._segundos() >= self._chave_expira:
                corpo = {"clientId": self._client_id, "clientSecret": self._client_secret}
                r = self._enviar("POST", "/auth", json=corpo)
                if r.status_code != 200:
                    self._chave = None
                    raise OpenFinanceIndisponivel(f"as chaves do agregador não foram aceitas ({r.status_code})")
                self._chave = _texto(_corpo(r), "apiKey")
                self._chave_expira = self._segundos() + VALIDADE_DA_CHAVE_S
            return self._chave

    def _enviar(self, metodo: str, caminho: str, **kw) -> httpx.Response:
        try:
            return self._cliente.request(metodo, caminho, **kw)
        except httpx.HTTPError as exc:
            raise OpenFinanceIndisponivel(f"sem resposta do agregador ({type(exc).__name__})") from None

    def _pedir(self, metodo: str, caminho: str, ausente_ok: bool = False, **kw) -> httpx.Response | None:
        r = self._enviar(metodo, caminho, headers={"X-API-KEY": self._chave_de_api()}, **kw)
        if r.status_code in (401, 403):  # chave vencida antes da hora: renova uma vez
            r = self._enviar(metodo, caminho, headers={"X-API-KEY": self._chave_de_api(renovar=True)}, **kw)
        if r.status_code == 404 and ausente_ok:
            return None
        if not r.is_success:
            raise OpenFinanceIndisponivel(f"o agregador respondeu {r.status_code}")
        return r

    def _json(self, metodo: str, caminho: str, ausente_ok: bool = False, **kw):
        r = self._pedir(metodo, caminho, ausente_ok, **kw)
        return None if r is None else _corpo(r)


def _corpo(r: httpx.Response) -> dict:
    try:
        d = r.json(parse_float=Decimal)  # dinheiro nunca passa por float
    except ValueError:
        raise OpenFinanceIndisponivel("resposta ilegível do agregador") from None
    if not isinstance(d, dict):
        raise OpenFinanceIndisponivel("resposta inesperada do agregador")
    return d


def _texto(d: dict, campo: str) -> str:
    valor = d.get(campo)
    if not isinstance(valor, str) or not valor:
        raise OpenFinanceIndisponivel("resposta inesperada do agregador")
    return valor


def _emprestimo(item_id: UUID, instituicao: str, d: dict) -> DividaNoBanco | None:
    saldo = (d.get("payments") or {}).get("contractOutstandingBalance")
    if saldo is None or d.get("currencyCode", "BRL") != "BRL":
        return None
    parcelas = d.get("installments") or {}
    atrasadas = int(parcelas.get("pastDueInstallments") or 0)
    restantes = parcelas.get("dueInstallments")
    cet, nota = _taxa_do_contrato(d)
    notas = [nota] if nota else []
    if atrasadas:
        notas.append(f"O banco informa {atrasadas} parcela(s) em atraso. Os dias são uma estimativa.")
    produto = str(d.get("productName") or "Empréstimo")
    original = d.get("contractAmount")
    return DividaNoBanco(
        id_externo=f"openfinance:{item_id}:emprestimo:{UUID(d['id'])}",
        credor=mascarar(f"{instituicao} · {produto}")[:120],
        modalidade=_modalidade(d),
        saldo_centavos=_centavos(saldo),
        cet_anual=cet,
        parcelas_restantes=None if restantes is None else int(restantes),
        saldo_original_centavos=None if original is None else _centavos(original),
        dias_atraso=30 * atrasadas,
        nota=" ".join(notas) or None,
    )


def _modalidade(d: dict) -> Modalidade:
    tipo, natureza = str(d.get("type") or "").upper(), str(d.get("kind") or "").upper()
    if natureza == "UNARRANGED_ACCOUNT_OVERDRAFT" or "CHEQUE_ESPECIAL" in tipo:
        return Modalidade.CHEQUE_ESPECIAL
    if "COM_CONSIGNACAO" in tipo:
        consignante = "".join(c for c in str(d.get("cnpjConsignee") or "") if c.isdigit())
        return Modalidade.CONSIGNADO_INSS if consignante == CNPJ_DO_INSS else Modalidade.CONSIGNADO
    if "IMOBILIAR" in tipo or "HABITAC" in tipo:
        return Modalidade.FINANCIAMENTO_IMOVEL
    if natureza == "FINANCING":
        return Modalidade.FINANCIAMENTO
    if "CREDITO_PESSOAL" in tipo:
        return Modalidade.CREDITO_PESSOAL
    return Modalidade.OUTRA


def _taxa_do_contrato(d: dict) -> tuple[Decimal | None, str | None]:
    """O CET quando vem; senão, a taxa de juros prefixada, avisando que ela não inclui os outros custos."""
    cet = d.get("CET")
    if cet is not None and Decimal(str(cet)) > 0:
        valor = Decimal(str(cet))
        # A Pluggy usa 1 = 100%. Um número acima de 5 (500% a.a.) é lido como já em porcentagem.
        return (valor * 100 if valor <= 5 else valor).quantize(Decimal("0.01")), None
    for juros in d.get("interestRates") or []:
        taxa = juros.get("preFixedRate")
        if taxa is None or Decimal(str(taxa)) <= 0:
            continue
        fracao = Decimal(str(taxa))
        if str(juros.get("taxPeriodicity") or "").upper() in ("MONTHLY", "AM", "MENSAL"):
            fracao = mensal_para_anual(fracao)
        return (
            (fracao * 100).quantize(Decimal("0.01")),
            "A taxa é a de juros do contrato, sem tarifas e impostos: o CET real tende a ser maior.",
        )
    return None, None


def _e_meu_pluggy(instituicao: str) -> bool:
    return "".join(instituicao.lower().split()) == "meupluggy"


def _fatura_vencida(item_id: UUID, instituicao: str, conta: dict, hoje: date) -> DividaNoBanco | None:
    """O banco não diz se a fatura foi paga: só vira dívida a que passou do vencimento com saldo aberto."""
    if conta.get("type") != "CREDIT" or conta.get("currencyCode", "BRL") != "BRL":
        return None
    vencimento = (conta.get("creditData") or {}).get("balanceDueDate")
    saldo = conta.get("balance")
    if not vencimento or saldo is None or Decimal(str(saldo)) <= 0:
        return None
    dia = _data_hora(vencimento).date()
    if dia >= hoje:
        return None
    return DividaNoBanco(
        id_externo=f"openfinance:{item_id}:cartao:{UUID(conta['id'])}",
        credor=mascarar(f"{instituicao} · cartão de crédito")[:120],
        modalidade=Modalidade.ROTATIVO_CARTAO,
        saldo_centavos=_centavos(saldo),
        dias_atraso=(hoje - dia).days,
        nota=f"Fatura vencida em {dia:%d/%m/%Y} com saldo em aberto. Se já foi paga, toque em ignorar.",
    )


def _centavos(valor) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _data_hora(texto: str) -> datetime:
    momento = datetime.fromisoformat(texto)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    # Meia-noite em ponto de UTC é só a data: convertida, cairia no dia anterior em Brasília.
    if momento.astimezone(UTC).time() == time(0):
        return datetime.combine(momento.astimezone(UTC).date(), time(0), FUSO_DA_PESSOA)
    return momento.astimezone(FUSO_DA_PESSOA)


def _valor_em_reais(d: dict) -> Decimal | None:
    if d.get("currencyCode", "BRL") == "BRL":
        return Decimal(str(d["amount"]))
    convertido = d.get("amountInAccountCurrency")  # compra internacional já convertida pelo banco
    return None if convertido is None else Decimal(str(convertido))


def _forma(metodo: str, descricao: str) -> FormaPagamento:
    if metodo.upper() in ("TED", "DOC"):
        return FormaPagamento.OUTRA
    return forma_de_pagamento(metodo, descricao)


def _parcela(fatura: dict) -> Parcela | None:
    numero, total = fatura.get("installmentNumber"), fatura.get("totalInstallments")
    if isinstance(numero, int) and isinstance(total, int) and 0 < numero <= total and total > 1:
        return Parcela(numero, total)
    return None


def _documento_da_contraparte(pagamento: dict, centavos: int) -> str:
    """Quem recebeu o que saiu, ou quem mandou o que entrou."""
    parte = pagamento.get("receiver" if centavos < 0 else "payer") or {}
    return str((parte.get("documentNumber") or {}).get("value") or "")


def _nomes_de_pessoas(titular: str | None, pagamento: dict) -> list[str]:
    """O titular e a outra parte do pagamento, quando não é empresa (CNPJ)."""
    nomes = [titular] if titular else []
    for lado in ("payer", "receiver"):
        parte = pagamento.get(lado) or {}
        documento = (parte.get("documentNumber") or {}).get("type")
        if parte.get("name") and documento != "CNPJ":
            nomes.append(parte["name"])
    return nomes


def _avisos(ignoradas: dict[str, int]) -> tuple[str, ...]:
    textos = {
        "futuras": "lançamento(s) com data futura (parcelas ou agendamentos) ficaram de fora.",
        "ilegiveis": "lançamento(s) vieram sem data ou valor legível e ficaram de fora.",
        "moeda": "lançamento(s) em outra moeda, sem conversão do banco, ficaram de fora.",
    }
    return tuple(f"{n} {textos[chave]}" for chave, n in ignoradas.items() if n)
