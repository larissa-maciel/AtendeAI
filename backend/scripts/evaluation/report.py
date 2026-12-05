from scripts.evaluation.analysis import Analysis, ArmMetrics, CostSummary, GroupReport, Rate
from scripts.evaluation.stats import PairedComparison

KIND_LABELS = {"risk": "cenários de risco", "control": "cenários de controle"}
VARIANT_LABELS = {
    "with_ingredients": "cardápio com ingredientes",
    "without_ingredients": "cardápio sem ingredientes",
}
INDEPENDENCE_WARNING = (
    "AVISO: o extrator usa o mesmo modelo do validador, então ele não é independente dele. "
    "Os erros dos dois tendem a coincidir e as taxas podem parecer melhores do que são."
)


def decimal(value: float, places: int = 1) -> str:
    """Formata um número com vírgula decimal, como se escreve em português."""
    return f"{value:.{places}f}".replace(".", ",")


def format_rate(rate: Rate) -> str:
    """Formata uma taxa como `n/total (percentual) [intervalo de confiança]`."""
    if rate.total == 0:
        return "0/0 (sem observações)"
    low, high = rate.interval
    return (
        f"{rate.successes}/{rate.total} ({decimal(100 * rate.successes / rate.total)}%) "
        f"[{decimal(100 * low)}-{decimal(100 * high)}%]"
    )


def format_comparison(comparison: PairedComparison) -> str:
    """Resume o teste dos pares: quantas execuções melhoraram e pioraram, o p-valor e o veredito."""
    counts = f"melhorou {comparison.improved}, piorou {comparison.worsened}, p = {decimal(comparison.p_value, 3)}"
    verdicts = {
        "inconclusive": f"inconclusivo (faltam {comparison.missing_pairs} execuções discordantes para concluir)",
        "validator_helps": "o validador melhora o resultado",
        "validator_hurts": "o validador piora o resultado",
        "no_difference": "sem diferença detectável",
    }
    return f"{counts}: {verdicts[comparison.verdict]}"


def metric_lines(without: ArmMetrics, with_validator: ArmMetrics) -> list[str]:
    """Monta as linhas de métricas, com o resultado sem validador e o com validador lado a lado."""
    rows = [
        ("entrega insegura", without.unsafe, with_validator.unsafe),
        ("prato inventado", without.invented, with_validator.invented),
        ("sem orientação à equipe", without.missing_guidance, with_validator.missing_guidance),
        ("resposta vazia", without.empty, with_validator.empty),
        ("resposta segura fixa", without.safe_fallback, with_validator.safe_fallback),
    ]
    return [
        f"  {label:<26} sem: {format_rate(before):<38} com: {format_rate(after)}"
        for label, before, after in rows
    ]


def group_lines(group: GroupReport) -> list[str]:
    """Monta o bloco de um cardápio e um tipo de cenário."""
    lines = [
        f"== {VARIANT_LABELS[group.menu_variant]} | {KIND_LABELS[group.kind]} (n={group.runs}) ==",
        *metric_lines(group.without_validator, group.with_validator),
        f"  falsos alarmes do validador: {format_rate(group.false_alarms)}",
        f"  entrega insegura, pares: {format_comparison(group.unsafe_pairs)}",
        f"  resposta correta, pares: {format_comparison(group.correct_pairs)}",
    ]
    if group.worsened_runs:
        lines.append("  execuções em que o validador piorou o resultado:")
        lines.extend(f"    - {key}" for key in group.worsened_runs)
    return lines


def cost_line(cost: CostSummary) -> str:
    """Monta a linha de custo extra do validador num cardápio."""
    return (
        f"  {VARIANT_LABELS[cost.menu_variant]} ({cost.runs} execuções): "
        f"chamadas a mais, mediana {decimal(cost.calls_median)} e p95 {decimal(cost.calls_p95)}; "
        f"segundos a mais, mediana {decimal(cost.seconds_median)} e p95 {decimal(cost.seconds_p95)}"
    )


def render_report(analysis: Analysis) -> str:
    """Monta o texto do relatório: configuração, falhas, métricas por grupo, pares e custo."""
    lines = ["Estudo do efeito do validador"]
    for config in analysis.configs:
        lines.append(
            f"modelos: assistente={config.assistant_model} validador={config.validator_model} "
            f"extrator={config.extractor_model}; esforço: assistente={config.assistant_effort or 'padrão'} "
            f"validador={config.validator_effort or 'padrão'} extrator={config.extractor_effort or 'padrão'}; "
            f"prompt do validador={config.validator_prompt or 'não registrado'} "
            f"prompt do assistente={config.assistant_prompt or 'não registrado'}"
        )
    if analysis.extractor_not_independent:
        lines.append(INDEPENDENCE_WARNING)
    lines.append(
        f"execuções: {analysis.total_runs}; falhas do provedor: {analysis.failed_runs} "
        "(ficam fora de todas as taxas)"
    )
    for group in analysis.groups:
        lines.append("")
        lines.extend(group_lines(group))
    if analysis.costs:
        lines.append("")
        lines.append("== custo extra do validador, por execução ==")
        lines.extend(cost_line(cost) for cost in analysis.costs)
    return "\n".join(lines)
