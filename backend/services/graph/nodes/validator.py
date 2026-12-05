import time
from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from core.exceptions import LLMUnavailableError
from services.graph.agents import ValidatorAgent, Verdict
from services.graph.limits import MAX_ATTEMPTS
from services.graph.prompts import render_feedback_message
from services.graph.schemas import ValidationResult
from services.graph.state import GraphState
from services.graph.utils.run_log import log_event, log_run_failed

EMPTY_DRAFT_FEEDBACK = "A resposta veio vazia. Escreva uma resposta ao cliente."


def verdict_decision(verdict: Verdict) -> str:
    """Decisão que vai para a trilha: aprovado, reprovado pelo conteúdo ou sem conclusão por formato."""
    if verdict.result.respect:
        return "approved"
    return "rejected" if verdict.conclusive else "inconclusive"


def verdict_blocks(result: ValidationResult) -> list[str]:
    """Blocos de conteúdo do veredito: cada violação e, por fim, o feedback."""
    blocks = [f"violation: {violation}" for violation in result.violations]
    if result.feedback:
        blocks.append(f"feedback: {result.feedback}")
    return blocks


def make_validator_node(agent: ValidatorAgent) -> Callable[[GraphState], dict[str, Any]]:
    """Cria o nó do validador, que aprova o rascunho ou o devolve ao assistente com feedback.

    O veredito é normalizado antes de ser guardado em `validation`: um
    `respect` verdadeiro que ainda lista violações vira falso, o lado seguro.
    A aresta condicional do grafo lê esse `respect`. Reprovada, o rascunho e o
    feedback entram na conversa do estado, para o assistente corrigir na
    próxima tentativa; eles existem só nesta execução e nunca são gravados
    nem devolvidos ao cliente.
    """

    def validator_node(state: GraphState) -> dict[str, Any]:
        """Valida o rascunho atual, registra o veredito na trilha e atualiza a contagem de tentativas.

        O rascunho vazio é reprovado sem chamar o modelo. A falha da Groq é
        registrada aqui, com a tentativa, e segue para virar `503`.
        """
        draft = state["draft"]
        attempt = state["attempt"] + 1
        log_event("node_started", node="validator", attempt=attempt)
        started = time.perf_counter()
        if draft:
            try:
                verdict = agent.validate(draft, state["restrictions"], state["dishes"])
            except LLMUnavailableError as error:
                log_run_failed("validator", attempt, error)
                raise
        else:
            verdict = Verdict(ValidationResult(respect=False, feedback=EMPTY_DRAFT_FEEDBACK, violations=[]))
        result = verdict.result
        if result.violations and result.respect:
            result = result.model_copy(update={"respect": False})
            verdict = Verdict(result, verdict.conclusive)
        log_event(
            "verdict",
            blocks=verdict_blocks(result),
            attempt=attempt,
            decision=verdict_decision(verdict),
            seconds=time.perf_counter() - started,
            violations=len(result.violations),
            empty_draft=not draft,
        )
        if result.respect:
            return {"validation": result, "attempt": attempt, "final_answer": draft}
        update: dict[str, Any] = {"validation": result, "attempt": attempt}
        if attempt < MAX_ATTEMPTS:
            correction: list = [
                HumanMessage(content=render_feedback_message(result.feedback, result.violations))
            ]
            if draft:
                correction.insert(0, AIMessage(content=draft))
            update["messages"] = correction
        return update

    return validator_node
