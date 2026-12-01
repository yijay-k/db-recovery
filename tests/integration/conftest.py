import pymysql
import pytest
from pymongo.errors import PyMongoError

from dbrecovery.config import TEST_DATABASE, ConfigError, load_mongo_config, load_mysql_config

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def mongo_cfg():
    from dbrecovery.engines.mongo.client import connect

    try:
        cfg = load_mongo_config().with_database(TEST_DATABASE)
        with connect(cfg) as client:
            client.admin.command("ping")
    except (ConfigError, PyMongoError) as exc:
        pytest.skip(f"MongoDB not available: {exc}")
    return cfg


@pytest.fixture(scope="session")
def mysql_cfg():
    from dbrecovery.engines.mysql.client import connect

    try:
        cfg = load_mysql_config().with_database(TEST_DATABASE)
        connect(cfg).close()
    except (ConfigError, pymysql.MySQLError, OSError) as exc:
        pytest.skip(f"MySQL not available (run `make mysql-setup`): {exc}")
    return cfg


@pytest.fixture
def work_dir(tmp_path):
    return tmp_path
