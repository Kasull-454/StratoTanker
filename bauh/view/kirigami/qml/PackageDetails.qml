// What a package bar (or a Home card) shows when it is open: description, photos, information, buttons
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: details
    required property string modelName  // 'installed', 'updates', 'results', 'home', 'category'
    required property int row
    required property var pkg           // all the roles of the row (PackageModel.get)

    property var info: []
    property var screenshots: []
    property bool screenshotsLoaded: false

    spacing: Kirigami.Units.largeSpacing

    Component.onCompleted: {
        backend.requestInfo(modelName, row)
        backend.requestScreenshots(modelName, row)
    }

    Connections {
        target: backend
        function onInfoReady(pkgId, rows) { if (pkgId === details.pkg.pkgId) details.info = rows }
        function onScreenshotsReady(pkgId, urls) {
            if (pkgId === details.pkg.pkgId) { details.screenshots = urls; details.screenshotsLoaded = true }
        }
    }

    readonly property string longDescription: {
        for (const r of info) {
            if (r.label.toLowerCase().startsWith("descri") && r.value.length > (pkg.desc || "").length) return r.value
        }
        return ""
    }

    // the bar above already has run / install / uninstall: here only the update
    QQC2.Button {
        visible: details.pkg.canUpdate === true
        text: "Aggiorna" + (details.pkg.newVersion ? " a " + details.pkg.newVersion : "")
        icon.name: "system-software-update"
        enabled: !backend.busy
        onClicked: backend.upgradeOne(details.modelName, details.row)
    }

    // the photos
    QQC2.ScrollView {
        Layout.fillWidth: true
        Layout.preferredHeight: Kirigami.Units.gridUnit * 10
        visible: details.screenshots.length > 0 || !details.screenshotsLoaded
        QQC2.ScrollBar.vertical.policy: QQC2.ScrollBar.AlwaysOff
        contentHeight: availableHeight

        Row {
            spacing: Kirigami.Units.largeSpacing
            height: parent.height

            QQC2.BusyIndicator { running: !details.screenshotsLoaded; visible: running; anchors.verticalCenter: parent.verticalCenter }

            Repeater {
                model: details.screenshots
                delegate: Rectangle {
                    required property string modelData
                    required property int index
                    height: Kirigami.Units.gridUnit * 9.5
                    width: shot.status === Image.Ready ? height * shot.sourceSize.width / Math.max(1, shot.sourceSize.height) : height * 16 / 9
                    radius: Kirigami.Units.cornerRadius * 2
                    color: Qt.alpha(Kirigami.Theme.textColor, 0.06)
                    clip: true
                    Image {
                        id: shot
                        anchors.fill: parent
                        source: modelData
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        smooth: true
                        mipmap: true
                    }
                    QQC2.BusyIndicator { anchors.centerIn: parent; running: shot.status === Image.Loading; visible: running }
                    MouseArea {  // large, in the photo viewer
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.showScreenshots(details.screenshots, index)
                    }
                }
            }
        }
    }

    // the long description
    QQC2.Label {
        Layout.fillWidth: true
        visible: text !== ""
        text: details.longDescription
        wrapMode: Text.WordWrap
        maximumLineCount: 6
        elide: Text.ElideRight
    }

    // the information, in two columns
    GridLayout {
        Layout.fillWidth: true
        columns: 4
        columnSpacing: Kirigami.Units.largeSpacing
        rowSpacing: Kirigami.Units.smallSpacing

        Repeater {
            model: details.info.filter(r => !r.label.toLowerCase().startsWith("descri")).slice(0, 12)
            delegate: RowLayout {
                required property var modelData
                Layout.columnSpan: 2
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                spacing: Kirigami.Units.smallSpacing
                QQC2.Label { text: modelData.label; opacity: 0.6; Layout.preferredWidth: Kirigami.Units.gridUnit * 7; elide: Text.ElideRight }
                QQC2.Label { text: modelData.value; Layout.fillWidth: true; elide: Text.ElideMiddle; QQC2.ToolTip.text: modelData.value; QQC2.ToolTip.visible: hov.hovered; HoverHandler { id: hov } }
            }
        }
    }

    QQC2.Label {
        visible: details.info.length === 0
        text: "Caricamento delle informazioni…"
        opacity: 0.6
    }
}
