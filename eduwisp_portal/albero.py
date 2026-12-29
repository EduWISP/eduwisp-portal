# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Scuola con l'interfaccia ad albero (ADR-0044, passo 3).

Albero: Istituto → plessi → classi. Schede in alto per l'oggetto scelto, attività recenti in
basso. Stessi permessi del portale: il dirigente vede tutto l'istituto, il docente solo le sue
classi; il resto risponde 404 come le pagine di prima.
"""

from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Case, When
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext_lazy
from eduwisp_apps.models import RequestStatus
from eduwisp_apps.requests import can_decide, can_give_opinion, visible_requests
from eduwisp_apps.unlocks import (
    DURATE_MINUTI,
    active_unlocks,
    allowed_apps_for_class,
    unlockable_apps,
)
from eduwisp_audit.models import AuditEvent
from eduwisp_devices.models import DeviceAssignment
from eduwisp_school.admin import disegno
from eduwisp_school.models import FloorPlan, SchoolClass, Site, Student, TeachingAssignment
from eduwisp_school.queries import classes_for_teacher, students_for_guardian
from eduwisp_users.models import Membership, Role

from .segnalazioni import attivo as sos_attivi
from .views import (
    ORE_SENZA_CONTATTO,
    _classe_consentita,
    _fuori_ambito,
    _riepilogo_classi,
    _totali,
    figli_della_famiglia,
    obbligatorie_della_classe,
)
from .vista import vista_corrente

SCHEDE_ISTITUTO = [
    ("riepilogo", gettext_lazy("Riepilogo")),
    ("dispositivi", gettext_lazy("Dispositivi")),
    ("richieste", gettext_lazy("Richieste di app")),
]
SCHEDE_PLESSO = [
    ("riepilogo", gettext_lazy("Riepilogo")),
    ("dispositivi", gettext_lazy("Dispositivi")),
    ("planimetrie", gettext_lazy("Planimetrie")),
]
SCHEDE_CLASSE = [
    ("studenti", gettext_lazy("Studenti")),
    ("dispositivi", gettext_lazy("Dispositivi")),
    ("app", gettext_lazy("App")),
]
SCHEDE_FIGLIO = [
    ("riepilogo", gettext_lazy("Riepilogo")),
    ("richieste", gettext_lazy("Richieste di app")),
]


def _schede_istituto():
    schede = list(SCHEDE_ISTITUTO)
    if sos_attivi():
        schede.append(("sos", "SOS"))
    return schede


def _sos(vista):
    """SOS dell'istituto, anche archiviati (ADR-0045); l'elenco aperto resta registrato."""
    from eduwisp_audit.log import record
    from eduwisp_audit.models import Action
    from eduwisp_wellbeing import sos

    elenco = list(
        sos.visibili_a(vista.user, vista.organization)
        .select_related("student", "zone", "plan", "plan__site", "responder", "closed_by")
        .order_by("-created_at")[:100]
    )
    record(
        Action.SOS_VIEW,
        actor=vista.viewer,
        organization=vista.organization,
        sos="elenco",
        vedi_come=vista.vedi_come,
    )
    return [{"s": a, "firma_valida": bool(a.seal) and sos.sigillo_valido(a)} for a in elenco]


def _vista(request, ruoli=(Role.SCHOOL_ADMIN, Role.TEACHER)):
    vista = vista_corrente(request)
    if vista.role not in ruoli:
        raise Http404
    return vista


def _schede_figlio():
    schede = list(SCHEDE_FIGLIO)
    if sos_attivi():
        schede.append(("segnalazioni", gettext_lazy("Segnalazioni")))
    return schede


def _miei_figli(vista):
    return (
        students_for_guardian(vista.user)
        .filter(organization=vista.organization)
        .order_by("display_name")
    )


def _classi(vista):
    """Classi dell'anno in corso che chi guarda può vedere."""
    if vista.role == Role.SCHOOL_ADMIN:
        qs = SchoolClass.objects.filter(organization=vista.organization)
    else:
        qs = classes_for_teacher(vista.user).filter(organization=vista.organization)
    return qs.filter(school_year__is_current=True).select_related("section", "section__site")


def _albero(vista):
    if vista.role == Role.GUARDIAN:
        return [{"figlio": f} for f in _miei_figli(vista)]
    classi = sorted(_classi(vista), key=lambda c: (c.section.name, c.year_number))
    plessi = Site.objects.filter(organization=vista.organization).order_by("name")
    rami = []
    for p in plessi:
        sue = [c for c in classi if c.section.site_id == p.pk]
        if sue or vista.role == Role.SCHOOL_ADMIN:
            rami.append({"plesso": p, "classi": sue})
    return rami


