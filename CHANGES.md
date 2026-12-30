# Changelog — eduwisp-portal

## Non rilasciato / Unreleased

- Menu della lingua: il pulsante «Cambia» è sempre visibile; prima la scelta partiva con `onchange`, che la CSP del sito blocca. *Language menu works under the site CSP.*
- Testi delle pagine, dei messaggi e delle email segnati da tradurre e menu della lingua; le traduzioni stanno in `eduwisp-locales` (ADR-0049). *Page, message and email texts marked for translation, plus a language menu; translations live in `eduwisp-locales` (ADR-0049).*

- La scuola ad albero diventa l'interfaccia principale (ADR-0044, passo 5): dopo l'accesso si apre `/scuola/`. Nuova parte per le famiglie («I miei figli»: riepilogo, richieste di app, segnalazioni alla scuola), dettaglio della richiesta con parere e decisione, ricerca di studenti, classi e dispositivi limitata a ciò che si può già vedere, scelta del ruolo nella testata. Le vecchie pagine (`/preside/`, `/docente/`, `/famiglia/`, `/classe/…`, `/richieste/…`) rimandano alle nuove e i loro modelli sono stati tolti.

- Scuola ad albero: scheda «SOS» dell'istituto con tutti gli SOS, anche archiviati, esito, chi li ha chiusi e controllo della firma; l'apertura dell'elenco resta registrata. / *Tree: SOS tab.*

- Scuola ad albero: scheda «Richieste di app» dell'istituto e scheda «Planimetrie» del plesso, con zone e beacon. / *Tree: app requests and floor plans tabs.*

- Scuola con l'interfaccia ad albero (ADR-0044, passo 3) in `/scuola/`: istituto → plessi → classi, schede Riepilogo e Dispositivi (istituto e plesso), Studenti, Dispositivi e App (classe, con sblocco per la lezione), attività recenti dal registro. Stessi permessi del portale: il dirigente vede tutto, il docente solo le sue classi. Accanto al portale classico. / *School tree interface.*

- «Segnala alla scuola» per i genitori (ADR-0043): dalla pagina della famiglia, bullismo o comportamento di un docente della classe, con l'elenco «Le tue segnalazioni» e il loro stato. Compare solo se è installato eduwisp-wellbeing.

- Link «Sicurezza» nella barra in alto, verso la pagina della verifica in due passaggi del modulo base (ADR-0025). / *"Security" link to the two-step verification page.*

- Il vicepreside vede l'area del dirigente, con il suo titolo. / *Deputy head sees the head teacher's area.*
- Sblocco per la classe: la durata va scelta ogni volta. / *The unlock duration must be chosen each time.*
- Prototipo v0 (ADR-0018): pagine per dirigente, docente e famiglia; area dell'amministratore di sistema con gli istituti; menu «Vedi come» in sola lettura, con avviso, motivo e registrazione in eduwisp-audit; accessi fuori ambito 404 e registrati; scelta del ruolo per chi ne ha più di uno. / *v0 prototype: head teacher, teacher and family pages; platform admin area; read-only audited "view as".*
- Famiglia: per i figli maggiorenni senza consenso il portale mostra solo che sono maggiorenni, senza dati (ADR-0018). / *Adult children without consent: name and notice only.*
- App consentite (ADR-0019): nella pagina della classe le app consentite e gli sblocchi attivi; il docente sblocca un'app per la lezione e la richiude, solo nelle sue classi. Nuova dipendenza: eduwisp-apps. / *Allowed apps on the class page; teachers unlock and relock apps for their classes.*
- Account in sola lettura (gruppo `sola-lettura`, per esempio l'utente «demo» dell'ambiente di prova): vede tutto e può usare il «vedi come», ma ogni modifica è rifiutata. / *Read-only accounts (e.g. the demo user).*
- Loghi delle app e segno «obbligatoria» nella pagina della classe (ADR-0020). / *App logos and required badge on the class page.*
- Richieste di app (ADR-0021): elenco e dettaglio per docenti, dirigente e famiglia, parere favorevole motivato dei familiari, decisione motivata dei docenti della classe, contatore delle richieste in attesa; le regole per singolo studente non compaiono tra le app della classe. / *App requests pages.*
- Richieste di app: avviso al docente che la motivazione della decisione la vede anche lo studente, sul suo tablet (ADR-0023). / *Teachers are told the student will see the decision reason.*
- Accesso in due passaggi (ADR-0025): dopo la password, chi ha la verifica attiva inserisce il codice dell'app di autenticazione o di recupero (5 minuti, blocco dopo 5 errori); vale anche per l'amministrazione, che passa dall'accesso del portale. CodeQL, pip-audit e regole di sicurezza di ruff nella CI. / *Two-step sign-in on the web portal; security checks in CI.*
