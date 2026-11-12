from __future__ import annotations

from typing import Any

from app.services.azure_devops_errors import AzureDevOpsConfigError
from app.services.csv_parser import normalize_name


def identity_from_directory_item(item: dict[str, Any]) -> dict[str, str | None]:
    display = str(item.get("displayName") or item.get("providerDisplayName") or "").strip()
    unique = str(item.get("uniqueName") or "").strip() or None
    identity_id = str(item.get("id") or "").strip() or None
    return {
        "id": identity_id,
        "display_name": display,
        "unique_name": unique,
    }


def wiql_literal_from_identity(identity: dict[str, str | None]) -> str:
    display = (identity.get("display_name") or "").strip()
    if not display:
        raise AzureDevOpsConfigError(
            "Identidade Azure sem nome de exibição — não é possível montar o filtro WIQL."
        )
    return display


def pick_unique_identity_match(
    people: list[dict[str, str | None]],
    *,
    panel_name: str,
    existing_unique_name: str | None = None,
) -> dict[str, str | None]:
    if existing_unique_name and existing_unique_name.strip():
        key = normalize_name(existing_unique_name)
        matches = [p for p in people if p.get("unique_name") and normalize_name(p["unique_name"]) == key]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise AzureDevOpsConfigError(
                f"Identidade Azure ambígua para {existing_unique_name.strip()}."
            )

    panel_key = normalize_name(panel_name)
    by_name = [
        p
        for p in people
        if p.get("display_name") and normalize_name(p["display_name"]) == panel_key
    ]
    if len(by_name) == 1:
        return by_name[0]

    with_unique = [p for p in people if p.get("unique_name")]
    if len(with_unique) == 1:
        return with_unique[0]

    if len(people) == 0:
        raise AzureDevOpsConfigError(
            f"Nenhuma identidade Azure encontrada para «{panel_name.strip()}». "
            "Verifique o PAT e o nome no Azure DevOps."
        )
    raise AzureDevOpsConfigError(
        f"Várias identidades Azure encontradas para «{panel_name.strip()}». "
        "Ajuste o cadastro ou valide manualmente pelo uniqueName."
    )