def _attivita(vista):
    """Ultime operazioni dal registro (eduwisp-audit), non un registro nuovo."""
    qs = AuditEvent.objects.filter(organization=vista.organization)
    if vista.role != Role.SCHOOL_ADMIN:
        qs = qs.filter(actor=vista.user)
    return qs.order_by("-id")[:10]


def _pagina(request, vista, modello, contesto):
    contesto = {"vista": vista, "albero": _albero(vista), **contesto}
    if request.headers.get("X-Frammento") == "1":
        return render(request, modello, contesto)
    contesto["attivita"] = _attivita(vista)
    return render(request, "eduwisp_portal/albero/base.html", contesto | {"modello": modello})


def _dispositivi(classi):
    limite = timezone.now() - timedelta(hours=ORE_SENZA_CONTATTO)
    righe = (
        DeviceAssignment.objects.filter(school_class__in=classi, ended_at__isnull=True)
        .select_related("device", "student", "school_class", "school_class__section")
        .order_by(
            "school_class__section__name", "school_class__year_number", "device__display_name"
        )
    )
    return [
        {
            "a": a,
            "senza_contatto": a.device.last_seen_at is None or a.device.last_seen_at < limite,
        }
        for a in righe
    ]


@login_required
def istituto(request, scheda="riepilogo"):
    vista = _vista(request, (Role.SCHOOL_ADMIN, Role.TEACHER, Role.GUARDIAN))
    if vista.role == Role.GUARDIAN:
        if scheda != "riepilogo":
            raise Http404
        schede_figli, maggiorenni = figli_della_famiglia(vista)
        return _pagina(
            request,
            vista,
            "eduwisp_portal/albero/_famiglia.html",
            {"oggetto": "famiglia", "schede_figli": schede_figli, "maggiorenni": maggiorenni},
        )
    schede = _schede_istituto()
    if scheda not in dict(schede):
        raise Http404
    classi = _classi(vista)
    contesto = {"oggetto": "istituto", "scheda": scheda, "schede": schede}
    if scheda == "riepilogo":
        righe = _riepilogo_classi(
            classi.order_by("section__site__name", "section__name", "year_number")
        )
        contesto |= {"righe": righe, "totali": _totali(righe)}
        if vista.role == Role.TEACHER:
            contesto["incarichi"] = (
                TeachingAssignment.objects.filter(
                    teacher=vista.user,
                    organization=vista.organization,
                    school_year__is_current=True,
                )
                .select_related("section", "school_class")
                .order_by("section__name", "school_class__year_number")
            )
        else:
            contesto["docenti"] = Membership.objects.filter(
                organization=vista.organization, role=Role.TEACHER
            ).count()
    elif scheda == "dispositivi":
        contesto["dispositivi"] = _dispositivi(classi)
    elif scheda == "sos":
        contesto["sos"] = _sos(vista)
    else:
        contesto["richieste"] = (
            visible_requests(vista.user, vista.role, vista.organization)
            .select_related("school_class", "school_class__section")
            .order_by(Case(When(status=RequestStatus.IN_ATTESA, then=0), default=1), "-created_at")[
                :100
            ]
        )
    return _pagina(request, vista, "eduwisp_portal/albero/_istituto.html", contesto)


@login_required
def plesso(request, pk, scheda="riepilogo"):
    vista = _vista(request)
    if scheda not in dict(SCHEDE_PLESSO):
        raise Http404
    p = Site.objects.filter(organization=vista.organization, pk=pk).first()
    if p is None:
        _fuori_ambito(vista, f"plesso {pk}")
    classi = _classi(vista).filter(section__site=p)
    if vista.role != Role.SCHOOL_ADMIN and not classi.exists():
        _fuori_ambito(vista, f"plesso {pk}")
    contesto = {"oggetto": "plesso", "plesso": p, "scheda": scheda, "schede": SCHEDE_PLESSO}
    if scheda == "riepilogo":
        righe = _riepilogo_classi(
            classi.order_by("section__site__name", "section__name", "year_number")
        )
        contesto |= {"righe": righe, "totali": _totali(righe)}
    elif scheda == "dispositivi":
        contesto["dispositivi"] = _dispositivi(classi)
    else:
        contesto["planimetrie"] = [
            {"pianta": f, "disegno": disegno(f)}
            for f in FloorPlan.objects.filter(organization=vista.organization, site=p)
            .prefetch_related("zones", "beacons")
            .order_by("floor", "name")
        ]
    return _pagina(request, vista, "eduwisp_portal/albero/_istituto.html", contesto)


