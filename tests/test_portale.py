# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
import pytest
from eduwisp_audit.models import Action, AuditEvent
from eduwisp_users.models import Organization

pytestmark = pytest.mark.django_db


def test_anonimo_va_all_accesso(client):
    r = client.get("/")
    assert r.status_code == 302 and r.url.startswith("/accedi/")


def test_amministratore_vede_tutti_gli_istituti(client, scuola, admin_user):
    Organization.objects.create(name="Istituto Due", slug="due")
    client.force_login(admin_user)
    r = client.get("/", follow=True)
    testo = r.content.decode()
    assert "Amministrazione della piattaforma" in testo
    assert "Liceo Fittizio" in testo and "Istituto Due" in testo
    assert "Aggiungi un istituto" in testo and "Vedi come" in testo


def test_area_amministrazione_nascosta_agli_altri(client, scuola):
    client.force_login(scuola["preside"])
    assert client.get("/amministrazione/").status_code == 404
    assert client.get("/vedi-come/").status_code == 404
    assert "Vedi come" not in client.get("/scuola/").content.decode()


def test_preside_vede_tutto_l_istituto(client, scuola):
    client.force_login(scuola["preside"])
    r = client.get("/", follow=True)
    assert r.request["PATH_INFO"] == "/scuola/"
    assert client.get(f"/scuola/classe/{scuola['c1b'].pk}/app/").status_code == 200


def test_docente_vede_solo_le_sue_classi(client, scuola):
    client.force_login(scuola["docente"])
    testo = client.get("/scuola/").content.decode()
    assert "Matematica" in testo
    assert f"/classe/{scuola['c1a'].pk}/" in testo
    assert f"/classe/{scuola['c1b'].pk}/" not in testo
    assert "Rossi Anna" in client.get(f"/scuola/classe/{scuola['c1a'].pk}/").content.decode()
    assert client.get(f"/scuola/classe/{scuola['c1b'].pk}/app/").status_code == 404
    assert AuditEvent.objects.filter(action=Action.ACCESS_DENIED).count() == 1
    assert client.get("/preside/").status_code == 404


def test_famiglia_vede_solo_il_proprio_figlio(client, scuola):
    client.force_login(scuola["genitore"])
    testo = client.get("/scuola/").content.decode()
    assert "Rossi Anna" in testo and "Bianchi Luca" not in testo
    assert client.get(f"/scuola/classe/{scuola['c1a'].pk}/app/").status_code == 404
    assert client.get("/preside/").status_code == 404


def test_vedi_come_chiede_il_motivo_sui_dati_reali(client, scuola, admin_user):
    client.force_login(admin_user)
    r = client.post("/vedi-come/", {"ruolo": "teacher", "membership": scuola["m_docente"].pk})
    assert r.status_code == 200 and "Indica il motivo" in r.content.decode()
    assert not AuditEvent.objects.exists()


def test_vedi_come_in_sola_lettura_e_registrato(client, scuola, admin_user):
    client.force_login(admin_user)
    r = client.post(
        "/vedi-come/",
        {"ruolo": "teacher", "membership": scuola["m_docente"].pk, "motivo": "assistenza 42"},
    )
    assert r.status_code == 302
    inizio = AuditEvent.objects.get(action=Action.VIEW_AS_START)
    assert inizio.actor == admin_user and inizio.subject == scuola["docente"]
    assert inizio.reason == "assistenza 42"

    testo = client.get("/", follow=True).content.decode()
    assert "Stai vedendo come" in testo and "sola lettura" in testo
    assert f"/classe/{scuola['c1b'].pk}/" not in testo  # vede solo ciò che vede il docente
    assert client.get("/amministrazione/").status_code == 302

    # Nessuna modifica possibile, nemmeno nell'amministrazione di Django
    r = client.post("/school/eduwisp_users/organization/add/", {"name": "X", "slug": "x"})
    assert r.status_code == 403
    assert not Organization.objects.filter(slug="x").exists()

    # Fuori ambito durante la vista: 404 registrato con la persona simulata
    assert client.get(f"/scuola/classe/{scuola['c1b'].pk}/app/").status_code == 404
    negato = AuditEvent.objects.get(action=Action.ACCESS_DENIED)
    assert negato.actor == admin_user and negato.subject == scuola["docente"]

    assert client.post("/vedi-come/esci/").status_code == 302
    fine = AuditEvent.objects.get(action=Action.VIEW_AS_STOP)
    assert "durata_secondi" in fine.details
    assert "Amministrazione della piattaforma" in client.get("/", follow=True).content.decode()


