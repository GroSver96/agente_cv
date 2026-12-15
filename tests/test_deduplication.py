from app.services.deduplicator import canonicalize_url, compute_url_hash


def test_canonicalize_url_strips_tracking_params_and_slashes() -> None:
    url_a = "https://www.trabajopolis.bo/oferta/dev-python/?utm_source=linkedin&utm_medium=email#top"
    url_b = "HTTPS://WWW.TRABAJOPOLIS.BO/oferta/dev-python"

    canon_a = canonicalize_url(url_a)
    canon_b = canonicalize_url(url_b)

    assert canon_a == "https://www.trabajopolis.bo/oferta/dev-python"
    assert canon_a == canon_b
    assert compute_url_hash(canon_a) == compute_url_hash(canon_b)
