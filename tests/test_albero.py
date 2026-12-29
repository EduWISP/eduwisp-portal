# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Scuola con l'interfaccia ad albero (ADR-0044, passo 3): stessi confini del portale."""

import pytest
from eduwisp_audit.models import Action, AuditEvent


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
    # La famiglia vede solo «I miei figli», niente della scuola.
    html = client.get("/scuola/").content.decode()
    assert "I miei figli" in html and "Riepilogo" not in html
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
    from eduwisp_wellbeing import sos

    sos.lancia(scuola["figlio"], [])
    client.force_login(scuola["preside"])
    html = client.get("/scuola/sos/").content.decode()
    assert "Rossi Anna" in html and "Attivo" in html
    assert AuditEvent.objects.filter(action=Action.SOS_VIEW).exists()
    # Il genitore non entra nella scuola ad albero.
    client.force_login(scuola["genitore"])
    assert client.get("/scuola/sos/").status_code == 404


@pytest.mark.django_db
def test_famiglia_nella_scuola_ad_albero(client, scuola):
    from eduwisp_apps.models import AppRequest

    r = AppRequest.objects.create(
        organization=scuola["org"],
        student=scuola["figlio"],
        school_class=scuola["c1a"],
        identifier="org.example.dizionario",
        name="Dizionario di latino",
    )
    client.force_login(scuola["genitore"])
    html = client.get("/scuola/").content.decode()
    assert "I miei figli" in html and "Rossi Anna" in html and "Bianchi Luca" not in html
    f = scuola["figlio"].pk
    for s in ("", "richieste/", "segnalazioni/"):
        assert client.get(f"/scuola/figlio/{f}/{s}").status_code == 200
    # Il figlio di un'altra famiglia non esiste, e il tentativo resta registrato.
    assert client.get(f"/scuola/figlio/{scuola['altro'].pk}/").status_code == 404
    assert AuditEvent.objects.filter(action=Action.ACCESS_DENIED).exists()
    # Le schede della scuola non sono per la famiglia.
    assert client.get("/scuola/dispositivi/").status_code == 404
    assert client.get(f"/scuola/classe/{scuola['c1a'].pk}/").status_code == 404
    # Parere dalla scuola ad albero: si torna alla stessa pagina.
    pagina = f"/scuola/richieste/{r.pk}/"
    assert "Do parere favorevole" in client.get(pagina).content.decode()
    risposta = client.post(
        f"/richieste/{r.pk}/", {"azione": "parere", "motivo": "Serve per latino", "torna": pagina}
    )
    assert risposta.status_code == 302 and risposta.url == pagina
    assert r.opinions.count() == 1
    # Un ritorno verso fuori non è seguito.
    fuori = client.post(
        f"/richieste/{r.pk}/", {"azione": "parere", "motivo": "x", "torna": "//esempio.invalid/"}
    )
    assert fuori.url == f"/scuola/richieste/{r.pk}/"


@pytest.mark.django_db
def test_segnalazione_della_famiglia_dalla_scuola_ad_albero(client, scuola):
    client.force_login(scuola["genitore"])
    f = scuola["figlio"].pk
    torna = f"/scuola/figlio/{f}/segnalazioni/"
    r = client.post(
        f"/famiglia/{f}/segnala/",
        {"tipo": "bullismo", "testo": "Prese in giro in chat", "torna": torna},
    )
    assert r.status_code == 302 and r.url == torna
    assert "Bullismo" in client.get(torna).content.decode()


@pytest.mark.django_db
def test_docente_decide_dalla_scuola_ad_albero(client, scuola):
    from eduwisp_apps.models import AppRequest, RequestStatus

    r = AppRequest.objects.create(
        organization=scuola["org"],
        student=scuola["figlio"],
        school_class=scuola["c1a"],
        identifier="org.example.atlante",
        name="Atlante",
    )
    client.force_login(scuola["docente"])
    pagina = f"/scuola/richieste/{r.pk}/"
    assert "Approva per questo studente" in client.get(pagina).content.decode()
    client.post(f"/richieste/{r.pk}/", {"azione": "approva", "motivo": "Utile", "torna": pagina})
    r.refresh_from_db()
    assert r.status == RequestStatus.APPROVATA


@pytest.mark.django_db
def test_ricerca_solo_nel_proprio_ambito(client, scuola):
    client.force_login(scuola["docente"])
    html = client.get("/scuola/cerca/?q=ross").content.decode()
    assert "Rossi Anna" in html
    # Bianchi Luca è nella 1B, che il docente non ha.
    assert "Bianchi" not in client.get("/scuola/cerca/?q=bianchi").content.decode()
    client.force_login(scuola["preside"])
    assert "Bianchi Luca" in client.get("/scuola/cerca/?q=bianchi").content.decode()
    assert "Classe 1ª B" in client.get("/scuola/cerca/?q=1b").content.decode()
    client.force_login(scuola["genitore"])
    assert client.get("/scuola/cerca/?q=ross").status_code == 404