def test_vedi_come_famiglia_nella_demo_senza_motivo(client, scuola, admin_user, settings):
    settings.EDUWISP_ENVIRONMENT_NOTICE = "Ambiente di prova"
    client.force_login(admin_user)
    r = client.post("/vedi-come/", {"ruolo": "guardian", "membership": scuola["m_genitore"].pk})
    assert r.status_code == 302
    testo = client.get("/", follow=True).content.decode()
    assert "Rossi Anna" in testo and "Bianchi Luca" not in testo


def test_uscita_dall_account_chiude_la_vista(client, scuola, admin_user, settings):
    settings.EDUWISP_ENVIRONMENT_NOTICE = "Ambiente di prova"
    client.force_login(admin_user)
    client.post("/vedi-come/", {"ruolo": "school_admin", "membership": scuola["m_preside"].pk})
    assert client.post("/esci/").status_code == 302
    assert AuditEvent.objects.filter(action=Action.VIEW_AS_STOP).count() == 1


def test_chi_ha_piu_ruoli_sceglie(client, scuola):
    from eduwisp_school.models import Guardian
    from eduwisp_users.models import Membership, Role

    docente = scuola["docente"]
    m = Membership.objects.create(
        user=docente,
        organization=Organization.objects.create(name="Altro", slug="altro"),
        role=Role.GUARDIAN,
    )
    client.force_login(docente)
    assert "I miei incarichi" in client.get("/", follow=True).content.decode()
    client.post("/ruolo/", {"membership": m.pk})
    assert "I miei figli" in client.get("/", follow=True).content.decode()
    assert Guardian.objects.filter(user=docente).count() == 0


def test_famiglia_e_figlio_maggiorenne(client, scuola):
    from datetime import date

    figlio = scuola["figlio"]
    figlio.birth_date = date(1982, 1, 1)
    figlio.save()
    client.force_login(scuola["genitore"])
    testo = client.get("/scuola/").content.decode()
    assert "Rossi Anna" in testo and "È maggiorenne" in testo
    assert f"/scuola/figlio/{figlio.pk}/" not in testo
    assert client.get(f"/scuola/figlio/{figlio.pk}/").status_code == 404
    figlio.family_access_granted = True
    figlio.save()
    testo = client.get("/scuola/").content.decode()
    assert f"/scuola/figlio/{figlio.pk}/" in testo and "È maggiorenne" not in testo
    assert "Dispositivi della scuola" in client.get(f"/scuola/figlio/{figlio.pk}/").content.decode()


@pytest.fixture
def catalogo(scuola):
    from eduwisp_apps.models import App, AppRule

    org = scuola["org"]
    firefox = App.objects.create(
        organization=org, name="Browser di prova", identifier="org.example.browser"
    )
    wiki = App.objects.create(
        organization=org, name="Enciclopedia", identifier="org.example.enciclopedia"
    )
    AppRule.objects.create(organization=org, app=firefox, required=True)
    return {"firefox": firefox, "wiki": wiki}


def test_docente_sblocca_e_richiude_un_app(client, scuola, catalogo):
    from eduwisp_apps.models import TemporaryUnlock

    client.force_login(scuola["docente"])
    url = f"/classe/{scuola['c1a'].pk}/"
    testo = client.get(f"/scuola{url}app/").content.decode()
    assert (
        "Browser di prova" in testo
        and "Microsoft Teams" in testo
        and "Sblocca per la lezione" in testo
    )
    r = client.post(url + "sblocca/", {"app": catalogo["wiki"].pk, "minuti": 60}, follow=True)
    assert "Enciclopedia sbloccata per 60 minuti" in r.content.decode()
    s = TemporaryUnlock.objects.get()
    assert s.school_class == scuola["c1a"] and s.teacher == scuola["docente"]
    assert AuditEvent.objects.filter(action=Action.APP_UNLOCK).count() == 1
    r = client.post(f"/sblocco/{s.pk}/termina/", follow=True)
    assert "di nuovo bloccata" in r.content.decode()
    s.refresh_from_db()
    assert s.ended_early_at is not None


def test_docente_non_sblocca_in_altre_classi(client, scuola, catalogo):
    client.force_login(scuola["docente"])
    r = client.post(
        f"/classe/{scuola['c1b'].pk}/sblocca/", {"app": catalogo["wiki"].pk, "minuti": 60}
    )
    assert r.status_code == 404
    assert not AuditEvent.objects.filter(action=Action.APP_UNLOCK).exists()


