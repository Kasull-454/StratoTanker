# StratoTanker: bauh con Kirigami

Fork di bauh-qt6 (Dux) con l'interfaccia rifatta in Kirigami. La logica (gem, controller, thread di lavoro)
resta quella di bauh: cambia solo la parte grafica.

    python -m bauh.view.kirigami        # dai sorgenti (oppure il comando 'stratotanker' dopo l'installazione)

## Struttura

- `bauh/view/kirigami/app.py`: avvio, motore QML, ricerca alla prima lettera digitata.
- `bauh/view/kirigami/backend.py`: l'oggetto `backend` delle pagine. Usa `GenericSoftwareManager` e gli stessi
  thread dell'interfaccia Qt (`bauh/view/qt/thread.py`), che comunicano solo con segnali.
- `bauh/view/kirigami/models.py`: gli elenchi di pacchetti come modelli QML.
- `bauh/view/kirigami/catalog.py`: categorie (Flathub, più la sezione CLI da Homebrew) e bundle.
- `bauh/view/kirigami/data/bundles.yml`: i bundle (più programmi insieme, programmi con workaround, ScramJet).
- `bauh/view/kirigami/qml/`: `Main.qml` (intestazione, schede, pagine), `PackageRow.qml` (la barra di un pacchetto,
  che si apre sul posto con informazioni e foto), `PackageDetails.qml`, `TypeBar.qml` (i tipi di pacchetto),
  `SegmentBar.qml` (le liste della Home).
- `bauh/view/kirigami/instance.py`: una sola finestra e una sola tray (lock e socket in `XDG_RUNTIME_DIR`); un secondo
  avvio porta in primo piano la finestra già aperta, col permesso di Plasma (`XDG_ACTIVATION_TOKEN`).
- `bauh/view/kirigami/tray.py`: l'icona nella tray.
- `bauh/manage.py: new_core()`: contesto e gestori, condivisi con l'interfaccia Qt.

## Schede

Home (banner in evidenza; Novità, Aggiornate da poco, In tendenza, Popolari da Flathub) · Categorie (barre per
categoria, più CLI: i più scaricati da Homebrew e Cargo) · Bundle · Cerca · Installati ·
Aggiornamenti. Gli aggiornamenti si controllano in background: la finestra si apre sulla Home, la scheda
Aggiornamenti mostra un indicatore finché il controllo non finisce.

## Stato

Funziona davvero: installa, disinstalla, aggiorna (i selezionati o uno solo), avvia, installa i bundle (con i
workaround Flatpak proposti dopo l'installazione), esegue le azioni dei gem: file locale (di qualsiasi tipo) dal
bottone dell'intestazione; ricontrollo, container e ricette ScramJet, database AppImage e ujust update dal menu ⋮;
esporta e importa la lista dei pacchetti dalle impostazioni (scheda Avanzato).
- Repo GIT (schede AppImage e Flatpak delle impostazioni, `bauh/commons/github_repos.py`): un repo GitHub aggiunto
  installa il suo pacchetto (se lo si conferma) e, finché è spuntato, le sue release nuove compaiono tra gli
  aggiornamenti (AppImage: come gli altri; Flatpak: il bundle nuovo installato con `--reinstall`). Elenco in
  `~/.config/bauh/github_repos.json`.
- Cartella delle AppImage (scheda AppImage): le nuove vanno lì, ognuna nella sua cartella; quelle installate nelle
  cartelle scelte prima continuano a essere lette.

- `bauh/view/kirigami/settings.py`: la finestra delle impostazioni di bauh come la apre StratoTanker (scheda Info,
  riga "Pacchetti" in Avanzato; chiuderla non chiude l'applicazione). Solo lo stile nativo: niente stili Qt e temi
  di bauh tra le impostazioni.

- `bauh/view/kirigami/watcher.py`: le domande dei gem durante un'azione (conferme e moduli) diventano finestre
  Kirigami; i valori scelti tornano nei componenti dei gem (con i loro osservatori, es. nome e versione dal file).
- L'output dei comandi è nello pseudo-terminale (finestra "Output"), che si apre da solo se un'azione fallisce.

- Tray (`stratotanker-tray`, oppure `python -m bauh.view.kirigami.tray`): un processo a parte, che resta a finestra
  chiusa. Cerca gli aggiornamenti con `bauh.cli.app updates` (all'intervallo scelto, o dopo un'azione di
  StratoTanker); con aggiornamenti l'icona ha un segno e arriva una notifica, che li apre. Offline, o se il controllo
  fallisce, resta lo stato di prima. La casella "Avvia con la sessione" (scheda Tray) crea
  `~/.config/autostart/stratotanker-tray.desktop`; salvando le impostazioni la tray le rilegge. Le release dei repo GIT
  sono in cache su file (30 minuti), condivisa tra i processi, per non superare il limite di richieste di GitHub.

Ancora da fare: aprire i file con StratoTanker (`stratotanker <file>`), le impostazioni in Kirigami (ora si apre
la finestra delle impostazioni di bauh), la password di root in Kirigami (ora la finestra di bauh), le traduzioni
delle pagine QML.

## Note per più avanti

- **Intestazione**: "Aggiorna i selezionati" al centro; a destra, con le icone di Bauh DuxDepot a 22px (bottoni alti
  il 66% della scheda): *aggiorna tutto* (pacchetti, ujust update, container ScramJet — icona `update`),
  *aggiorna repository* (repository, ricette ScramJet, database — icona `scramjet`), *aggiungi un pacchetto*
  (file locale o repository GitHub — icona `installed`), poi il menu ☰.
- **Pseudo-terminale**: l'output delle azioni in una finestra pop-up, non dentro la pagina.
- **Opzioni dei tre bottoni**: ognuno apre una sua finestra pop-up con le opzioni specifiche (cosa aggiornare, quali
  repository o ricette, file locale o GitHub).

