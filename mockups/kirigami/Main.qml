// Mockup: bauh con Kirigami (dati finti, nessuna azione reale)
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

Kirigami.ApplicationWindow {
    id: root
    title: "bauh"
    width: 1180
    height: 760
    minimumWidth: Kirigami.Units.gridUnit * 22

    property string section: "updates"
    property bool busy: false
    property string busyText: ""
    property int newUpdates: 3

    // ------------------------------------------------------------------ dati finti
    readonly property var gemNames: ({ flatpak: "Flatpak", brew: "Homebrew", appimage: "AppImage", kde: "KDE Store",
                                       scramjet: "ScramJet", cargo: "Cargo", ostree: "RPM-ostree" })

    ListModel {
        id: updatesModel
        ListElement { name: "Easy Effects"; desc: "Effetti audio per PipeWire"; version: "8.3.2"; newVersion: "8.3.3"; gem: "flatpak"; origin: "flathub"; appIcon: "multimedia-volume-control"; size: "12,4 MB"; selected: true }
        ListElement { name: "breeze-ng"; desc: "Fork di Breeze con i look Soft, Glass e Aurora"; version: "8e9321c"; newVersion: "+5 commit"; gem: "scramjet"; origin: "ScramJet"; appIcon: "preferences-desktop-theme-global"; size: "ricompilazione"; selected: true }
        ListElement { name: "fastfetch"; desc: "Informazioni di sistema nel terminale"; version: "2.31.0"; newVersion: "2.32.1"; gem: "brew"; origin: "homebrew/core"; appIcon: "utilities-terminal"; size: "1,8 MB"; selected: true }
        ListElement { name: "Aurora DX"; desc: "Nuova immagine di sistema"; version: "45.20261124"; newVersion: "45.20261126"; gem: "ostree"; origin: "ujust update"; appIcon: "system-software-update"; size: "riavvio"; selected: false }
    }

    ListModel {
        id: installedModel
        ListElement { name: "Easy Effects"; desc: "Effetti audio per PipeWire"; version: "8.3.2"; gem: "flatpak"; origin: "flathub"; appIcon: "multimedia-volume-control"; runnable: true }
        ListElement { name: "Kdenlive"; desc: "Editor video"; version: "25.08.3"; gem: "flatpak"; origin: "flathub"; appIcon: "kdenlive"; runnable: true }
        ListElement { name: "Krita"; desc: "Pittura digitale"; version: "5.3.1"; gem: "flatpak"; origin: "flathub"; appIcon: "krita"; runnable: true }
        ListElement { name: "Bentomail"; desc: "Client di posta"; version: "0.2.11"; gem: "appimage"; origin: "GitHub"; appIcon: "internet-mail"; runnable: true }
        ListElement { name: "fastfetch"; desc: "Informazioni di sistema nel terminale"; version: "2.31.0"; gem: "brew"; origin: "homebrew/core"; appIcon: "utilities-terminal"; runnable: false }
        ListElement { name: "ripgrep"; desc: "Ricerca veloce nei file"; version: "14.1.1"; gem: "cargo"; origin: "crates.io"; appIcon: "edit-find"; runnable: false }
        ListElement { name: "breeze-ng"; desc: "Fork di Breeze con i look Soft, Glass e Aurora"; version: "8e9321c"; gem: "scramjet"; origin: "ScramJet"; appIcon: "preferences-desktop-theme-global"; runnable: false }
        ListElement { name: "Glance"; desc: "Striscia nel pannello verticale con cassetto"; version: "f2e95d8"; gem: "scramjet"; origin: "ScramJet"; appIcon: "plasma"; runnable: false }
        ListElement { name: "Chiyuki"; desc: "Tema globale per Plasma"; version: "1.4"; gem: "kde"; origin: "store.kde.org"; appIcon: "preferences-desktop-theme"; runnable: false }
        ListElement { name: "htop"; desc: "Monitor dei processi"; version: "3.4.1-2.fc45"; gem: "ostree"; origin: "layer"; appIcon: "utilities-system-monitor"; runnable: true }
    }

    ListModel {
        id: searchModel
        ListElement { name: "Blender"; desc: "Grafica 3D: modellazione, animazione, rendering"; version: "4.6.1"; gem: "flatpak"; origin: "flathub"; appIcon: "blender"; installed: false }
        ListElement { name: "Blender"; desc: "Grafica 3D (build ufficiale)"; version: "4.6.1"; gem: "appimage"; origin: "blender.org"; appIcon: "blender"; installed: false }
        ListElement { name: "blender-mcp"; desc: "Server MCP per Blender"; version: "1.2.0"; gem: "cargo"; origin: "crates.io"; appIcon: "application-x-executable"; installed: false }
    }

    readonly property var extras: ({
        "Easy Effects": { author: "Wellington Wallace", license: "GPL-3.0-or-later", size: "38,2 MB", donate: true,
                          long: "Easy Effects applica effetti audio in tempo reale alle applicazioni che usano PipeWire: equalizzatore, compressore, limitatore, riduzione del rumore, riverbero e altri.<br/><br/>Le impostazioni si salvano come preset, che si possono caricare automaticamente per ogni dispositivo di uscita." },
        "Blender": { author: "Blender Foundation", license: "GPL-2.0-or-later", size: "412 MB", donate: true,
                     long: "Blender è una suite 3D completa: modellazione, scultura, animazione, simulazione, rendering, compositing e montaggio video." }
    })

    function extraInfo(pkg) {
        const e = pkg ? root.extras[pkg.name] : undefined
        return {
            author: e ? e.author : (pkg ? pkg.origin : ""),
            license: e ? e.license : "—",
            size: e ? e.size : "—",
            donate: e ? e.donate : false,
            long: e ? e.long : (pkg ? pkg.desc : "")
        }
    }

    function gemIcon(gem) { return gemIcons[gem] || "" }

    function go(section) {
        root.section = section
        pageStack.clear()
        pageStack.push(section === "updates" ? updatesPage : section === "installed" ? installedPage : searchPage)
    }

    // a letter typed while no text field has the focus: straight to the search, with that letter
    function typeToSearch(text) {
        if (root.section !== "search" || pageStack.depth > 1) {
            go("search")
        }
        pageStack.currentItem.startTyping(text)
    }

    function openDetails(pkg) {
        while (pageStack.depth > 1) pageStack.pop()
        pageStack.push(detailsPage, { pkg: pkg })
    }

    // per le schermate del mockup
    function shotState(state) {
        root.busy = false
        if (state === "updates") { go("updates") }
        else if (state === "installed") { go("installed") }
        else if (state === "search") { go("search"); pageStack.currentItem.query = "blender" }
        else if (state === "explore") { go("search"); pageStack.currentItem.query = "" }
        else if (state === "details") { go("installed"); openDetails(installedModel.get(0)) }
        else if (state === "details-new") { go("search"); pageStack.currentItem.query = "blender"; openDetails(searchModel.get(0)) }
        else if (state === "typing") { go("installed"); typeToSearch("b") }
        else if (state === "busy") { go("updates"); root.busyText = "Aggiornamento di Easy Effects (1 di 3)…"; root.busy = true }
    }

    // ------------------------------------------------------------------ scheda in alto (come nella versione Dux)
    // with the sidebar open Kirigami moves the window header left by the sidebar width: the card goes back to x 0
    header: Item {
        id: headerArea
        implicitHeight: duxCard.implicitHeight

    QQC2.Control {
        id: duxCard
        x: -headerArea.x
        width: root.width
        padding: Kirigami.Units.largeSpacing
        background: Rectangle { color: Kirigami.Theme.backgroundColor }

        contentItem: Rectangle {
            implicitHeight: card.implicitHeight + Kirigami.Units.largeSpacing * 2
            radius: Kirigami.Units.cornerRadius * 2
            color: Qt.alpha(Kirigami.Theme.textColor, 0.06)
            border.color: Qt.alpha(Kirigami.Theme.textColor, 0.08)

            RowLayout {
                id: card
                anchors { fill: parent; margins: Kirigami.Units.largeSpacing }
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Icon {
                    source: distroLogo
                    Layout.preferredWidth: Kirigami.Units.iconSizes.large
                    Layout.preferredHeight: Kirigami.Units.iconSizes.large
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.largeSpacing
                        Kirigami.Heading { text: "Aurora DX"; level: 1 }
                        QQC2.AbstractButton {  // il badge porta agli aggiornamenti
                            visible: root.newUpdates > 0
                            onClicked: root.go("updates")
                            contentItem: QQC2.Label {
                                text: root.newUpdates + " nuovi"
                                font.bold: true
                                color: Kirigami.Theme.highlightedTextColor
                            }
                            leftPadding: Kirigami.Units.largeSpacing
                            rightPadding: leftPadding
                            topPadding: Kirigami.Units.smallSpacing / 2
                            bottomPadding: topPadding
                            background: Rectangle { radius: height / 2; color: Kirigami.Theme.highlightColor }
                        }
                        Item { Layout.fillWidth: true }
                    }
                    QQC2.Label {
                        Layout.fillWidth: true
                        text: updatesModel.count + " aggiornamenti disponibili  ·  425 installati"
                        opacity: 0.7
                    }
                }
                QQC2.ToolButton { icon.name: "view-refresh"; QQC2.ToolTip.text: "Ricarica"; QQC2.ToolTip.visible: hovered }
                QQC2.ToolButton { icon.name: "configure"; QQC2.ToolTip.text: "Impostazioni"; QQC2.ToolTip.visible: hovered }
            }
        }
    }
    }

    // ------------------------------------------------------------------ barra laterale
    globalDrawer: Kirigami.GlobalDrawer {
        id: drawer
        modal: !root.wideScreen
        width: Kirigami.Units.gridUnit * 14
        actions: [
            Kirigami.Action {
                text: "Aggiornamenti"
                icon.name: "system-software-update"
                checked: root.section === "updates"
                onTriggered: root.go("updates")
            },
            Kirigami.Action {
                text: "Installati"
                icon.name: "view-list-details"
                checked: root.section === "installed"
                onTriggered: root.go("installed")
            },
            Kirigami.Action {
                text: "Esplora"
                icon.name: "search"
                checked: root.section === "search"
                onTriggered: root.go("search")
            },
            Kirigami.Action { separator: true },
            Kirigami.Action { text: "Installa da file locale…"; icon.name: "document-open" },
            Kirigami.Action { text: "Installa da GitHub…"; icon.name: "vcs-branch" },
            Kirigami.Action {
                text: "Altre azioni"
                icon.name: "overflow-menu"
                Kirigami.Action { text: "Importa applicazioni"; icon.name: "document-import" }
                Kirigami.Action { text: "Esporta applicazioni"; icon.name: "document-export" }
                Kirigami.Action { text: "Aggiornamento completo (ujust)"; icon.name: "system-run" }
                Kirigami.Action { text: "Aggiorna le ricette di ScramJet"; icon.name: "view-refresh" }
                Kirigami.Action { text: "Ripristina"; icon.name: "edit-undo" }
            },
            Kirigami.Action { separator: true },
            Kirigami.Action { text: "Informazioni su bauh"; icon.name: "help-about" }
        ]
    }

    // ------------------------------------------------------------------ avanzamento delle azioni

    Component {
        id: busyBar
        QQC2.ToolBar {
            implicitHeight: bar.implicitHeight + Kirigami.Units.largeSpacing * 2

            RowLayout {
                id: bar
                anchors { fill: parent; leftMargin: Kirigami.Units.largeSpacing; rightMargin: Kirigami.Units.largeSpacing }
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Icon { source: "system-software-update"; Layout.preferredWidth: Kirigami.Units.iconSizes.medium; Layout.preferredHeight: Layout.preferredWidth }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing
                    QQC2.Label { text: root.busyText; Layout.fillWidth: true; elide: Text.ElideRight }
                    QQC2.ProgressBar { from: 0; to: 100; value: 42; Layout.fillWidth: true }
                }
                QQC2.Button { text: "Dettagli"; icon.name: "utilities-terminal"; flat: true }
                QQC2.Button { text: "Annulla"; icon.name: "dialog-cancel" }
            }
        }
    }

    pageStack.initialPage: updatesPage
    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.ToolBar
    pageStack.defaultColumnWidth: Kirigami.Units.gridUnit * 30

    // ------------------------------------------------------------------ componenti
    component GemChip: QQC2.Label {
        required property string gem
        text: root.gemNames[gem] || gem
        font: Kirigami.Theme.smallFont
        leftPadding: Kirigami.Units.smallSpacing * 2
        rightPadding: leftPadding
        topPadding: Kirigami.Units.smallSpacing / 2
        bottomPadding: topPadding
        background: Rectangle {
            radius: height / 2
            color: Qt.alpha(Kirigami.Theme.highlightColor, 0.15)
            border.color: Qt.alpha(Kirigami.Theme.highlightColor, 0.4)
        }
    }

    component AppIcon: Kirigami.Icon {
        required property string appIcon
        required property string gem
        source: appIcon
        fallback: "application-x-executable"
        Layout.preferredWidth: Kirigami.Units.iconSizes.large
        Layout.preferredHeight: Kirigami.Units.iconSizes.large
        Kirigami.Icon {  // il tipo di pacchetto, in basso a destra
            source: root.gemIcon(parent.gem)
            width: Kirigami.Units.iconSizes.small
            height: width
            anchors { right: parent.right; bottom: parent.bottom; rightMargin: -2; bottomMargin: -2 }
        }
    }

    // ------------------------------------------------------------------ Aggiornamenti
    Component {
        id: updatesPage
        Kirigami.ScrollablePage {
            title: "Aggiornamenti"
            footer: Loader { active: root.busy; sourceComponent: busyBar }  // the running action, no room when idle
            actions: [
                Kirigami.Action { text: "Aggiorna selezionati (3)"; icon.name: "system-software-update"; onTriggered: { root.busyText = "Aggiornamento di Easy Effects (1 di 3)…"; root.busy = true } }
            ]

            header: Kirigami.InlineMessage {
                visible: true
                position: Kirigami.InlineMessage.Position.Header
                type: Kirigami.MessageType.Positive
                text: "La versione di sistema 45.20261124.1 è pronta: riavvia per usarla."
                actions: [ Kirigami.Action { text: "Riavvia"; icon.name: "system-reboot" } ]
            }

            ListView {
                model: updatesModel
                section.property: "gem"
                section.delegate: Kirigami.ListSectionHeader {
                    required property string section
                    width: ListView.view.width
                    text: root.gemNames[section]
                }
                delegate: QQC2.ItemDelegate {
                    id: upd
                    required property int index
                    required property string name
                    required property string desc
                    required property string version
                    required property string newVersion
                    required property string gem
                    required property string appIcon
                    required property string size
                    required property bool selected
                    width: ListView.view.width
                    onClicked: root.openDetails(updatesModel.get(index))
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.largeSpacing
                        QQC2.CheckBox { checked: upd.selected; onToggled: updatesModel.setProperty(upd.index, "selected", checked) }
                        AppIcon { appIcon: upd.appIcon; gem: upd.gem }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            Kirigami.Heading { text: upd.name; level: 4; Layout.fillWidth: true; elide: Text.ElideRight }
                            QQC2.Label { text: upd.desc; opacity: 0.7; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                        ColumnLayout {
                            spacing: 0
                            QQC2.Label {
                                Layout.alignment: Qt.AlignRight
                                text: upd.version + "  →  <b>" + upd.newVersion + "</b>"
                                textFormat: Text.StyledText
                            }
                            QQC2.Label { Layout.alignment: Qt.AlignRight; text: upd.size; opacity: 0.6; font: Kirigami.Theme.smallFont }
                        }
                        QQC2.ToolButton { icon.name: "media-playback-pause"; QQC2.ToolTip.text: "Ignora questo aggiornamento"; QQC2.ToolTip.visible: hovered }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Installati
    Component {
        id: installedPage
        Kirigami.ScrollablePage {
            id: instPage
            title: "Installati"
            footer: Loader { active: root.busy; sourceComponent: busyBar }  // the running action, no room when idle
            property string typeFilter: ""
            property string text: ""

            actions: [
                Kirigami.Action { text: "Solo applicazioni"; checkable: true; checked: true }
            ]

            header: QQC2.Control {
                padding: Kirigami.Units.largeSpacing
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.largeSpacing
                    Kirigami.SearchField {
                        Layout.fillWidth: true
                        placeholderText: "Filtra gli installati…"
                        onTextChanged: instPage.text = text.toLowerCase()
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Repeater {
                            model: ["", "flatpak", "appimage", "brew", "cargo", "kde", "scramjet", "ostree"]
                            delegate: Kirigami.Chip {
                                required property string modelData
                                text: modelData === "" ? "Tutti" : root.gemNames[modelData]
                                icon.source: modelData === "" ? "" : root.gemIcon(modelData)
                                closable: false
                                checkable: true
                                checked: instPage.typeFilter === modelData
                                onClicked: instPage.typeFilter = modelData
                            }
                        }
                    }
                }
            }

            ListView {
                model: installedModel
                delegate: QQC2.ItemDelegate {
                    id: inst
                    required property int index
                    required property string name
                    required property string desc
                    required property string version
                    required property string gem
                    required property string origin
                    required property string appIcon
                    required property bool runnable
                    width: ListView.view.width
                    visible: (instPage.typeFilter === "" || instPage.typeFilter === gem)
                             && (instPage.text === "" || name.toLowerCase().indexOf(instPage.text) >= 0)
                    height: visible ? implicitHeight : 0
                    onClicked: root.openDetails(installedModel.get(index))
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.largeSpacing
                        AppIcon { appIcon: inst.appIcon; gem: inst.gem }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            RowLayout {
                                Kirigami.Heading { text: inst.name; level: 4; elide: Text.ElideRight }
                                QQC2.Label { text: inst.version; opacity: 0.6 }
                            }
                            QQC2.Label { text: inst.desc; opacity: 0.7; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                        GemChip { gem: inst.gem }
                        QQC2.ToolButton { icon.name: "media-playback-start"; visible: inst.runnable; QQC2.ToolTip.text: "Avvia"; QQC2.ToolTip.visible: hovered }
                        QQC2.ToolButton { icon.name: "edit-delete-remove"; QQC2.ToolTip.text: "Disinstalla"; QQC2.ToolTip.visible: hovered }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Esplora / Cerca
    Component {
        id: searchPage
        Kirigami.ScrollablePage {
            id: sPage
            title: "Esplora"
            footer: Loader { active: root.busy; sourceComponent: busyBar }  // the running action, no room when idle
            property string query: ""
            onQueryChanged: if (searchField.text !== query) searchField.text = query

            // the first letter typed anywhere in the window (see run.py): the search starts with it
            function startTyping(text) {
                searchField.text = text
                searchField.forceActiveFocus()
                searchField.cursorPosition = text.length
            }

            header: QQC2.Control {
                padding: Kirigami.Units.largeSpacing
                contentItem: Kirigami.SearchField {
                    id: searchField
                    placeholderText: "Cerca tra Flatpak, AppImage, Homebrew, Cargo, KDE Store, ScramJet, RPM…"
                    autoAccept: true  // searches while typing (after a short pause)
                    onAccepted: sPage.query = text
                }
            }

            ColumnLayout {
            spacing: 0

            Kirigami.CardsLayout {
                Layout.fillWidth: true
                visible: sPage.query === ""
                maximumColumns: 3
                Repeater {
                    model: [
                        { n: "Blender", d: "Grafica 3D", i: "blender", g: "flatpak" },
                        { n: "Kdenlive", d: "Editor video", i: "kdenlive", g: "flatpak" },
                        { n: "Glass", d: "Effetto Glass per KWin", i: "preferences-desktop-effects", g: "scramjet" },
                        { n: "Obsidian", d: "Note in Markdown", i: "accessories-text-editor", g: "flatpak" },
                        { n: "btop", d: "Monitor delle risorse", i: "utilities-system-monitor", g: "brew" },
                        { n: "Caelestia", d: "Tema per Plasma", i: "preferences-desktop-theme", g: "scramjet" }
                    ]
                    delegate: Kirigami.Card {
                        required property var modelData
                        banner.title: modelData.n
                        banner.titleIcon: modelData.i
                        contentItem: RowLayout {
                            QQC2.Label { text: modelData.d; Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.8 }
                            GemChip { gem: modelData.g }
                        }
                        actions: [ Kirigami.Action { text: "Installa"; icon.name: "download" } ]
                    }
                }
            }

            Repeater {
                model: sPage.query !== "" ? searchModel : null
                delegate: QQC2.ItemDelegate {
                    id: res
                    Layout.fillWidth: true
                    visible: (name + " " + desc).toLowerCase().indexOf(sPage.query.toLowerCase()) >= 0
                    required property int index
                    required property string name
                    required property string desc
                    required property string version
                    required property string gem
                    required property string origin
                    required property string appIcon
                    onClicked: root.openDetails(searchModel.get(index))
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.largeSpacing
                        AppIcon { appIcon: res.appIcon; gem: res.gem }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            RowLayout {
                                Kirigami.Heading { text: res.name; level: 4 }
                                QQC2.Label { text: res.version; opacity: 0.6 }
                            }
                            QQC2.Label { text: res.desc + "  ·  " + res.origin; opacity: 0.7; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                        GemChip { gem: res.gem }
                        QQC2.Button { text: "Installa"; icon.name: "download" }
                    }
                }
            }
            }
        }
    }

    // ------------------------------------------------------------------ Dettagli
    Component {
        id: detailsPage
        Kirigami.ScrollablePage {
            id: dPage
            property var pkg
            title: pkg ? pkg.name : ""
            footer: Loader { active: root.busy; sourceComponent: busyBar }  // the running action, no room when idle
            readonly property var extra: root.extraInfo(pkg)
            readonly property bool isInstalled: pkg ? pkg.installed !== false : false

            ColumnLayout {
                spacing: Kirigami.Units.largeSpacing

                // testata: icona, nome, autore, tipo e i bottoni principali
                RowLayout {
                    Layout.margins: Kirigami.Units.largeSpacing * 2
                    Layout.bottomMargin: 0
                    spacing: Kirigami.Units.largeSpacing * 2
                    Kirigami.Icon {
                        source: dPage.pkg ? dPage.pkg.appIcon : ""
                        fallback: "application-x-executable"
                        Layout.preferredWidth: Kirigami.Units.iconSizes.enormous
                        Layout.preferredHeight: Kirigami.Units.iconSizes.enormous
                        Layout.alignment: Qt.AlignTop
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing
                        Kirigami.Heading { text: dPage.pkg ? dPage.pkg.name : ""; level: 1; Layout.fillWidth: true; elide: Text.ElideRight }
                        QQC2.Label { text: dPage.extra.author; opacity: 0.7 }
                        RowLayout {
                            spacing: Kirigami.Units.smallSpacing
                            GemChip { gem: dPage.pkg ? dPage.pkg.gem : "" }
                            QQC2.Label { text: dPage.pkg ? dPage.pkg.origin + "  ·  " + dPage.pkg.version : ""; opacity: 0.7 }
                        }
                        RowLayout {
                            Layout.topMargin: Kirigami.Units.largeSpacing
                            spacing: Kirigami.Units.smallSpacing
                            QQC2.Button {
                                visible: !dPage.isInstalled
                                text: "Installa"
                                icon.name: "download"
                                highlighted: true
                            }
                            QQC2.Button {
                                visible: dPage.isInstalled && dPage.pkg && dPage.pkg.newVersion !== undefined && dPage.pkg.newVersion !== ""
                                text: dPage.pkg && dPage.pkg.newVersion ? "Aggiorna a " + dPage.pkg.newVersion : ""
                                icon.name: "system-software-update"
                                highlighted: true
                            }
                            QQC2.Button {
                                visible: dPage.isInstalled && dPage.pkg && dPage.pkg.runnable === true
                                text: "Avvia"
                                icon.name: "media-playback-start"
                                highlighted: !(dPage.pkg && dPage.pkg.newVersion)
                            }
                            QQC2.Button {
                                visible: dPage.isInstalled
                                text: "Disinstalla"
                                icon.name: "edit-delete-remove"
                            }
                        }
                    }
                }

                // schermate (segnaposto nel mockup)
                QQC2.ScrollView {
                    Layout.fillWidth: true
                    Layout.leftMargin: Kirigami.Units.largeSpacing * 2
                    Layout.preferredHeight: Kirigami.Units.gridUnit * 11
                    QQC2.ScrollBar.vertical.policy: QQC2.ScrollBar.AlwaysOff
                    contentHeight: availableHeight
                    Row {
                        spacing: Kirigami.Units.largeSpacing
                        Repeater {
                            model: 3
                            delegate: Rectangle {
                                required property int index
                                width: Kirigami.Units.gridUnit * 17
                                height: Kirigami.Units.gridUnit * 10.5
                                radius: Kirigami.Units.cornerRadius * 2
                                gradient: Gradient {
                                    GradientStop { position: 0; color: Qt.alpha(Kirigami.Theme.highlightColor, 0.35) }
                                    GradientStop { position: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.08) }
                                }
                                Kirigami.Icon {
                                    anchors.centerIn: parent
                                    source: dPage.pkg ? dPage.pkg.appIcon : ""
                                    fallback: "image-x-generic"
                                    width: Kirigami.Units.iconSizes.huge
                                    height: width
                                    opacity: 0.5
                                }
                                QQC2.Label {
                                    anchors { left: parent.left; bottom: parent.bottom; margins: Kirigami.Units.largeSpacing }
                                    text: "Schermata " + (index + 1)
                                    opacity: 0.7
                                }
                            }
                        }
                    }
                }

                // descrizione lunga
                QQC2.Label {
                    Layout.fillWidth: true
                    Layout.leftMargin: Kirigami.Units.largeSpacing * 2
                    Layout.rightMargin: Kirigami.Units.largeSpacing * 2
                    text: dPage.extra.long
                    wrapMode: Text.WordWrap
                    textFormat: Text.StyledText
                }

                // collegamenti
                Flow {
                    Layout.fillWidth: true
                    Layout.leftMargin: Kirigami.Units.largeSpacing * 2
                    spacing: Kirigami.Units.smallSpacing
                    QQC2.Button { text: "Sito del progetto"; icon.name: "internet-services"; flat: true }
                    QQC2.Button { text: "Segnala un problema"; icon.name: "tools-report-bug"; flat: true }
                    QQC2.Button { text: "Dona"; icon.name: "help-donate"; flat: true; visible: dPage.extra.donate }
                    QQC2.Button { text: "Cronologia delle versioni"; icon.name: "view-history"; flat: true }
                }

                FormCard.FormHeader { title: "Informazioni" }
                FormCard.FormCard {
                    FormCard.FormTextDelegate { text: "Versione"; description: dPage.pkg ? dPage.pkg.version : "" }
                    FormCard.FormDelegateSeparator {}
                    FormCard.FormTextDelegate { text: "Origine"; description: dPage.pkg ? dPage.pkg.origin : "" }
                    FormCard.FormDelegateSeparator {}
                    FormCard.FormTextDelegate { text: "Licenza"; description: dPage.extra.license }
                    FormCard.FormDelegateSeparator {}
                    FormCard.FormTextDelegate { text: "Installazione"; description: dPage.isInstalled ? "utente (~/.local)" : "non installato" }
                    FormCard.FormDelegateSeparator {}
                    FormCard.FormTextDelegate { text: "Dimensione"; description: dPage.extra.size }
                }

                FormCard.FormHeader { title: "Ritocchi"; visible: dPage.pkg && dPage.pkg.gem === "flatpak" }
                FormCard.FormCard {
                    visible: dPage.pkg && dPage.pkg.gem === "flatpak"
                    FormCard.FormSwitchDelegate { text: "Usa il tema di sistema"; description: "Kvantum e icone dell'host"; checked: true }
                    FormCard.FormDelegateSeparator {}
                    FormCard.FormSwitchDelegate { text: "Accesso alla cartella personale"; checked: false }
                    FormCard.FormDelegateSeparator {}
                    FormCard.FormSwitchDelegate { text: "Wayland nativo"; checked: true }
                }

                FormCard.FormHeader { title: "Aggiornamenti"; visible: dPage.isInstalled }
                FormCard.FormCard {
                    visible: dPage.isInstalled
                    FormCard.FormSwitchDelegate { text: "Ignora gli aggiornamenti"; checked: false }
                }
            }
        }
    }
}
