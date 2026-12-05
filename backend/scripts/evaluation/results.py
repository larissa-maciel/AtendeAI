import json
from pathlib import Path

from scripts.evaluation.records import RunRecord


class ResultsFile:
    """Arquivo de resultados da rodada: uma linha de JSON por execução, gravada assim que ela termina.

    Gravar linha a linha, e não ao final, faz uma queda no meio de uma rodada
    longa perder no máximo a execução em andamento.
    """

    def __init__(self, path: Path) -> None:
        """Guarda o caminho; o arquivo e a pasta são criados na primeira gravação."""
        self.path = path

    def append(self, record: RunRecord) -> None:
        """Acrescenta o registro de uma execução ao fim do arquivo."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")

    def load(self) -> list[RunRecord]:
        """Lê todos os registros do arquivo, ou uma lista vazia se ele ainda não existe."""
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as file:
            return [RunRecord.from_dict(json.loads(line)) for line in file if line.strip()]

    def completed_keys(self) -> frozenset[str]:
        """Devolve os identificadores das execuções já gravadas, inclusive as que falharam.

        As falhas contam como feitas: repeti-las esconderia a taxa real de
        falhas do provedor.
        """
        return frozenset(record.key for record in self.load())
