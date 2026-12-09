// The package types as chips sharing the whole width. Its natural width ('minimumWidth') is the least the window
// can be: the chips grow with the window, they never shrink below their text
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

RowLayout {
    id: typeBar
    property string current: ""          // the type chosen, "" for all
    property var types: backend.allGems  // [{key, label, icon}]
    readonly property real minimumWidth: implicitWidth

    spacing: Kirigami.Units.smallSpacing

    Repeater {
        model: [{ key: "", label: "Tutti", icon: "" }].concat(typeBar.types)
        delegate: Kirigami.Chip {
            required property var modelData
            Layout.fillWidth: true
            Layout.minimumWidth: implicitWidth
            Layout.preferredWidth: implicitWidth
            text: modelData.label
            icon.source: modelData.icon
            closable: false
            checkable: true
            checked: typeBar.current === modelData.key
            onClicked: typeBar.current = modelData.key
        }
    }
}
