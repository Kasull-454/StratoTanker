# Analisi delle ridondanze — branch `dux-cleanup`

Base: `dux-ui` @ `a87f3bcf` (senza le modifiche non committate per i `.rpm` locali).
Metodo: script AST e confronto testuale (vulture/pyflakes non installabili qui); ogni voce sotto è verificata a mano.
I falsi positivi scartati sono in fondo.

## 1. Codice morto (rimozione sicura)

| Cosa | Dove |
|---|---|
| Moduli mai importati | `bauh/commons/category.py`, `bauh/commons/custom_types.py`, `bauh/commons/singleton.py` |
| Funzioni mai chiamate | `context.update_i18n`, `http.HttpClient.get_yaml`, `ApplicationContext.get_view_path`, `system.get_dir_size`, `system.check_active_services`, `system.check_enabled_services`, `util.NullLoggerFactory`, `util.datetime_as_milis`, `flatpak.get_app_commits`, `flatpak.has_remotes_set`, `FlatpakApplication.is_incomplete`, `KdeManager._installed_ids`, `dialog.ask_confirmation`, `qt_utils.measure_based_on_width/height`, `systray.verify_updates`, `thread.notify_loaded`, `PackageHistory.empyt` (anche con refuso) |
| Gestione "gruppi" di `components.py` mai usata | `get_subgroups`, `restore_previous_groups_states`, `set_group_enabled`, `enable_visible`, `enable_visible_from_groups`, `save_groups_states`, `restore_groups_state`, `clear_saved_states`, `get_text`, `add_stretch` |
| Import inutilizzati | `api/exception.py` (Optional), `api/http.py` (system), `api/abstract/download.py` (Iterable, List), `gems/kde/store.py` (subprocess, gen_env), `view/qt/commons.py` (Collection), `view/qt/info.py` (shutil, Optional), `view/qt/prepare.py` (QSize), `view/qt/thread.py` (sys, Pattern) |

## 2. Traduzioni orfane (chiavi dei gem rimossi)

In `bauh/view/resources/locale/*`:
- 46 nomi di paesi (Australia … United States) e `mirror`: servivano ai mirror di Arch, rimosso.
- `welcome`, `finishing`, `gem_selector.*`, `task.canceled`, `task.download_categories`, `core.config.downloads`,
  `core.config.backup.remove_method.*`, `manage_window.columns.*`, `manage_window.label.updates`, `manage_window.title`,
  `manage_window.apps_table.row.actions.info/refresh`, `bt.app_upgrade/app_not_upgrade`, `do_not.install`, `ask.continue`,
  `message.file.not_exist*`, `popup.button.continue`, `popup.title.error/warning`, `prepare_panel.title.finish`,
  `example.short`, `address`.
- `flatpak.notification.disable`, `flatpak.notification.no_remotes` (gem Flatpak).

Circa 75 chiavi per ogni lingua (10 lingue per il core).

## 3. Lingue incomplete

ca/de/es/fr/pt/ru/tr/zh non hanno 53–64 chiavi del core e 24 di Flatpak (tutte quelle aggiunte nel fork):
il testo compare in inglese. Solo `it` è completo. Scelte: tradurle, oppure tenere solo en/it.
Brew, Cargo, KDE, ostree, ScramJet, ujust esistono già solo in en/it.

## 4. Duplicazioni (rifattorizzazione, rischio basso)

- `_read_ignored_updates` identico in `gems/appimage/controller.py:953` e `gems/flatpak/controller.py:1021`
  (anche `_write_ignored_updates` quasi uguale): una funzione in `bauh/commons`.
- I modelli dei gem nuovi (`cargo`, `kde`, `ostree`, `scramjet`, `ujust`, `brew`) ripetono gli stessi 8–10 metodi
  (`supports_disk_cache → False`, `get_data_to_cache → {}`, `fill_cached_data`, `can_be_run → False`,
  `supports_backup → False`, `is_application → True`, `get_type_icon_path`…): una classe base comune
  (es. `SimplePackage`) toglierebbe ~150 righe.
- `bauh/cli/app.py` e `bauh/manage.py` costruiscono `ApplicationContext` con lo stesso blocco di ~30 righe.

## 5. Packaging non allineato

- `pyproject.toml` dichiara ancora `pyqt5`, l'extra `web` (lxml, beautifulsoup4, del gem Web rimosso),
  `requires-python >= 3.6` e l'URL del progetto originale. `requirements.txt` invece dice `pyqt6`.
- `python-dateutil` è tra le dipendenze ma nessun modulo lo importa.

## Falsi positivi scartati

- Chiavi `<gem>.info.*` e `<gem>.history.*`: costruite dinamicamente in `view/qt/info.py:63`.
- `paintEvent`, `minimumSizeHint`, `takeAt`, `heightForWidth`, `changeEvent`… in `dux_layout.py`/`window.py`: override di Qt.
- `from __future__ import annotations` in `api/abstract/model.py`: necessario.

## Ordine suggerito

1 → 2 → 5 (solo rimozioni, verificabili con i test) · 4 (rifattorizzazione) · 3 (decisione sulle lingue).

## Stato

- Fatti 1, 2, 5: 1223 righe tolte. A cascata sono emersi altri metodi morti (`restore_previous_*`, `save_group_state`,
  `restore_group_state`, `map_timestamp_file`, `TrayIcon._verify_updates`, `ViewComponent.add_observer`) e il parametro
  `subgroups` di `register_group`, sempre `False`. Tenute le chiavi `core.config.backup.remove_method.*`
  (costruite in `settings.py:640`) e le `category.*`/nomi semplici (usati come categorie).
- 155 test OK, ogni modulo si importa, l'app parte senza errori.
- Da fare: 3 (lingue), 4 (duplicazioni).
- Visto di passaggio: `systray.py:197` usa `self.Trigger`, che in PyQt6 non esiste
  (`QSystemTrayIcon.ActivationReason.Trigger`): il clic sull'icona della tray va in errore.
- Documentazione vecchia: README (istruzioni di installazione di bauh originale con PyQt5, lxml, bs4)
  e `linux_dist/appimage/AppImageBuilder.yml`.
