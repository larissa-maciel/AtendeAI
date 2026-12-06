import argparse
import sys
from collections.abc import Sequence

from core.settings import settings
from data.database import Base, SessionLocal, engine
from scripts.demo.seed import DEMO_RESTAURANT_NAME, render_demo_config, seed_restaurant
from services.ingestion.rag import DishIndexStore, build_embeddings


def main(argv: Sequence[str] | None = None) -> int:
    """Prepara a Cantina da Nonna da demonstração e imprime a configuração da página na saída padrão.

    A saída padrão recebe só o JavaScript, para poder ser redirecionada direto
    para `widget/demo/demo-config.js`; o andamento vai para a saída de erro.
    """
    parser = argparse.ArgumentParser(
        description="Cria ou atualiza o restaurante da demonstração do widget e imprime o demo-config.js."
    )
    parser.add_argument(
        "--api-url",
        default="http://localhost:8000",
        help="Endereço da API que o navegador da demonstração vai chamar (padrão: http://localhost:8000).",
    )
    args = parser.parse_args(argv)
    Base.metadata.create_all(bind=engine)
    print("Carregando o modelo de embedding...", file=sys.stderr)
    store = DishIndexStore(settings.indexes_dir, build_embeddings())
    with SessionLocal() as db:
        restaurant = seed_restaurant(db, store)
        print(f"{DEMO_RESTAURANT_NAME} pronta: restaurante {restaurant.id}, cardápio indexado.", file=sys.stderr)
        sys.stdout.write(render_demo_config(restaurant, args.api_url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
