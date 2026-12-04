class ErroDominio(Exception):
    """Base dos erros de regra de negócio."""


class EmailJaCadastrado(ErroDominio):
    pass


class CredenciaisInvalidas(ErroDominio):
    pass


class SessaoInvalida(ErroDominio):
    pass


class SenhaFraca(ErroDominio):
    pass


class ConsentimentoNecessario(ErroDominio):
    def __init__(self, finalidade: str) -> None:
        super().__init__(f"Consentimento ausente para: {finalidade}")
        self.finalidade = finalidade


class ConsentimentoNaoEncontrado(ErroDominio):
    pass


class AssistenteIndisponivel(ErroDominio):
    """O serviço de respostas (RAG) não respondeu a tempo ou devolveu algo inesperado."""


class LicaoNaoEncontrada(ErroDominio):
    pass


class PerguntaInvalida(ErroDominio):
    """Índice de pergunta ou de opção fora do intervalo da lição."""


class CicloNaoEncontrado(ErroDominio):
    """O ciclo de lições não existe ou é de outra pessoa."""


class LicoesNaoGeradas(ErroDominio):
    """O RAG respondeu, mas nenhum tema rendeu uma lição com perguntas válidas."""


class ExtratoNaoEncontrado(ErroDominio):
    pass


class TransacaoNaoEncontrada(ErroDominio):
    pass


class ArquivoGrandeDemais(ErroDominio):
    def __init__(self, limite_bytes: int) -> None:
        super().__init__(f"O limite é de {limite_bytes // (1024 * 1024)} MB por arquivo.")


class FormatoNaoSuportado(ErroDominio):
    """A ingestão não sabe ler este tipo de arquivo (ainda)."""


class ArquivoIlegivel(ErroDominio):
    """O arquivo tem um formato conhecido, mas o conteúdo não dá para ler."""


class PrecisaDeOcr(ArquivoIlegivel):
    """O arquivo é uma imagem (PDF escaneado ou foto): só dá para ler com reconhecimento de texto."""


class LayoutDePdfDesconhecido(ArquivoIlegivel):
    """O PDF tem texto, mas o layout não é um que a leitura de texto conheça: ainda cabe tentar por imagem."""


class OcrIndisponivel(ErroDominio):
    """O serviço que lê imagens não respondeu a tempo ou devolveu algo inesperado."""


class OpenFinanceIndisponivel(ErroDominio):
    """O agregador não está configurado, não respondeu ou devolveu algo inesperado."""


class ConexaoNaoEncontrada(ErroDominio):
    pass


class ConexaoPrecisaDaPessoa(ErroDominio):
    """O banco não atualiza sozinho: pede senha, código ou uma nova autorização na tela do agregador."""


class DividaNaoEncontrada(ErroDominio):
    pass


class TravaNaoEncontrada(ErroDominio):
    pass


class TravaJaExiste(ErroDominio):
    pass


class TravaAindaAtiva(ErroDominio):
    """Só dá para apagar uma trava depois que a espera para desligar terminou."""


class MetaNaoEncontrada(ErroDominio):
    pass


class CartaoNaoEncontrado(ErroDominio):
    pass


class CartaoJaCadastrado(ErroDominio):
    pass


class CompraEmEsperaNaoEncontrada(ErroDominio):
    pass


class AindaEsperando(ErroDominio):
    pass


class CompraJaDecidida(ErroDominio):
    pass


class SuitabilityNaoRespondida(ErroDominio):
    pass


class RespostaInvalida(ErroDominio):
    """Um valor enviado não vale; a mensagem diz o que corrigir e não carrega dado pessoal."""


class DadosInsuficientes(ErroDominio):
    """Falta dado para calcular. A mensagem diz o que a pessoa pode informar."""


class TaxasIndisponiveis(ErroDominio):
    """As séries do Banco Central não puderam ser obtidas e a conta depende delas."""


class ConviteInvalido(ErroDominio):
    """Código errado, vencido ou já usado: a resposta é a mesma nos três casos."""


class VinculoNaoEncontrado(ErroDominio):
    pass


class AvisoNaoEncontrado(ErroDominio):
    pass


class LimiteDeContatos(ErroDominio):
    pass


class JaEContato(ErroDominio):
    pass


class JaHaPainel(ErroDominio):
    pass


class PainelNaoEncontrado(ErroDominio):
    pass


class DelegacaoNaoEncontrada(ErroDominio):
    pass


class RegistroNaoEncontrado(ErroDominio):
    pass


class ConsultaIndisponivel(ErroDominio):
    """A base pública de CNPJ ou de domínios não respondeu. O sinal fica sem conferir."""
