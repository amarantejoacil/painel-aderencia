from app.services.activity_merge_key import activity_merge_key


def test_merge_key_differs_by_organization() -> None:
    a = activity_merge_key("123", azure_organization="NucleoIA", azure_team_project="Hannah")
    b = activity_merge_key("123", azure_organization="DAPI", azure_team_project="Hannah")
    assert a != b


def test_merge_key_legacy_task_id_only() -> None:
    assert activity_merge_key("99") == "99"


def test_merge_key_same_origin_stable() -> None:
    key = activity_merge_key("42", azure_organization="NucleoIA", azure_team_project="IA")
    assert key == "NucleoIA::IA::42"
