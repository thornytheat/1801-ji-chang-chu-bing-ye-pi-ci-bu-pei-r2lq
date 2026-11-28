import pytest
from glycol_watch.workflow import Session

@pytest.fixture(scope='session')
def session():
    return Session()
