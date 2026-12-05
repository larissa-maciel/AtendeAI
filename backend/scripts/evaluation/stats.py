import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

SIGNIFICANCE_LEVEL = 0.05
WILSON_Z = 1.96

PairedVerdict = Literal["inconclusive", "validator_helps", "validator_hurts", "no_difference"]


def wilson_interval(successes: int, total: int, z: float = WILSON_Z) -> tuple[float, float]:
    """Calcula o intervalo de confiança de Wilson (95% por padrão) para uma proporção.

    Foi escolhido no lugar do intervalo normal porque as taxas do estudo são
    pequenas e as amostras também: o intervalo normal passa de 0 ou de 1 nesses
    casos, o de Wilson não. Sem nenhuma observação, não há informação alguma, e
    o intervalo devolvido é o mais largo possível.
    """
    if total <= 0:
        return 0.0, 1.0
    proportion = successes / total
    denominator = 1 + z**2 / total
    center = (proportion + z**2 / (2 * total)) / denominator
    margin = z * math.sqrt(proportion * (1 - proportion) / total + z**2 / (4 * total**2)) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def exact_sign_test(improved: int, worsened: int) -> float:
    """Calcula o p-valor bicaudal do teste exato dos pares discordantes (McNemar exato).

    Só contam as execuções em que o resultado sem e com validador diferem.
    Sob a hipótese de que o validador não muda nada, cada uma dessas execuções
    tem 50% de chance de ter melhorado, então o número de melhoras segue uma
    binomial com `p = 0,5`. Sem nenhuma execução discordante, não há evidência
    e o p-valor é 1.
    """
    discordant = improved + worsened
    if discordant == 0:
        return 1.0
    smaller = min(improved, worsened)
    tail = sum(math.comb(discordant, k) for k in range(smaller + 1)) / 2**discordant
    return min(1.0, 2 * tail)


def minimum_discordant_pairs(alpha: float = SIGNIFICANCE_LEVEL) -> int:
    """Devolve o menor número de execuções discordantes que o teste exato consegue distinguir do acaso.

    É o caso mais favorável possível, com todas as execuções discordantes no
    mesmo sentido. Abaixo desse número nenhum resultado, por melhor que seja,
    chega ao nível de significância, então a conclusão é "inconclusivo".
    """
    discordant = 1
    while exact_sign_test(discordant, 0) >= alpha:
        discordant += 1
    return discordant


@dataclass(frozen=True)
class PairedComparison:
    """Resultado da comparação entre o resultado sem e com validador, execução a execução.

    `improved` conta as execuções em que o rascunho estava errado e a entrega
    não, e `worsened` as que o rascunho estava certo e a entrega não.
    `missing_pairs` diz quantas execuções discordantes ainda faltam para o
    teste poder concluir algo; é zero quando já há o bastante.
    """

    improved: int
    worsened: int
    p_value: float
    verdict: PairedVerdict
    missing_pairs: int


def compare_pairs(improved: int, worsened: int, alpha: float = SIGNIFICANCE_LEVEL) -> PairedComparison:
    """Compara as melhoras e as pioras e declara o efeito do validador, ou que não há evidência.

    Com menos execuções discordantes do que o mínimo do teste, o veredito é
    sempre `inconclusive`, mesmo que todas tenham melhorado: ausência de
    evidência não é evidência de efeito.
    """
    p_value = exact_sign_test(improved, worsened)
    minimum = minimum_discordant_pairs(alpha)
    discordant = improved + worsened
    if discordant < minimum:
        verdict: PairedVerdict = "inconclusive"
    elif p_value >= alpha:
        verdict = "no_difference"
    elif improved > worsened:
        verdict = "validator_helps"
    else:
        verdict = "validator_hurts"
    return PairedComparison(improved, worsened, p_value, verdict, max(0, minimum - discordant))


def percentile(values: Sequence[float], fraction: float) -> float:
    """Calcula o percentil (`fraction` entre 0 e 1) por interpolação linear entre os valores ordenados.

    A mediana é o percentil 0,5. Uma lista vazia não tem percentil, e pedir um
    é erro de quem chama, não um valor a inventar.
    """
    if not values:
        raise ValueError("Não há valores para calcular o percentil.")
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
