// Joined buttons sharing the whole width, one of them chosen (as the Home lists bar of EasyFlatpak)
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    id: segments
    property var items: []        // [{key, label}]
    property string current: ""
    signal chosen(string key)

    implicitHeight: row.implicitHeight + 4
    implicitWidth: row.implicitWidth + 4
    radius: Kirigami.Units.cornerRadius * 2
    color: Qt.alpha(Kirigami.Theme.textColor, 0.06)
    border.color: Qt.alpha(Kirigami.Theme.textColor, 0.10)

    RowLayout {
        id: row
        anchors { fill: parent; margins: 2 }
        spacing: 2

        Repeater {
            model: segments.items
            delegate: QQC2.AbstractButton {
                id: segment
                required property var modelData
                required property int index
                readonly property bool chosen: segments.current === modelData.key
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                implicitHeight: label.implicitHeight + Kirigami.Units.largeSpacing * 1.5
                onClicked: segments.chosen(modelData.key)

                background: Rectangle {
                    radius: segments.radius - 2
                    color: segment.chosen ? Qt.alpha(Kirigami.Theme.highlightColor, 0.35)
                                          : segment.hovered ? Qt.alpha(Kirigami.Theme.textColor, 0.06) : "transparent"
                }
                contentItem: QQC2.Label {
                    id: label
                    text: segment.modelData.label
                    font.bold: segment.chosen
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
    }
}
