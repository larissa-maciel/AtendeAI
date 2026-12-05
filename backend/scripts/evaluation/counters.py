import threading
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler


class CallCounter(BaseCallbackHandler):
    """Conta as chamadas ao modelo de chat e as buscas no cardápio feitas durante uma execução.

    O executor lê os totais entre um nó do grafo e o seguinte e atribui a
    diferença ao nó que acabou de rodar. As buscas podem rodar em threads
    paralelas, por isso a contagem tem trava.
    """

    def __init__(self) -> None:
        """Começa com as duas contagens zeradas."""
        self.model_calls = 0
        self.tool_calls = 0
        self.lock = threading.Lock()

    def on_chat_model_start(self, serialized: dict[str, Any], messages: Any, **kwargs: Any) -> None:
        """Conta uma chamada ao modelo de chat."""
        with self.lock:
            self.model_calls += 1

    def on_tool_start(self, serialized: dict[str, Any], input_str: str, **kwargs: Any) -> None:
        """Conta uma busca no cardápio."""
        with self.lock:
            self.tool_calls += 1
