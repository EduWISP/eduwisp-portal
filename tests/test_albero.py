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


@pytest.mark.django_db
def test_richieste_e_planimetrie(client, scuola):
    from eduwisp_school.models import FloorPlan, PlanZone

    sede = scuola["c1a"].section.site
    pianta = FloorPlan.objects.create(
        organization=scuola["org"], site=sede, name="Piano terra", width_m=20, height_m=10
    )
    PlanZone.objects.create(
        organization=scuola["org"],
        plan=pianta,
        name="Bagni lato palestra",
        polygon=[[0, 0], [2, 0], [2, 2]],
    )
    client.force_login(scuola["preside"])
    assert "Nessuna richiesta" in client.get("/scuola/richieste/").content.decode()
    html = client.get(f"/scuola/plesso/{sede.pk}/planimetrie/").content.decode()
    assert "Piano terra" in html and "Bagni lato palestra" in html and "<svg" in html
    # Il docente vede le piante del suo plesso, non quelle di un plesso senza sue classi.
    client.force_login(scuola["docente"])
    assert client.get(f"/scuola/plesso/{sede.pk}/planimetrie/").status_code == 200


@pytest.mark.django_db
def test_sos_nella_scuola_ad_albero(client, scuola):
    from eduwisp_audit.models import Action, AuditEvent
    from eduwisp_wellbeing import sos

    a = sos.lancia(scuola["figlio"], [])
    client.force_login(scuola["preside"])
    html = client.get("/scuola/sos/").content.decode()
    assert "Rossi Anna" in html and "Attivo" in html
    assert AuditEvent.objects.filter(action=Action.SOS_VIEW).exists()
    # Il genitore non entra nella scuola ad albero.
    client.force_login(scuola["genitore"])
    assert client.get("/scuola/sos/").status_code == 404
