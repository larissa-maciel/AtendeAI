from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column


class TimestampMixin:
    """Datas de criação e da última alteração do registro, preenchidas pelo banco.

    Existem em todos os models para auditoria: dá para saber quando um
    restaurante, cliente ou prato surgiu e quando foi mudado pela última vez.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
