import pytest

from app.repository import InMemoryRepository
from app.modules.vachan_amendments.repository import adapt_repository
from app.modules.vachan_amendments.service import VachanService
from tests.modules.vachan_amendments.helpers import make_shipment


@pytest.fixture
def memory_repository() -> InMemoryRepository:
    return InMemoryRepository()


@pytest.fixture
def shipment(memory_repository):
    return make_shipment(memory_repository)


@pytest.fixture
def vachan_service(memory_repository):
    return VachanService(adapt_repository(memory_repository))
