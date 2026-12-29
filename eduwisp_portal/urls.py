# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
from django.contrib.auth import views as auth_views
from django.urls import path

from . import accesso, albero, segnalazioni, views

app_name = "eduwisp_portal"

urlpatterns = [
    path("", views.home, name="home"),
    path("accedi/", accesso.Accedi.as_view(), name="accedi"),
    path("accedi/codice/", accesso.accedi_codice, name="accedi_codice"),
    path("esci/", auth_views.LogoutView.as_view(next_page="eduwisp_portal:accedi"), name="esci"),
    path("ruolo/", views.scegli_ruolo, name="ruolo"),
    path("amministrazione/", views.amministrazione, name="amministrazione"),
    path("vedi-come/", views.vedi_come, name="vedi_come"),
    path("vedi-come/esci/", views.vedi_come_esci, name="vedi_come_esci"),
    path("preside/", views.preside, name="preside"),
    path("docente/", views.docente, name="docente"),
    path("classe/<int:pk>/", views.classe, name="classe"),
    path("classe/<int:pk>/sblocca/", views.sblocca_app, name="sblocca_app"),
    path("sblocco/<int:pk>/termina/", views.termina_sblocco, name="termina_sblocco"),
    path("famiglia/", views.famiglia, name="famiglia"),
    path("famiglia/<int:pk>/segnala/", segnalazioni.segnala, name="segnala"),
    path("richieste/", views.richieste, name="richieste"),
    # Scuola con l'interfaccia ad albero (ADR-0044, passo 3)
    path("scuola/", albero.istituto, name="scuola"),
    path("scuola/cerca/", albero.cerca, name="scuola_cerca"),
    path("scuola/<slug:scheda>/", albero.istituto, name="scuola_scheda"),
    path("scuola/plesso/<int:pk>/", albero.plesso, name="scuola_plesso"),
    path("scuola/plesso/<int:pk>/<slug:scheda>/", albero.plesso, name="scuola_plesso_scheda"),
    path("scuola/figlio/<int:pk>/", albero.figlio, name="scuola_figlio"),
    path("scuola/figlio/<int:pk>/<slug:scheda>/", albero.figlio, name="scuola_figlio_scheda"),
    path("scuola/richieste/<int:pk>/", albero.richiesta, name="scuola_richiesta"),
    path("scuola/classe/<int:pk>/", albero.classe, name="scuola_classe"),
    path("scuola/classe/<int:pk>/<slug:scheda>/", albero.classe, name="scuola_classe_scheda"),
    path("richieste/<int:pk>/", views.richiesta, name="richiesta"),
]
