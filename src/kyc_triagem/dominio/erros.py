class CasoInvalido(ValueError):
    pass


class CasoNaoEncontrado(LookupError):
    pass


class UriInvalida(ValueError):
    pass


class EvidenciaInexistente(LookupError):
    pass


class EvidenciaSemAcesso(PermissionError):
    pass
