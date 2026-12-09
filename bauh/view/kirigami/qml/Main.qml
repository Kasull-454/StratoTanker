// StratoTanker: bauh con Kirigami
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import QtQuick.Dialogs
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    title: "StratoTanker"
    width: Kirigami.Units.gridUnit * 62
    height: Kirigami.Units.gridUnit * 42
    // the type bar never shrinks below its text: the window is at least as wide as it
    minimumWidth: Math.max(Kirigami.Units.gridUnit * 26, typeBarMeasure.minimumWidth + Kirigami.Units.largeSpacing * 4)

    TypeBar { id: typeBarMeasure; visible: false }  // only measures the type bar

    property string section: "home"

    readonly property var sections: [
        { key: "home", text: "Home", icon: "go-home" },
        { key: "categories", text: "Categorie", icon: "view-grid" },
        { key: "bundles", text: "Bundle", icon: "package-x-generic" },
        { key: "search", text: "Cerca", icon: "search" },
        { key: "installed", text: "Installati", icon: "view-list-details" },
        { key: "updates", text: "Aggiornamenti", icon: "system-software-update" }
    ]

    function go(name) {
        root.section = name
        pageStack.clear()
        pageStack.push({ home: homePage, categories: categoriesPage, bundles: bundlesPage, search: searchPage,
                         installed: installedPage, updates: updatesPage }[name])
    }

    // a letter typed while no text field has the focus (see app.py): straight to the search, with that letter
    function typeToSearch(text) {
        if (root.section !== "search" || pageStack.depth > 1) go("search")
        pageStack.currentItem.startTyping(text)
    }

    // for the screenshots of the checks (STRATOTANKER_SHOTS)
    function shotState(state) {
        if (state === "search") { go("search"); pageStack.currentItem.startTyping("krita") }
        else if (state === "category") { go("categories"); pageStack.currentItem.open(backend.categories[0]) }
        else if (state === "dialog") { go("installed"); backend.installLocal() }
        else if (state === "output") { go("installed"); outputDialog.open() }
        else if (state === "cli") { go("categories"); pageStack.currentItem.open(backend.categories[backend.categories.length - 1]) }
        else if (state === "bundle-open") { go("bundles"); pageStack.currentItem.expand(0) }
        else if (state === "installed-open") { go("installed"); pageStack.currentItem.expand(0) }
        else if (state === "home-open") { go("home"); pageStack.currentItem.expand(1) }
        else if (state === "home-popular") { go("home"); backend.loadHome("popular") }
        else go(state)
    }

    Connections {
        target: backend
        function onMessage(title, body) { messageDialog.title = title; messageDialog.subtitle = body; messageDialog.open() }
    }

    Kirigami.PromptDialog {
        id: messageDialog
        standardButtons: Kirigami.Dialog.Ok
    }

    // ------------------------------------------------------------------ on top: the card (as in the Dux interface) and the tabs
    header: QQC2.Control {
        padding: Kirigami.Units.largeSpacing
        bottomPadding: 0
        background: Rectangle { color: Kirigami.Theme.backgroundColor }

        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing

            Rectangle {
                id: headerCard
                readonly property int buttonSize: Math.round(height * 0.66)  // the buttons: 66% of the card height
                Layout.fillWidth: true
                implicitHeight: card.implicitHeight + Kirigami.Units.largeSpacing * 2
                radius: Kirigami.Units.cornerRadius * 2
                color: Qt.alpha(Kirigami.Theme.textColor, 0.06)
                border.color: Qt.alpha(Kirigami.Theme.textColor, 0.08)

                RowLayout {
                    id: card
                    anchors { fill: parent; margins: Kirigami.Units.largeSpacing }
                    spacing: Kirigami.Units.largeSpacing

                    Kirigami.Icon {
                        source: backend.distroLogo
                        Layout.preferredWidth: Kirigami.Units.iconSizes.large
                        Layout.preferredHeight: Kirigami.Units.iconSizes.large
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.largeSpacing
                            Kirigami.Heading { text: backend.imageName; level: 1 }
                            QQC2.AbstractButton {  // the badge leads to the updates
                                visible: backend.updatesCount > 0
                                onClicked: root.go("updates")
                                contentItem: QQC2.Label {
                                    text: backend.updatesCount + " nuovi"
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
                            text: (backend.updatesCount ? backend.updatesCount + " aggiornamenti disponibili" : "tutto aggiornato")
                                  + "  ·  " + backend.installedCount + " installati"
                            opacity: 0.7
                            elide: Text.ElideRight
                        }
                    }

                    // on the right: a local package (the GitHub repositories are in the settings), then the menu
                    HeaderButton {
                        iconFile: backend.duxIcon("installed")
                        tip: "Installa un pacchetto locale (AppImage, Flatpak, RPM)"
                        enabled: !backend.busy
                        onClicked: backend.installLocal()
                    }
                    QQC2.ToolButton {
                        id: menuButton
                        Layout.preferredHeight: headerCard.buttonSize
                        Layout.preferredWidth: headerCard.buttonSize
                        icon.name: "application-menu"
                        checkable: true
                        checked: actionsMenu.visible
                        onClicked: actionsMenu.popup(menuButton, menuButton.width - actionsMenu.width, menuButton.height)
                        QQC2.ToolTip.text: "Altre azioni"
                        QQC2.ToolTip.visible: hovered && !actionsMenu.visible

                        // checking, ScramJet, the AppImage database, ujust update | output, settings (about, import and
                        // export are in the settings window)
                        QQC2.Menu {
                            id: actionsMenu
                            QQC2.MenuItem {
                                text: "Ricontrolla pacchetti e aggiornamenti"
                                icon.name: "view-refresh"
                                enabled: !backend.busy
                                onTriggered: backend.refresh()
                            }
                            ActionGroup { menu: actionsMenu; group: "menu"; before: menuSeparator }
                            QQC2.MenuSeparator { id: menuSeparator }
                            QQC2.MenuItem { text: "Output dell'ultima azione"; icon.name: "utilities-terminal"; onTriggered: outputDialog.open() }
                            QQC2.MenuItem { text: "Impostazioni"; icon.name: "configure"; onTriggered: backend.openSettings() }
                        }
                    }
                }

                // exactly in the middle of the card, whatever is on its sides
                QQC2.Button {
                    anchors.centerIn: parent
                    height: headerCard.buttonSize
                    visible: root.section === "updates" && backend.updatesCount > 0
                    text: "Aggiorna i selezionati (" + backend.updates.selectedCount + ")"
                    icon.source: backend.duxIcon("update")
                    icon.width: 22
                    icon.height: 22
                    enabled: !backend.busy && backend.updates.selectedCount > 0
                    onClicked: backend.upgradeSelected()
                }
            }

            // the sections, sharing the whole width
            RowLayout {
                Layout.fillWidth: true
                spacing: 0

                Repeater {
                    model: root.sections
                    delegate: QQC2.ToolButton {  // as the Dux tabs: icon above the text, a line under the current one
                        id: tab
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        text: modelData.text + (modelData.key === "updates" && backend.updatesCount ? "  ·  " + backend.updatesCount : "")
                        icon.name: modelData.icon
                        icon.width: Kirigami.Units.iconSizes.smallMedium
                        icon.height: Kirigami.Units.iconSizes.smallMedium
                        display: QQC2.AbstractButton.TextUnderIcon
                        flat: true
                        checked: root.section === modelData.key
                        onClicked: root.go(modelData.key)
                        font.bold: checked

                        QQC2.BusyIndicator {  // the updates are checked in the background
                            visible: modelData.key === "updates" && backend.checking
                            running: visible
                            width: Kirigami.Units.iconSizes.small
                            height: width
                            anchors { right: parent.right; top: parent.top; margins: Kirigami.Units.smallSpacing }
                            QQC2.ToolTip.text: backend.checkingText
                            QQC2.ToolTip.visible: busyHover.hovered
                            HoverHandler { id: busyHover }
                        }

                        Rectangle {
                            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                            height: 3
                            radius: 1.5
                            color: Kirigami.Theme.highlightColor
                            visible: tab.checked
                        }
                    }
                }
            }
        }
    }

    // the photos of a package, large
    ScreenshotViewer { id: screenshotViewer }

    function showScreenshots(urls, index) { screenshotViewer.show(urls, index) }

    // ------------------------------------------------------------------ the actions: questions, messages, output
    ActionDialog { id: actionDialog }

    Connections {
        target: backend.actionWatcher
        function onConfirmRequested(request) { actionDialog.ask(request) }
        function onMessageRequested(title, body, kind) {
            messageDialog.title = title
            messageDialog.subtitle = body.replace(/<[^>]+>/g, "")
            messageDialog.open()
        }
    }

    Connections {
        target: backend
        function onActionFinished(what, success) {
            if (!success && backend.log.trim() !== "") outputDialog.open()
        }
    }

    // the pseudo-terminal: the output of the commands of the action, in a pop-up window
    Kirigami.Dialog {
        id: outputDialog
        title: "Output"
        preferredWidth: Math.min(Kirigami.Units.gridUnit * 50, root.width - Kirigami.Units.gridUnit * 2)
        preferredHeight: Math.min(Kirigami.Units.gridUnit * 30, root.height - Kirigami.Units.gridUnit * 2)
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: "Esporta log"
                icon.name: "document-save-as"
                enabled: backend.log.trim() !== ""
                onTriggered: saveLogDialog.open()
            },
            Kirigami.Action { text: "Chiudi"; icon.name: "dialog-close"; onTriggered: outputDialog.close() }
        ]

        FileDialog {  // the output as a text file
            id: saveLogDialog
            fileMode: FileDialog.SaveFile
            nameFilters: ["File di testo (*.txt)"]
            defaultSuffix: "txt"
            currentFolder: backend.homeFolder
            selectedFile: backend.homeFolder + "/" + backend.logFileName()
            onAccepted: backend.saveLog(decodeURIComponent(selectedFile.toString().replace("file://", "")))
        }

        // the dialog's own scroll view would grow with the text: an item as high as the dialog, with the log's own
        // scroll view in it (the wheel and the touchpad scroll it; it follows the last line unless scrolled up)
        Item {
            implicitWidth: Kirigami.Units.gridUnit * 20
            implicitHeight: Kirigami.Units.gridUnit * 10
            height: outputDialog.contentItem ? outputDialog.contentItem.availableHeight : implicitHeight

            QQC2.ScrollView {
                id: outputScroll
                anchors.fill: parent
                QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff

                readonly property Flickable flick: contentItem as Flickable
                property bool follow: true   // at the last line: stays there while the output grows
                property bool moving: false  // the view is being moved here, not by the user

                // the text area keeps its cursor in view: at the end while following, on a visible line otherwise
                function toEnd() {
                    if (!flick) return
                    moving = true
                    outputText.cursorPosition = outputText.length
                    flick.contentY = Math.max(0, flick.contentHeight - flick.height)
                    moving = false
                }

                Connections {
                    target: outputScroll.flick
                    function onContentHeightChanged() { if (outputScroll.follow) outputScroll.toEnd() }
                    function onHeightChanged() { if (outputScroll.follow) outputScroll.toEnd() }
                    function onContentYChanged() {
                        const f = outputScroll.flick
                        if (outputScroll.moving) return
                        outputScroll.follow = f.contentY >= f.contentHeight - f.height - 4
                        if (!outputScroll.follow && outputText.selectedText === "") {
                            outputScroll.moving = true
                            outputText.cursorPosition = outputText.positionAt(0, f.contentY + f.height / 2)
                            outputScroll.moving = false
                        }
                    }
                }

                QQC2.TextArea {
                    id: outputText
                    readOnly: true
                    wrapMode: Text.WrapAnywhere
                    textFormat: TextEdit.PlainText
                    font.family: "monospace"
                    // only the new lines are added: setting the whole text again would bring the view back to the top
                    property bool empty: true
                    function sync() {
                        const log = backend.log
                        if (!log) { text = "Nessun output."; empty = true }
                        else if (empty || !log.startsWith(text)) { text = log; empty = false }
                        else if (log.length > length) insert(length, log.substring(length))
                    }
                    Component.onCompleted: sync()
                    Connections { target: backend; function onLogChanged() { outputText.sync() } }
                    background: Rectangle { color: Qt.darker(Kirigami.Theme.backgroundColor, 1.4); radius: Kirigami.Units.cornerRadius }
                }
            }
        }

        onOpened: { outputScroll.follow = true; outputScroll.toEnd() }
    }

    Kirigami.PromptDialog {
        id: uninstallDialog
        property string modelName
        property int row: -1
        property string name
        title: "Disinstalla"
        subtitle: "Disinstallare " + name + "?"
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action { text: "Disinstalla"; icon.name: "edit-delete-remove"; onTriggered: { uninstallDialog.close(); backend.uninstall(uninstallDialog.modelName, uninstallDialog.row) } },
            Kirigami.Action { text: "Annulla"; icon.name: "dialog-cancel"; onTriggered: uninstallDialog.close() }
        ]
    }

    function askUninstall(modelName, row, name) {
        uninstallDialog.modelName = modelName
        uninstallDialog.row = row
        uninstallDialog.name = name
        uninstallDialog.open()
    }

    // the running action, at the bottom of the window
    // (a Loader kept its last height once the action ended: an empty bar stayed at the bottom; hidden, it takes no space)
    footer: QQC2.ToolBar {
        visible: backend.busy
        implicitHeight: busyRow.implicitHeight + Kirigami.Units.largeSpacing * 2
        RowLayout {
            id: busyRow
            anchors { fill: parent; leftMargin: Kirigami.Units.largeSpacing; rightMargin: Kirigami.Units.largeSpacing }
            spacing: Kirigami.Units.largeSpacing
            QQC2.BusyIndicator { running: true; Layout.preferredWidth: Kirigami.Units.iconSizes.medium; Layout.preferredHeight: Layout.preferredWidth }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                QQC2.Label { text: backend.busyText; Layout.fillWidth: true; Layout.preferredWidth: 1; elide: Text.ElideRight }
                QQC2.ProgressBar {
                    Layout.fillWidth: true
                    from: 0
                    to: 100
                    value: Math.max(0, backend.progress)
                    indeterminate: backend.progress < 0
                }
            }
            QQC2.Button { text: "Output"; icon.name: "utilities-terminal"; flat: true; onClicked: outputDialog.open() }
            QQC2.Button { text: "Interrompi"; icon.name: "process-stop"; flat: true; onClicked: backend.stopAction() }
        }
    }


    pageStack.initialPage: homePage
    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.None  // the tabs say where you are: no title row
    pageStack.defaultColumnWidth: root.width  // one column: the bars open in place

    // the actions of the gems of a group, put in a menu (before an item of it, or at the end)
    component ActionGroup: Instantiator {
        id: actionGroup
        required property QQC2.Menu menu
        property string group
        property var before: null
        model: backend.actions.filter(a => a.group === actionGroup.group)
        delegate: QQC2.MenuItem {
            required property var modelData
            text: modelData.label
            icon.source: modelData.icon
            enabled: !backend.busy
            onTriggered: backend.runAction(modelData.key)
        }
        onObjectAdded: (index, object) => {
            let at = menu.count
            for (let i = 0; before && i < menu.count; i++)
                if (menu.itemAt(i) === before) { at = i; break }
            menu.insertItem(at, object)
        }
        onObjectRemoved: (index, object) => menu.removeItem(object)
    }

    component HeaderButton: QQC2.ToolButton {
        required property string iconFile  // a Bauh DuxDepot svg, drawn at 22px
        required property string tip
        Layout.preferredWidth: headerCard.buttonSize
        Layout.preferredHeight: headerCard.buttonSize
        icon.source: iconFile
        icon.width: 22
        icon.height: 22
        QQC2.ToolTip.text: tip
        QQC2.ToolTip.visible: hovered
    }

    // the pages: no side padding (the cards keep the same edges as the card on top) and the scroll bar over the rows,
    // only while scrolling (the lists put an OverlayScrollBar of their own)
    component StPage: Kirigami.ScrollablePage {
        leftPadding: 0
        rightPadding: 0
        verticalScrollBarPolicy: QQC2.ScrollBar.AlwaysOff
    }

    // a list of package bars that open in place
    component PackageList: ListView {
        QQC2.ScrollBar.vertical: OverlayScrollBar {}
        property int expandedIndex: -1
        property string modelName
        onModelChanged: expandedIndex = -1
        reuseItems: false
        spacing: 0
    }

    // ------------------------------------------------------------------ Home
    Component {
        id: homePage
        StPage {
            id: hPage
            property int featured: 0

            function expand(i) { homeList.expandedIndex = i }

            Timer {  // the banner shows the first apps of the list, one after the other
                interval: 7000
                repeat: true
                running: backend.home.count > 1
                onTriggered: hPage.featured = (hPage.featured + 1) % Math.min(5, backend.home.count)
            }

            PackageList {
                id: homeList
                model: backend.home
                modelName: "home"
                delegate: PackageRow { modelName: "home"; listModel: backend.home }

                header: ColumnLayout {
                    width: homeList.width
                    spacing: Kirigami.Units.largeSpacing

                    // the small banner on top
                    QQC2.ItemDelegate {
                        id: banner
                        Layout.fillWidth: true
                        Layout.leftMargin: Kirigami.Units.largeSpacing
                        Layout.rightMargin: Kirigami.Units.largeSpacing
                        Layout.topMargin: Kirigami.Units.largeSpacing
                        Layout.preferredHeight: Kirigami.Units.gridUnit * 6
                        visible: backend.home.count > 0
                        readonly property var pkg: backend.home.count > 0 ? backend.home.get(Math.min(hPage.featured, backend.home.count - 1)) : ({})
                        onClicked: homeList.expandedIndex = hPage.featured
                        leftInset: 0  // the style's insets would move it off the edges of the rows
                        rightInset: 0
                        topInset: 0
                        bottomInset: 0

                        background: Rectangle {
                            radius: Kirigami.Units.cornerRadius * 3
                            gradient: Gradient {
                                orientation: Gradient.Horizontal
                                GradientStop { position: 0; color: Qt.alpha(Kirigami.Theme.highlightColor, 0.55) }
                                GradientStop { position: 1; color: Qt.alpha(Kirigami.Theme.highlightColor, 0.12) }
                            }
                        }
                        contentItem: RowLayout {
                            spacing: Kirigami.Units.gridUnit
                            Item { Layout.preferredWidth: Kirigami.Units.gridUnit }
                            AppIcon { appIcon: banner.pkg.appIcon || ""; gemIcon: ""; size: Kirigami.Units.iconSizes.huge }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: Kirigami.Units.smallSpacing
                                QQC2.Label { text: "In evidenza"; opacity: 0.7; font: Kirigami.Theme.smallFont }
                                Kirigami.Heading { text: banner.pkg.name || ""; level: 1; Layout.fillWidth: true; elide: Text.ElideRight }
                                QQC2.Label { text: banner.pkg.desc || ""; Layout.fillWidth: true; elide: Text.ElideRight }
                            }
                            Row {  // which one of the first five
                                spacing: Kirigami.Units.smallSpacing
                                Layout.alignment: Qt.AlignBottom | Qt.AlignRight
                                Layout.rightMargin: Kirigami.Units.gridUnit
                                Layout.bottomMargin: Kirigami.Units.largeSpacing
                                Repeater {
                                    model: Math.min(5, backend.home.count)
                                    delegate: Rectangle {
                                        required property int index
                                        width: 7; height: 7; radius: 3.5
                                        color: Kirigami.Theme.textColor
                                        opacity: index === hPage.featured ? 0.9 : 0.3
                                    }
                                }
                            }
                        }
                    }

                    // the lists: new, recently updated, trending, popular (as wide as the type bar at least)
                    SegmentBar {
                        Layout.fillWidth: true
                        Layout.minimumWidth: typeBarMeasure.minimumWidth
                        Layout.leftMargin: Kirigami.Units.largeSpacing
                        Layout.rightMargin: Kirigami.Units.largeSpacing
                        Layout.bottomMargin: Kirigami.Units.smallSpacing
                        items: backend.homeLists
                        current: backend.homeList
                        onChosen: key => { homeList.expandedIndex = -1; hPage.featured = 0; backend.loadHome(key) }
                    }
                }

                Kirigami.PlaceholderMessage {
                    anchors.centerIn: parent
                    visible: backend.home.count === 0
                    icon.name: backend.homeLoading ? "" : "go-home"
                    text: backend.homeLoading ? "Caricamento…" : "Nessuna app"
                    QQC2.BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: backend.homeLoading; visible: running }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Categories
    Component {
        id: categoriesPage
        StPage {
            id: cPage
            property var current: null  // the category open, null for the list of categories

            function open(cat) { current = cat; backend.loadCategory(cat.key) }

            header: QQC2.ToolBar {
                visible: cPage.current !== null
                contentItem: RowLayout {
                    QQC2.ToolButton { icon.name: "go-previous"; text: "Categorie"; onClicked: cPage.current = null }
                    Kirigami.Heading { text: cPage.current ? cPage.current.label : ""; level: 3; Layout.fillWidth: true }
                    QQC2.BusyIndicator { running: backend.categoryLoading; visible: running; Layout.preferredHeight: Kirigami.Units.iconSizes.medium }
                }
            }

            ListView {
                id: catList
                QQC2.ScrollBar.vertical: OverlayScrollBar {}
                model: cPage.current === null ? backend.categories : backend.category
                property int expandedIndex: -1
                onModelChanged: expandedIndex = -1

                delegate: Loader {
                    id: catDelegate
                    required property int index
                    required property var model
                    width: ListView.view.width
                    sourceComponent: cPage.current === null ? categoryBar : appBar

                    Component {
                        id: categoryBar
                        QQC2.ItemDelegate {  // a bar like the package ones: the category
                            width: catDelegate.width
                            onClicked: cPage.open(catDelegate.model.modelData)
                            leftInset: Kirigami.Units.largeSpacing
                            rightInset: Kirigami.Units.largeSpacing
                            topInset: 3
                            bottomInset: 3
                            leftPadding: leftInset + Kirigami.Units.largeSpacing
                            rightPadding: rightInset + Kirigami.Units.largeSpacing
                            topPadding: topInset + Kirigami.Units.smallSpacing * 1.5
                            bottomPadding: bottomInset + Kirigami.Units.smallSpacing * 1.5
                            background: CardBackground { hovered: parent.hovered }
                            contentItem: RowLayout {
                                spacing: Kirigami.Units.largeSpacing
                                AppIcon { appIcon: catDelegate.model.modelData.icon; gemIcon: ""; size: Kirigami.Units.iconSizes.medium }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    QQC2.Label { text: catDelegate.model.modelData.label; font.bold: true; font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.1 }
                                    QQC2.Label { text: catDelegate.model.modelData.desc; opacity: 0.7; Layout.fillWidth: true; elide: Text.ElideRight }
                                }
                                Kirigami.Icon { source: "go-next"; Layout.preferredWidth: Kirigami.Units.iconSizes.small; Layout.preferredHeight: Layout.preferredWidth; opacity: 0.5 }
                            }
                        }
                    }
                    Component {
                        id: appBar
                        PackageRow {
                            index: catDelegate.index
                            model: catDelegate.model
                            modelName: "category"
                            listModel: backend.category
                            view: catList
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Bundles
    Component {
        id: bundlesPage
        StPage {
            function expand(i) { bundleList.expandedIndex = i }

            ListView {
                id: bundleList
                QQC2.ScrollBar.vertical: OverlayScrollBar {}
                model: backend.bundles
                property int expandedIndex: -1

                delegate: QQC2.ItemDelegate {
                    id: bundle
                    required property int index
                    required property var modelData
                    readonly property bool expanded: ListView.view.expandedIndex === index
                    width: ListView.view.width
                    onClicked: ListView.view.expandedIndex = expanded ? -1 : index
                    leftInset: Kirigami.Units.largeSpacing
                    rightInset: Kirigami.Units.largeSpacing
                    topInset: 3
                    bottomInset: 3
                    leftPadding: leftInset + Kirigami.Units.largeSpacing
                    rightPadding: rightInset + Kirigami.Units.largeSpacing
                    topPadding: topInset + Kirigami.Units.smallSpacing * 1.5
                    bottomPadding: bottomInset + Kirigami.Units.smallSpacing * 1.5
                    background: CardBackground { hovered: bundle.hovered; open: bundle.expanded }

                    contentItem: ColumnLayout {
                        spacing: Kirigami.Units.largeSpacing

                        RowLayout {
                            id: bundleBar
                            spacing: Kirigami.Units.largeSpacing
                            AppIcon { appIcon: bundle.modelData.icon; gemIcon: ""; size: Kirigami.Units.iconSizes.medium }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                RowLayout {
                                    QQC2.Label { text: bundle.modelData.name; font.bold: true; font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.1 }
                                    GemChip { visible: bundle.modelData.status !== ""; label: bundle.modelData.status }
                                }
                                QQC2.Label { text: bundle.modelData.desc; opacity: 0.7; Layout.fillWidth: true; elide: Text.ElideRight }
                            }
                            Row {  // the programs, small
                                spacing: -Kirigami.Units.smallSpacing
                                visible: !bundle.expanded
                                Repeater {
                                    model: bundle.modelData.items.slice(0, 5)
                                    delegate: Kirigami.Icon {
                                        required property var modelData
                                        source: modelData.icon
                                        fallback: "application-x-executable"
                                        width: Kirigami.Units.iconSizes.medium
                                        height: width
                                    }
                                }
                            }
                            GemChip { label: ({ "set": "Insieme", "workaround": "Con workaround", "scramjet": "ScramJet" })[bundle.modelData.kind] || bundle.modelData.kind }
                            Kirigami.Icon { source: bundle.expanded ? "arrow-up" : "arrow-down"; Layout.preferredWidth: Kirigami.Units.iconSizes.small; Layout.preferredHeight: Layout.preferredWidth; opacity: 0.5 }
                        }

                        ColumnLayout {  // open: the programs of the bundle
                            visible: bundle.expanded
                            Layout.fillWidth: true
                            Layout.minimumHeight: visible ? bundleBar.height * 4 : 0
                            spacing: Kirigami.Units.smallSpacing

                            Repeater {
                                model: bundle.expanded ? bundle.modelData.items : []
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    spacing: Kirigami.Units.largeSpacing
                                    Kirigami.Icon { source: modelData.icon; fallback: "application-x-executable"; Layout.preferredWidth: Kirigami.Units.iconSizes.medium; Layout.preferredHeight: Layout.preferredWidth }
                                    QQC2.Label { text: modelData.name; font.bold: true }
                                    QQC2.Label { text: modelData.id; opacity: 0.5; elide: Text.ElideRight; Layout.fillWidth: true }
                                    GemChip { visible: modelData.note !== ""; label: modelData.note }
                                    QQC2.Label { text: backend.gemLabel(modelData.gem); opacity: 0.6 }
                                }
                            }
                            RowLayout {
                                Layout.topMargin: Kirigami.Units.largeSpacing
                                QQC2.Button {
                                    text: "Installa tutto (" + bundle.modelData.items.length + ")"
                                    icon.name: "download"
                                    enabled: !backend.busy && bundle.modelData.status === ""
                                    onClicked: backend.installBundle(bundle.index)
                                }
                                QQC2.Label {
                                    visible: bundle.modelData.kind === "workaround"
                                    text: "I workaround indicati vengono applicati dopo l'installazione."
                                    opacity: 0.6
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Search
    Component {
        id: searchPage
        StPage {
            function startTyping(text) {
                searchField.text = text
                searchField.forceActiveFocus()
                searchField.cursorPosition = text.length
            }

            header: QQC2.Control {
                padding: Kirigami.Units.largeSpacing
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.largeSpacing
                    Kirigami.SearchField {
                        id: searchField
                        objectName: "searchField"  // for the checks
                        Layout.fillWidth: true
                        placeholderText: "Cerca tra Flatpak, AppImage, Homebrew, Cargo, KDE Store, ScramJet, RPM…"
                        autoAccept: true  // searches while typing (after a short pause)
                        delaySearch: true
                        onAccepted: backend.search(text)
                    }
                    TypeBar { id: searchTypes; Layout.fillWidth: true }
                }
            }

            PackageList {
                model: backend.results
                modelName: "results"
                // Kirigami gives the focus to the list of the page when it becomes the current one: it goes to the
                // field, so the next letters are typed after the first one (instead of starting the search again)
                onActiveFocusChanged: if (activeFocus) searchField.forceActiveFocus()
                delegate: PackageRow {
                    modelName: "results"
                    listModel: backend.results
                    filteredOut: searchTypes.current !== "" && searchTypes.current !== model.gem
                }

                Kirigami.PlaceholderMessage {
                    anchors.centerIn: parent
                    width: parent.width - Kirigami.Units.gridUnit * 4
                    visible: parent.count === 0
                    icon.name: backend.searching ? "" : "search"
                    text: backend.searching ? "Ricerca in corso…" : searchField.text ? "Nessun risultato" : "Cerca un'applicazione"
                    explanation: searchField.text ? "" : "Inizia a digitare da qualunque pagina: la ricerca parte subito."
                    QQC2.BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: backend.searching; visible: running }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Installed
    Component {
        id: installedPage
        StPage {
            id: instPage
            property string typeFilter: ""
            property string text: ""

            function expand(i) { instList.expandedIndex = i }

            header: QQC2.Control {
                padding: Kirigami.Units.largeSpacing
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.largeSpacing
                    Kirigami.SearchField {
                        Layout.fillWidth: true
                        placeholderText: "Filtra gli installati…"
                        autoAccept: false
                        onTextChanged: instPage.text = text.toLowerCase()
                    }
                    TypeBar {
                        Layout.fillWidth: true
                        current: instPage.typeFilter
                        onCurrentChanged: instPage.typeFilter = current
                    }
                }
            }

            PackageList {
                id: instList
                model: backend.installed
                modelName: "installed"
                delegate: PackageRow {
                    modelName: "installed"
                    listModel: backend.installed
                    filteredOut: !((instPage.typeFilter === "" || instPage.typeFilter === model.gem)
                                   && (instPage.text === "" || model.name.toLowerCase().indexOf(instPage.text) >= 0))
                }

                Kirigami.PlaceholderMessage {
                    anchors.centerIn: parent
                    visible: parent.count === 0
                    text: backend.checking ? "Lettura dei pacchetti installati…" : "Nessun pacchetto"
                    QQC2.BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: backend.checking; visible: running }
                }
            }
        }
    }

    // ------------------------------------------------------------------ Updates
    Component {
        id: updatesPage
        StPage {
            PackageList {
                model: backend.updates
                modelName: "updates"
                section.property: "gem"
                section.delegate: Kirigami.ListSectionHeader {
                    required property string section
                    width: ListView.view.width
                    text: backend.gemLabel(section)
                }
                delegate: PackageRow { modelName: "updates"; listModel: backend.updates; selectable: true }

                Kirigami.PlaceholderMessage {
                    anchors.centerIn: parent
                    width: parent.width - Kirigami.Units.gridUnit * 4
                    visible: parent.count === 0
                    icon.name: backend.checking ? "" : "checkmark"
                    text: backend.checking ? "Controllo degli aggiornamenti in corso…" : "Tutto aggiornato"
                    explanation: backend.checking ? backend.checkingText : ""
                    QQC2.BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: backend.checking; visible: running }
                }
            }
        }
    }
}
