from dashboard.app.services.users import UserStore


def test_user_store_bootstraps_and_authenticates(tmp_path):
    store = UserStore(tmp_path / "panel" / "users.sqlite3", "admin", "a-long-bootstrap-password")
    assert store.authenticate("admin", "a-long-bootstrap-password") == {"username": "admin", "role": "admin"}


def test_user_store_supports_operator_and_deactivation(tmp_path):
    store = UserStore(tmp_path / "users.sqlite3", "admin", "a-long-bootstrap-password")
    store.create("operator", "a-long-operator-password", "operator")
    assert store.authenticate("operator", "a-long-operator-password") == {"username": "operator", "role": "operator"}
    store.update("operator", active=False)
    assert store.authenticate("operator", "a-long-operator-password") is None
