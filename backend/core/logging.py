import logging.config

DEFAULT_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str) -> None:
    """Configura o log da aplicação: tudo na saída padrão do processo, no nível informado.

    Sem esta configuração o logger raiz não tem handler, e o Python só mostra
    avisos e erros: os `INFO` da aplicação somem. A saída padrão é o único
    destino de propósito, porque o Docker já a recolhe (`docker compose logs`)
    e nenhum log deve sair da máquina por conta própria.

    `disable_existing_loggers=False` mantém vivos os loggers que os módulos já
    criaram ao serem importados. Os loggers do uvicorn não propagam para o raiz,
    então as linhas deles não saem duplicadas.
    """
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"default": {"format": DEFAULT_FORMAT}},
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                    "stream": "ext://sys.stdout",
                }
            },
            "root": {"level": level, "handlers": ["stdout"]},
        }
    )