def test_durata_non_prevista_rifiutata(client, scuola, catalogo):
    from eduwisp_apps.models import TemporaryUnlock

    client.force_login(scuola["docente"])
    client.post(f"/classe/{scuola['c1a'].pk}/sblocca/", {"app": catalogo["wiki"].pk, "minuti": 600})
    assert not TemporaryUnlock.objects.exists()


def test_preside_vede_le_app_ma_non_sblocca(client, scuola, catalogo):
    client.force_login(scuola["preside"])
    testo = client.get(f"/scuola/classe/{scuola['c1a'].pk}/app/").content.decode()
    assert "Browser di prova" in testo and "Sblocca per la lezione" not in testo
    r = client.post(
        f"/classe/{scuola['c1a'].pk}/sblocca/", {"app": catalogo["wiki"].pk, "minuti": 60}
    )
    assert r.status_code == 404


def test_vedi_come_docente_non_sblocca(client, scuola, catalogo, admin_user, settings):
    from eduwisp_apps.models import TemporaryUnlock

    settings.EDUWISP_ENVIRONMENT_NOTICE = "Ambiente di prova"
    client.force_login(admin_user)
    client.post("/vedi-come/", {"ruolo": "teacher", "membership": scuola["m_docente"].pk})
    r = client.post(
        f"/classe/{scuola['c1a'].pk}/sblocca/", {"app": catalogo["wiki"].pk, "minuti": 60}
    )
    assert r.status_code == 403
    assert not TemporaryUnlock.objects.exists()


def test_account_demo_in_sola_lettura(client, scuola, settings):
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    settings.EDUWISP_ENVIRONMENT_NOTICE = "Ambiente di prova"
    demo = get_user_model().objects.create_superuser("demo", password="demo")
    demo.groups.add(Group.objects.create(name="sola-lettura"))
    assert client.login(username="demo", password="demo")
    testo = client.get("/", follow=True).content.decode()
    assert "in sola lettura" in testo and "Amministrazione della piattaforma" in testo
    # Nessuna modifica, nemmeno nell'amministrazione di Django
    r = client.post("/school/eduwisp_users/organization/add/", {"name": "X", "slug": "x"})
    assert r.status_code == 403 and not Organization.objects.filter(slug="x").exists()
    assert client.post("/school/password_change/", {}).status_code == 403
    # Il «vedi come» resta possibile, in sola lettura
    r = client.post("/vedi-come/", {"ruolo": "teacher", "membership": scuola["m_docente"].pk})
    assert r.status_code == 302
    assert "Stai vedendo come" in client.get("/", follow=True).content.decode()
    assert client.post("/vedi-come/esci/").status_code == 302
    assert client.post("/esci/").status_code == 302


def test_pagina_di_accesso_indica_l_utente_demo(client, db, settings):
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    assert "utente <strong>demo</strong>" not in client.get("/accedi/").content.decode()
    demo = get_user_model().objects.create_user("demo", password="demo")
    demo.groups.add(Group.objects.create(name="sola-lettura"))
    assert "utente <strong>demo</strong>" not in client.get("/accedi/").content.decode()
    settings.EDUWISP_ENVIRONMENT_NOTICE = "Ambiente di prova"
    assert "utente <strong>demo</strong>" in client.get("/accedi/").content.decode()


@pytest.fixture
def richiesta_anna(scuola):
    from eduwisp_apps.models import AppRequest

    return AppRequest.objects.create(
        organization=scuola["org"],
        student=scuola["figlio"],
        school_class=scuola["c1a"],
        identifier="org.example.dizionario",
        name="Dizionario di latino",
        note="Per le versioni",
    )


