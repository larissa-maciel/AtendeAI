from typing import Annotated

from fastapi import Query

from schemas.pagination import PageParams

PageQuery = Annotated[PageParams, Query()]