@login_required
def classe(request, pk, scheda="studenti"):
    vista = _vista(request)
    if scheda not in dict(SCHEDE_CLASSE):
        raise Http404
    c = _classe_consentita(vista, pk)
    contesto = {"classe": c, "scheda": scheda, "schede": SCHEDE_CLASSE}
    if scheda == "studenti":
        contesto["studenti"] = Student.objects.filter(enrollments__school_class=c).order_by(
            "display_name"
        )
    elif scheda == "dispositivi":
        contesto["dispositivi"] = _dispositivi([c])
    else:
        contesto |= {
            "app_consentite": allowed_apps_for_class(c),
            "obbligatorie": obbligatorie_della_classe(c),
            "sblocchi": active_unlocks(c),
            "app_sbloccabili": unlockable_apps(c).order_by("name")
            if vista.role == Role.TEACHER
            else [],
            "durate": DURATE_MINUTI,
        }
    return _pagina(request, vista, "eduwisp_portal/albero/_classe.html", contesto)


@login_required
def figlio(request, pk, scheda="riepilogo"):
    """Un figlio visto dalla famiglia: classe e dispositivi, richieste di app, segnalazioni."""
    vista = _vista(request, (Role.GUARDIAN,))
    if scheda not in dict(_schede_figlio()):
        raise Http404
    f = _miei_figli(vista).filter(pk=pk).first()
    if f is None:
        _fuori_ambito(vista, f"figlio {pk}")
    scheda_figlio = next(x for x in figli_della_famiglia(vista)[0] if x["studente"].pk == f.pk)
    contesto = {
        "oggetto": "figlio",
        "f": f,
        "s": scheda_figlio,
        "scheda": scheda,
        "schede": _schede_figlio(),
        "limite": timezone.now() - timedelta(hours=ORE_SENZA_CONTATTO),
    }
    if scheda == "richieste":
        contesto["richieste"] = (
            visible_requests(vista.user, vista.role, vista.organization)
            .filter(student=f)
            .order_by(Case(When(status=RequestStatus.IN_ATTESA, then=0), default=1), "-created_at")[
                :100
            ]
        )
    elif scheda == "segnalazioni":
        from eduwisp_wellbeing import regole
        from eduwisp_wellbeing.api import docenti_della_classe
        from eduwisp_wellbeing.models import ReportPlace

        contesto |= {
            "segnalazioni": []
            if vista.vedi_come
            else regole.visibili_a(vista.user, vista.organization).filter(student=f)[:50],
            "docenti": docenti_della_classe(f),
            "luoghi": [c for c in ReportPlace.choices if c[0]],
        }
    return _pagina(request, vista, "eduwisp_portal/albero/_figlio.html", contesto)


@login_required
def richiesta(request, pk):
    """Dettaglio di una richiesta di app. Le azioni vanno alla vista classica, che torna qui."""
    vista = _vista(request, (Role.SCHOOL_ADMIN, Role.TEACHER, Role.GUARDIAN))
    r = (
        visible_requests(vista.user, vista.role, vista.organization)
        .filter(pk=pk)
        .select_related("student", "school_class", "school_class__section", "decided_by")
        .prefetch_related("opinions__guardian")
        .first()
    )
    if r is None:
        _fuori_ambito(vista, f"richiesta di app {pk}")
    return _pagina(
        request,
        vista,
        "eduwisp_portal/albero/_richiesta.html",
        {
            "oggetto": "richiesta",
            "r": r,
            "puo_decidere": vista.role == Role.TEACHER and can_decide(vista.user, r),
            "puo_dare_parere": vista.role == Role.GUARDIAN and can_give_opinion(vista.user, r),
        },
    )


@login_required
def cerca(request):
    """Ricerca di studenti, classi e dispositivi, solo tra quelli che chi cerca può vedere."""
    vista = _vista(request)
    q = request.GET.get("q", "").strip()[:60]
    classi = _classi(vista)
    risultati = {"studenti": [], "classi": [], "dispositivi": []}
    if len(q) >= 2:
        risultati["studenti"] = (
            Student.objects.filter(enrollments__school_class__in=classi, display_name__icontains=q)
            .distinct()
            .order_by("display_name")[:30]
        )
        compatto = q.replace(" ", "").replace("ª", "").lower()
        risultati["classi"] = [
            c
            for c in classi
            if compatto in f"{c.year_number or ''}{c.section.name}".lower()
            or compatto in c.section.name.lower()
        ][:30]
        risultati["dispositivi"] = (
            DeviceAssignment.objects.filter(school_class__in=classi, ended_at__isnull=True)
            .filter(device__display_name__icontains=q)
            .select_related("device", "student", "school_class", "school_class__section")[:30]
        )
    for st in risultati["studenti"]:
        st.classe_attuale = next(
            (e.school_class for e in st.enrollments.all() if e.school_class in classi), None
        )
    return _pagina(
        request,
        vista,
        "eduwisp_portal/albero/_cerca.html",
        {"oggetto": "ricerca", "q": q, "r": risultati},
    )
