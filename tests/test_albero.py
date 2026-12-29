# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Scuola con l'interfaccia ad albero (ADR-0044, passo 3): stessi confini del portale."""

import pytest


@pytest.mark.django_db
def test_il_dirigente_vede_tutto_l_istituto(client, scuola):
    client.force_login(scuola["preside"])
    r = client.get("/scuola/")
    assert r.status_code == 200
    html = r.content.decode()
    assert "Liceo Fittizio" in html and "1ª A" in html and "1ª B" in html
    assert "Attività recenti" in html
    assert client.get(f"/scuola/classe/{scuola['c1b'].pk}/").status_code == 200
    assert client.get("/scuola/dispositivi/").status_code == 200
    # Solo il frammento centrale quando lo chiede albero.js.
    f = client.get(f"/scuola/classe/{scuola['c1a'].pk}/app/", HTTP_X_FRAMMENTO="1")
    assert f.status_code == 200 and "Attività recenti" not in f.content.decode()


@pytest.mark.django_db
def test_il_docente_vede_solo_le_sue_classi(client, scuola):
    client.force_login(scuola["docente"])
    html = client.get("/scuola/").content.decode()
    assert "1ª A" in html and "1ª B" not in html
    assert "Rossi Anna" in client.get(f"/scuola/classe/{scuola['c1a'].pk}/").content.decode()
    assert client.get(f"/scuola/classe/{scuola['c1b'].pk}/").status_code == 404
    assert client.get(f"/scuola/classe/{scuola['c1b'].pk}/dispositivi/").status_code == 404


@pytest.mark.django_db
def test_genitore_e_sconosciuti_restano_fuori(client, scuola):
    assert client.get("/scuola/").status_code == 302  # accesso
    client.force_login(scuola["genitore"])
    assert client.get("/scuola/").status_code == 404
    assert client.get(f"/scuola/classe/{scuola['c1a'].pk}/").status_code == 404


@pytest.mark.django_db
def test_schede_e_plessi_inesistenti(client, scuola):
    client.force_login(scuola["preside"])
    assert client.get("/scuola/qualcosa/").status_code == 404
    assert client.get("/scuola/plesso/99999/").status_code == 404
    assert client.get(f"/scuola/classe/{scuola['c1a'].pk}/segreti/").status_code == 404
