"""Regras de negócio do BipaAR 2.0."""

REGRA_FILA = (
    "A fila só é limpa quando você conferir que a AR deu certo e clicar em Limpar fila. "
    "Se o preenchimento falhar, der erro ou for interrompido, a fila permanece."
)


def normalizar_serie(valor: str) -> str:
    """Remove espaços extras e padroniza o número de série em maiúsculas."""
    return " ".join((valor or "").strip().upper().split())