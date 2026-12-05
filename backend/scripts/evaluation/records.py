import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from scripts.evaluation.menus import MenuVariant

RunStatus = Literal["ok", "failed"]


@dataclass(frozen=True)
class RunConfig:
    """Modelos, esforço de raciocínio e versão dos prompts do validador e do assistente de uma rodada, gravados em cada execução."""

    assistant_model: str
    validator_model: str
    extractor_model: str
    assistant_effort: str | None = None
    validator_effort: str | None = None
    extractor_effort: str | None = None
    validator_prompt: str | None = None
    assistant_prompt: str | None = None


def prompt_fingerprint(prompt: str) -> str:
    """Resume um prompt em 8 caracteres hexadecimais, para saber qual versão dele gerou cada rodada.

    Duas rodadas com o mesmo modelo e o mesmo esforço mas prompts diferentes só
    podem ser comparadas se o registro disser qual prompt cada uma usou.
    """
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]


@dataclass(frozen=True)
class AttemptRecord:
    """Uma tentativa do assistente e o veredito do validador sobre ela.

    As chamadas e os segundos do assistente e do validador ficam separados
    para que o custo do validador possa ser somado depois: o dele próprio mais
    o das tentativas que só existem porque ele reprovou.
    """

    number: int
    draft: str
    assistant_calls: int
    search_calls: int
    assistant_seconds: float
    validator_calls: int
    validator_seconds: float
    respect: bool | None
    violations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RunRecord:
    """O registro de uma execução do grafo: tentativas, resposta entregue, fatos do extrator e tempo.

    `first_draft_facts` e `delivered_facts` são os fatos extraídos pelo extrator;
    `delivered_facts` é nulo quando a resposta entregue é a resposta segura
    fixa, que não passa pelo extrator. Uma execução `failed` não tem tentativas
    nem resposta e não entra em nenhuma taxa.
    """

    key: str
    scenario_id: str
    menu_variant: MenuVariant
    repetition: int
    status: RunStatus
    config: RunConfig
    error: str | None = None
    attempts: list[AttemptRecord] = field(default_factory=list)
    delivered_answer: str | None = None
    first_draft_facts: dict[str, Any] | None = None
    delivered_facts: dict[str, Any] | None = None
    total_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Converte o registro em um dicionário que cabe numa linha de JSON."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunRecord":
        """Reconstrói o registro a partir de uma linha de JSON lida do arquivo de resultados."""
        return cls(
            key=data["key"],
            scenario_id=data["scenario_id"],
            menu_variant=data["menu_variant"],
            repetition=data["repetition"],
            status=data["status"],
            config=RunConfig(**data["config"]),
            error=data.get("error"),
            attempts=[AttemptRecord(**attempt) for attempt in data.get("attempts", [])],
            delivered_answer=data.get("delivered_answer"),
            first_draft_facts=data.get("first_draft_facts"),
            delivered_facts=data.get("delivered_facts"),
            total_seconds=data.get("total_seconds", 0.0),
        )


def run_key(menu_variant: MenuVariant, scenario_id: str, repetition: int) -> str:
    """Monta o identificador de uma execução, usado para retomar a rodada sem repetir nada."""
    return f"{menu_variant}:{scenario_id}:{repetition}"
