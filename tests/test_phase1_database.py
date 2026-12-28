import pytest

from app.database import DatabaseVersionError, require_server_version


@pytest.mark.parametrize("version", [170009, 170011, 180000])
def test_refuses_unqualified_server(version):
    with pytest.raises(DatabaseVersionError, match="17.12"):
        require_server_version(version)


@pytest.mark.parametrize("version", [170012, 170013])
def test_accepts_qualified_server(version):
    require_server_version(version)