def test_richiesta_parere_della_famiglia_e_decisione_del_docente(client, scuola, richiesta_anna):
    from eduwisp_apps.models import AppRule, RequestStatus

    url = f"/richieste/{richiesta_anna.pk}/"
    client.force_login(scuola["genitore"])
    elenco = client.get(f"/scuola/figlio/{scuola['figlio'].pk}/richieste/").content.decode()
    assert "Dizionario di latino" in elenco
    r = client.post(url, {"azione": "parere", "motivo": "Le serve per latino"}, follow=True)
    assert "Parere registrato" in r.content.decode()
    # La famiglia non decide
    client.post(url, {"azione": "approva", "motivo": "sì"})
    richiesta_anna.refresh_from_db()
    assert richiesta_anna.status == RequestStatus.IN_ATTESA

    client.force_login(scuola["docente"])
    testo = client.get("/", follow=True).content.decode()
    assert 'class="contatore">1<' in testo
    # ADR-0023: chi decide sa che la motivazione la vede anche lo studente
    assert "la vede anche lo studente" in client.get(f"/scuola{url}").content.decode()
    r = client.post(url, {"azione": "approva", "motivo": ""}, follow=True)
    assert "La motivazione è obbligatoria" in r.content.decode()
    r = client.post(url, {"azione": "approva", "motivo": "Utile per le versioni"}, follow=True)
    assert "Decisione registrata" in r.content.decode()
    richiesta_anna.refresh_from_db()
    assert richiesta_anna.status == RequestStatus.APPROVATA
    assert AppRule.objects.filter(student=scuola["figlio"]).exists()

    # Il dirigente vede tutto, con parere e motivazione
    client.force_login(scuola["preside"])
    testo = client.get(f"/scuola{url}").content.decode()
    assert "Le serve per latino" in testo and "Utile per le versioni" in testo


def test_richiesta_fuori_ambito(client, scuola, richiesta_anna):
    from eduwisp_apps.models import AppRequest

    altra = AppRequest.objects.create(
        organization=scuola["org"],
        student=scuola["altro"],
        school_class=scuola["c1b"],
        identifier="org.example.gioco",
    )
    client.force_login(scuola["docente"])
    assert client.get(f"/scuola/richieste/{altra.pk}/").status_code == 404
    client.force_login(scuola["genitore"])
    assert client.get(f"/scuola/richieste/{altra.pk}/").status_code == 404
    assert "org.example.gioco" not in client.get("/scuola/richieste/").content.decode()


def test_preside_vede_ma_non_decide(client, scuola, richiesta_anna):
    from eduwisp_apps.models import RequestStatus

    client.force_login(scuola["preside"])
    url = f"/richieste/{richiesta_anna.pk}/"
    assert "Approva per questo studente" not in client.get(url).content.decode()
    client.post(url, {"azione": "approva", "motivo": "sì"})
    richiesta_anna.refresh_from_db()
    assert richiesta_anna.status == RequestStatus.IN_ATTESA


def test_vedi_come_docente_non_decide(client, scuola, richiesta_anna, admin_user, settings):
    from eduwisp_apps.models import RequestStatus

    settings.EDUWISP_ENVIRONMENT_NOTICE = "Ambiente di prova"
    client.force_login(admin_user)
    client.post("/vedi-come/", {"ruolo": "teacher", "membership": scuola["m_docente"].pk})
    url = f"/richieste/{richiesta_anna.pk}/"
    assert "Dizionario di latino" in client.get(f"/scuola{url}").content.decode()
    assert client.post(url, {"azione": "approva", "motivo": "sì"}).status_code == 403
    richiesta_anna.refresh_from_db()
    assert richiesta_anna.status == RequestStatus.IN_ATTESA


def test_regola_per_studente_non_compare_tra_le_app_della_classe(client, scuola, catalogo):
    from eduwisp_apps.models import App, AppRule

    tts = App.objects.create(
        organization=scuola["org"], name="Sintesi vocale", identifier="org.example.tts"
    )
    AppRule.objects.create(
        organization=scuola["org"], app=tts, student=scuola["figlio"], required=True
    )
    client.force_login(scuola["docente"])
    testo = client.get(f"/scuola/classe/{scuola['c1a'].pk}/app/").content.decode()
    elenco = testo.split('<ul class="elenco">', 1)[1].split("</ul>", 1)[0]
    # Non compare tra le app della classe né come obbligatoria: nessun legame con lo studente
    assert "Sintesi vocale" not in elenco


