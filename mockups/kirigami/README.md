# Mockup Kirigami di bauh

Mockup eseguibile (dati finti, nessuna azione reale) dell'interfaccia di bauh rifatta con Kirigami.

    ../../.venv/bin/python run.py                         # la finestra
    ../../.venv/bin/python run.py --shots CARTELLA [stato]  # schermate: updates installed details details-new explore typing search busy

## Struttura

- **Scheda in alto** (come nella versione Dux): logo e nome della distro, badge "N nuovi" (porta agli
  aggiornamenti), conteggi, Ricarica e Impostazioni.
- **Ricerca mentre si digita**: la prima lettera digitata fuori da un campo di testo porta in Esplora
  con quella lettera già nel campo, e la ricerca parte da sola (filtro sui tasti in `run.py`).

- **Barra laterale** (`GlobalDrawer`): Aggiornamenti, Installati, Esplora; le azioni del menu attuale
  (file locale, GitHub, importa/esporta, ujust, ricette ScramJet, ripristina); Informazioni.
  In una finestra stretta diventa un cassetto a scomparsa.
- **Aggiornamenti**: raggruppati per tipo, con casella di selezione, versione attuale → nuova e "ignora".
  Il riavvio pronto è un messaggio in cima alla pagina, non una finestra di dialogo.
- **Installati**: campo filtro, chip per tipo, azioni in riga (Avvia, Disinstalla).
- **Esplora**: suggerimenti in schede; con una ricerca, i risultati di tutti i tipi con "Installa".
- **Dettagli**: pagina che si apre accanto all'elenco (colonna di Kirigami): icona grande, autore, tipo,
  bottoni Installa / Aggiorna / Avvia / Disinstalla, schermate, descrizione lunga, collegamenti
  (sito, segnalazioni, donazioni, cronologia), informazioni e ritocchi Flatpak come schede (`FormCard`).
- **Azione in corso**: barra in fondo alla pagina con avanzamento, Dettagli (output) e Annulla.
