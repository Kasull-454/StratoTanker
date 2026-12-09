// The scroll bar of the pages: hidden, drawn over the rows only while the page scrolls (or while it is dragged)
import QtQuick
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami

T.ScrollBar {
    id: bar
    property bool shown: false

    // the bar lingers a moment after the page stops, then fades
    onActiveChanged: if (active) { shown = true; hideTimer.stop() } else hideTimer.restart()
    Timer { id: hideTimer; interval: 700; onTriggered: bar.shown = bar.active }

    visible: size < 1.0 && size > 0
    implicitWidth: Kirigami.Units.smallSpacing * 2.5
    padding: 2
    minimumSize: 0.06
    interactive: shown  // can be dragged only while visible

    contentItem: Rectangle {
        implicitWidth: bar.pressed ? 8 : 6
        radius: width / 2
        color: Kirigami.Theme.textColor
        opacity: bar.shown ? (bar.pressed ? 0.7 : 0.45) : 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration } }
    }
}