def test_famiglia_isolata_da_altri_studenti_e_istituti(client, scuola, richiesta_anna):
    """La famiglia vede rigorosamente solo i propri figli (ADR-0018): nessun altro studente,
    nessuna classe, nessun altro istituto, nessuna pagina di altri ruoli."""
    from eduwisp_apps.models import AppRequest
    from eduwisp_school.models import Student, StudentEnrollment
    from eduwisp_users.models import Membership, Role

    org = scuola["org"]
    compagno = Student.objects.create(organization=org, display_name="Verdi Marco")
    StudentEnrollment.objects.create(organization=org, student=compagno, school_class=scuola["c1a"])
    r_compagno = AppRequest.objects.create(
        organization=org, student=compagno, school_class=scuola["c1a"], identifier="org.x.c"
    )
    org2 = Organization.objects.create(name="Istituto Altro", slug="altro")
    m_org2 = Membership.objects.create(
        user=scuola["docente"], organization=org2, role=Role.SCHOOL_ADMIN
    )
    client.force_login(scuola["genitore"])
    # Scegliere il ruolo di un'altra persona non cambia nulla
    client.post("/ruolo/", {"membership": m_org2.pk})
    client.post("/ruolo/", {"membership": scuola["m_docente"].pk})
    testo = client.get("/scuola/").content.decode()
    assert "Rossi Anna" in testo
    for nome in ("Verdi Marco", "Bianchi Luca", "Istituto Altro"):
        assert nome not in testo
    richieste = client.get(f"/scuola/figlio/{scuola['figlio'].pk}/richieste/").content.decode()
    assert "Dizionario di latino" in richieste and "org.x.c" not in richieste
    assert client.get("/scuola/richieste/").status_code == 404
    assert client.get(f"/scuola/richieste/{r_compagno.pk}/").status_code == 404
    client.post(f"/richieste/{r_compagno.pk}/", {"azione": "parere", "motivo": "x"})
    assert not r_compagno.opinions.exists()
    for url in (
        "/preside/",
        "/docente/",
        f"/classe/{scuola['c1a'].pk}/",
        f"/classe/{scuola['c1b'].pk}/",
    ):
        assert client.get(url).status_code == 404, url
    assert client.get("/amministrazione/").status_code in (302, 403, 404)
    assert client.get("/vedi-come/").status_code in (302, 403, 404)
    assert AuditEvent.objects.filter(action=Action.ACCESS_DENIED).exists()


def test_accesso_in_due_passaggi(client, scuola):
    from eduwisp_users import due_passaggi, totp

    preside = scuola["preside"]
    preside.set_password("password-di-prova-123")
    preside.save()
    segreto, _ = due_passaggi.inizia(preside)
    due_passaggi.conferma(preside, totp.codice(segreto, totp.passo_attuale()))
    r = client.post("/accedi/", {"username": preside.username, "password": "password-di-prova-123"})
    assert r.status_code == 302 and r.url == "/accedi/codice/"
    # Con la sola password non si entra
    assert client.get("/scuola/").status_code == 302
    r = client.post("/accedi/codice/", {"codice": "000000"})
    assert "Codice non corretto" in r.content.decode()
    r = client.post("/accedi/codice/", {"codice": totp.codice(segreto, totp.passo_attuale() + 1)})
    assert r.status_code == 302
    assert client.get("/scuola/").status_code == 200


def test_codice_senza_password_rimanda_all_accesso(client, db):
    assert client.get("/accedi/codice/").url == "/accedi/"


def test_genitore_segnala_alla_scuola(client, scuola):
    from eduwisp_wellbeing.models import Report

    client.force_login(scuola["genitore"])
    figlio = scuola["figlio"]
    pagina = client.get(f"/famiglia/{figlio.pk}/segnala/", follow=True).content.decode()
    assert "Segnala alla scuola" in pagina
    assert "Docente" in pagina
    r = client.post(
        f"/famiglia/{figlio.pk}/segnala/",
        {"tipo": "bullismo", "testo": "prese in giro", "dove": "online"},
    )
    assert r.status_code == 302 and Report.objects.count() == 1
    # Docente obbligatorio per la segnalazione su un docente; testo obbligatorio.
    r = client.post(
        f"/famiglia/{figlio.pk}/segnala/", {"tipo": "docente", "testo": "x"}, follow=True
    )
    assert "Scegli il docente" in r.content.decode()
    r = client.post(
        f"/famiglia/{figlio.pk}/segnala/", {"tipo": "bullismo", "testo": " "}, follow=True
    )
    assert "Scrivi cosa" in r.content.decode()
    r = client.post(
        f"/famiglia/{figlio.pk}/segnala/",
        {"tipo": "docente", "testo": "urla", "docente": scuola["docente"].pk},
    )
    assert r.status_code == 302 and Report.objects.count() == 2
    pagina = client.get(f"/scuola/figlio/{figlio.pk}/segnalazioni/").content.decode()
    assert "Bullismo" in pagina and "Docente" in pagina
    # Solo per i propri figli.
    assert client.get(f"/famiglia/{scuola['altro'].pk}/segnala/").status_code == 404


def test_docente_non_puo_usare_la_pagina_del_genitore(client, scuola):
    client.force_login(scuola["docente"])
    assert client.get(f"/famiglia/{scuola['figlio'].pk}/segnala/").status_code == 404
