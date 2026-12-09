# StratoTanker

Gestore di applicazioni per KDE Plasma su Fedora atomico (Aurora, Bazzite, Kinoite…), con interfaccia Kirigami.

## Da dove nasce

StratoTanker è un fork di [bauh](https://github.com/vinifmor/bauh) di Vinícius Moreira (versione 0.10.7, licenza
zlib/libpng). Da bauh prende la logica: i gestori dei formati ("gem"), i controlli degli aggiornamenti e le azioni.
Cambiano l'interfaccia e i formati supportati. bauh non è più sviluppato dal 2024.

Più di metà del codice di oggi è ancora quello di bauh. La sua storia (2.300 commit) è nel
[repository originale](https://github.com/vinifmor/bauh/commits/master): qui è stata riassunta in un solo commit, per
separare il lavoro del fork da quello di chi ha scritto bauh.

## Come è fatto

Le modifiche di StratoTanker sono state scritte in gran parte da un'intelligenza artificiale (Claude, di Anthropic),
su indicazione di Omar, che le prova e decide cosa tenere. È un progetto personale, mezzo "AI slop": il codice è
provato dall'uso quotidiano e dai test, non da una revisione riga per riga.

## Autori di bauh

Il codice di partenza è loro. Per numero di commit:

Vinícius Moreira (autore e manutentore), mountain-biker85, Demiray, albanobattistella, KoromeloDev, leoneii,
Mape6, Denis Surkes, antipeth, Agah Emir, Jonas Loos, DN-debug, Adolfo Jayme Barrientos, w568w, NoobKozlegeny,
Luca Di Grazia, Labaman, Kevin KIN-FOO, jon r, freddii, Eduard Dopler, Bruno Cabral, Boria138, Andriy.

I bug di StratoTanker vanno segnalati qui, non a bauh.

## Cosa cambia rispetto a bauh

- **Qt6**: il porting da PyQt5 a PyQt6.
- **Interfaccia Kirigami** (`stratotanker`). È nuova e scritta in QML. Le schede sono Home, Categorie, Bundle, Cerca,
  Installati e Aggiornamenti. Prende lo stile e i colori di Plasma.
- **Formati per sistemi atomici**: i gem Arch/AUR, Debian, Snap e Web sono stati tolti. Sono stati aggiunti:
  - `ostree`: pacchetti RPM aggiunti all'immagine con `rpm-ostree`. L'autorizzazione passa da polkit e le modifiche
    hanno effetto al riavvio.
  - `ujust`: l'aggiornamento dell'immagine di sistema (`ujust update`).
  - `brew`: le formule di Homebrew.
  - `cargo`: i programmi Rust di crates.io, installati con `cargo install`.
  - `kde`: temi, widget e altri contenuti del KDE Store.
  - `scramjet`: programmi compilati dai sorgenti con le ricette di ScramJet.
- **Flatpak**: usa l'API v2 di Flathub per le sezioni In evidenza, Novità, In tendenza e Popolari. Ha i workaround già
  pronti per alcune app.
- **Bundle**: installano più programmi insieme.
- **Repository GitHub**: si aggiunge un repository, si installa la sua AppImage o il suo bundle Flatpak, e le release
  nuove arrivano tra gli aggiornamenti.
- **Tray** (`stratotanker-tray`): un processo a parte che controlla gli aggiornamenti e li notifica. Può avviarsi con
  la sessione.
- **Una sola istanza**: un secondo avvio porta in primo piano la finestra già aperta.

## Cosa fa

Cerca, installa, aggiorna e rimuove:

| Formato | Origine |
|---|---|
| Flatpak | Flathub e gli altri remote configurati, installazione utente o di sistema |
| AppImage | il database di AppImageHub e le release dei repository GitHub |
| RPM (rpm-ostree) | i repository di Fedora, come layer dell'immagine |
| Immagine di sistema | `ujust update` |
| Homebrew | le formule |
| Cargo | crates.io |
| KDE Store | contenuti per Plasma |
| ScramJet | ricette `.scram` |

Esporta e importa anche l'elenco dei pacchetti installati.

L'interfaccia classica di bauh (`bauh`, `bauh-tray`, `bauh-cli`) è ancora nel codice.

## Requisiti

- Python ≥ 3.9
- PyQt6, con i moduli QtQuick e QtDBus
- Kirigami 6 (`kf6-kirigami`)
- lo stile `org.kde.desktop` (`kf6-qqc2-desktop-style`)
- `python3-requests`, `python3-pyyaml`, `python3-colorama`

Ogni formato richiede inoltre il suo strumento: `flatpak`, `rpm-ostree`, `ujust`, `brew`, `cargo`, `distrobox` per
ScramJet.

## Avvio dai sorgenti

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install colorama requests pyyaml
.venv/bin/python -m bauh.view.kirigami          # la finestra
.venv/bin/python -m bauh.view.kirigami.tray     # la tray
```

Test: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .`

I dettagli sul codice sono in [docs/STRATOTANKER.md](docs/STRATOTANKER.md).

## Licenza

zlib/libpng, come bauh: Copyright (c) 2019 Vinícius Moreira. Vedi [LICENSE](LICENSE).
