// A package bar: a click opens it in place (about five times taller) with its information and photos
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ItemDelegate {
    id: rowItem
    required property int index
    required property var model   // the roles of the row
    property string modelName     // set by the list: 'installed', 'updates', 'results', 'category'
    property QtObject listModel   // the PackageModel
    property bool selectable: false
    property bool filteredOut: false
    property Item view: ListView.view  // the list (given explicitly when the bar is inside a Loader)

    readonly property bool expanded: view !== null && view.expandedIndex === index

    width: view ? view.width : implicitWidth
    visible: !filteredOut
    height: filteredOut ? 0 : implicitHeight
    onClicked: view.expandedIndex = expanded ? -1 : index

    // as the Bauh DuxDepot rows: separate cards (the gap is in the insets: hidden rows leave none)
    leftInset: Kirigami.Units.largeSpacing
    rightInset: Kirigami.Units.largeSpacing
    topInset: 3
    bottomInset: 3
    leftPadding: leftInset + Kirigami.Units.largeSpacing
    rightPadding: rightInset + Kirigami.Units.largeSpacing
    topPadding: topInset + Kirigami.Units.smallSpacing * 1.5
    bottomPadding: bottomInset + Kirigami.Units.smallSpacing * 1.5
    background: CardBackground { hovered: rowItem.hovered; open: rowItem.expanded }

    contentItem: ColumnLayout {
        spacing: Kirigami.Units.largeSpacing

        RowLayout {
            id: bar
            spacing: Kirigami.Units.largeSpacing

            QQC2.CheckBox {
                visible: rowItem.selectable
                checked: rowItem.model.selected
                onToggled: rowItem.listModel.setSelected(rowItem.index, checked)
            }
            AppIcon { appIcon: rowItem.model.appIcon; gemIcon: ""; size: Kirigami.Units.iconSizes.medium }

            ColumnLayout {  // name and version (accent color), description
                Layout.fillWidth: true
                spacing: 0
                QQC2.Label {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    textFormat: Text.StyledText
                    font.bold: true
                    font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.1
                    text: rowItem.model.name.replace(/&/g, "&amp;").replace(/</g, "&lt;")
                          + (rowItem.selectable || !rowItem.model.version ? ""
                             : "&nbsp;&nbsp;&nbsp;<font color='" + Kirigami.Theme.highlightColor + "'>"
                               + rowItem.model.version.replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</font>")
                }
                QQC2.Label { text: rowItem.model.desc; opacity: 0.7; Layout.fillWidth: true; elide: Text.ElideRight; visible: text !== "" }
            }

            QQC2.Label {  // updates: current → new version
                visible: rowItem.selectable
                textFormat: Text.StyledText
                text: rowItem.model.version + "  →  <font color='" + Kirigami.Theme.highlightColor + "'><b>"
                      + (rowItem.model.newVersion || "nuova versione") + "</b></font>"
            }

            QQC2.Label {  // the origin (flathub, the publisher...), in its own column
                Layout.preferredWidth: Kirigami.Units.gridUnit * 8
                text: rowItem.model.origin
                opacity: 0.6
                elide: Text.ElideRight
                visible: !rowItem.selectable
            }
            Kirigami.Icon {  // the package type, in its own column
                source: rowItem.model.gemIcon
                Layout.preferredWidth: Kirigami.Units.iconSizes.small
                Layout.preferredHeight: Layout.preferredWidth
                Layout.rightMargin: Kirigami.Units.gridUnit
                QQC2.ToolTip.text: rowItem.model.gemLabel
                QQC2.ToolTip.visible: typeHover.hovered
                HoverHandler { id: typeHover }
            }

            QQC2.ToolButton {  // run (green, as in Dux)
                visible: rowItem.model.runnable
                icon.name: "media-playback-start"
                icon.color: Kirigami.Theme.positiveTextColor
                onClicked: backend.launch(rowItem.modelName, rowItem.index)
                QQC2.ToolTip.text: "Avvia"
                QQC2.ToolTip.visible: hovered
            }
            Item {  // keeps the column of the buttons aligned when there is no run button
                visible: !rowItem.model.runnable
                Layout.preferredWidth: Kirigami.Units.iconSizes.medium + Kirigami.Units.smallSpacing * 2
            }
            QQC2.Button {  // install / uninstall
                id: mainButton
                visible: !rowItem.selectable && (rowItem.model.installed ? rowItem.model.canUninstall : true)
                Layout.preferredWidth: Kirigami.Units.gridUnit * 6.5
                text: rowItem.model.installed ? "Disinstalla" : "Installa"
                enabled: !backend.busy
                onClicked: rowItem.model.installed ? root.askUninstall(rowItem.modelName, rowItem.index, rowItem.model.name)
                                                   : backend.install(rowItem.modelName, rowItem.index)

                // what is already there shows at a glance: 'Uninstall' on a desaturated accent color
                readonly property color accent: Kirigami.Theme.highlightColor
                readonly property color base: rowItem.model.installed
                    ? Qt.hsla(accent.hslHue, accent.hslSaturation * 0.35, accent.hslLightness * 0.55, 1)
                    : Qt.alpha(Kirigami.Theme.textColor, 0.12)
                // the Plasma style takes the size from its own background: this one sets it
                implicitHeight: Kirigami.Units.gridUnit * 1.9
                contentItem: QQC2.Label {
                    text: mainButton.text
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    opacity: mainButton.enabled ? 1 : 0.6
                }
                background: Rectangle {
                    implicitWidth: Kirigami.Units.gridUnit * 6.5
                    implicitHeight: Kirigami.Units.gridUnit * 1.9
                    radius: Kirigami.Units.cornerRadius
                    color: mainButton.down ? Qt.darker(mainButton.base, 1.25)
                                           : mainButton.hovered ? Qt.lighter(mainButton.base, 1.2) : mainButton.base
                    opacity: mainButton.enabled ? 1 : 0.5
                    border.color: mainButton.visualFocus ? Kirigami.Theme.focusColor : "transparent"
                }
            }
        }

        Loader {
            Layout.fillWidth: true
            // about five times the bar: the information and the photos
            Layout.minimumHeight: active ? bar.height * 4 : 0
            active: rowItem.expanded
            visible: active
            sourceComponent: PackageDetails {
                modelName: rowItem.modelName
                row: rowItem.index
                pkg: rowItem.listModel.get(rowItem.index)
            }
        }
    }
}
