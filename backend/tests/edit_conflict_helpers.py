"""Batch B checkpoint: shared assertion for Studio record saves that accept
an optional `expectedUpdatedAt` (app/services/edit_conflicts.py)."""


def assert_edit_conflict_protected(client, headers, url, first_payload, stale_payload, loaded_version, read_back, version_key="updated_at"):
    """`first_payload` saved with the loaded version wins; `stale_payload`
    sent with the same (now old) version is refused with 409 and changes
    nothing; a save without a version (older clients) still works; a
    malformed version is a 422."""
    first = client.put(url, json={**first_payload, "expectedUpdatedAt": loaded_version}, headers=headers)
    assert first.status_code == 200, first.get_json()
    after_first = read_back()
    stale = client.put(url, json={**stale_payload, "expectedUpdatedAt": loaded_version}, headers=headers)
    assert stale.status_code == 409, stale.get_json()
    body = stale.get_json()["error"]
    assert body["code"] == "edit_conflict" and body["details"]["currentUpdatedAt"]
    assert read_back() == after_first  # the newer save survived
    current = first.get_json()["data"][version_key]
    assert client.put(url, json={**stale_payload, "expectedUpdatedAt": current}, headers=headers).status_code == 200
    assert client.put(url, json=first_payload, headers=headers).status_code == 200  # no token: older clients
    assert client.put(url, json={**first_payload, "expectedUpdatedAt": "yesterday"}, headers=headers).status_code == 422
