// The photos of a package, large: a semi-transparent pop-up over the window. The current photo in the middle,
// a piece of the previous and of the next one on the sides; it scrolls (drag, wheel, arrows) or with the buttons
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.Popup {
    id: viewer
    property var urls: []

    function show(list, index) {
        urls = list
        open()
        photos.positionViewAtIndex(index, ListView.Center)
        photos.currentIndex = index
        photos.forceActiveFocus()
    }

    parent: QQC2.Overlay.overlay
    anchors.centerIn: parent
    width: parent ? parent.width : 0
    height: parent ? parent.height : 0
    modal: true
    focus: true
    padding: 0
    closePolicy: QQC2.Popup.CloseOnEscape | QQC2.Popup.CloseOnPressOutside

    background: Rectangle { color: Qt.rgba(0, 0, 0, 0.72) }  // semi-transparent: the window shows through
    QQC2.Overlay.modal: Item {}

    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.shortDuration } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Kirigami.Units.shortDuration } }

    ListView {
        id: photos
        anchors.fill: parent
        anchors.topMargin: Kirigami.Units.gridUnit * 3
        anchors.bottomMargin: Kirigami.Units.gridUnit * 3
        orientation: ListView.Horizontal
        model: viewer.urls
        spacing: Kirigami.Units.gridUnit

        // the current photo in the middle, the previous and the next one peeking on the sides
        readonly property real photoWidth: width * 0.74
        snapMode: ListView.SnapOneItem
        highlightRangeMode: ListView.StrictlyEnforceRange
        preferredHighlightBegin: (width - photoWidth) / 2
        preferredHighlightEnd: (width + photoWidth) / 2
        highlightMoveDuration: Kirigami.Units.longDuration
        boundsBehavior: Flickable.StopAtBounds
        keyNavigationEnabled: true
        clip: false

        delegate: Item {
            id: photo
            required property string modelData
            required property int index
            readonly property bool current: ListView.isCurrentItem
            width: photos.photoWidth
            height: photos.height
            opacity: current ? 1 : 0.45
            scale: current ? 1 : 0.92
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration } }
            Behavior on scale { NumberAnimation { duration: Kirigami.Units.longDuration } }

            Image {
                id: image
                anchors.fill: parent
                source: photo.modelData
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                smooth: true
                mipmap: true
            }
            QQC2.BusyIndicator { anchors.centerIn: parent; running: image.status === Image.Loading; visible: running }

            MouseArea {  // a click on a side photo brings it to the middle
                anchors.fill: parent
                enabled: !photo.current
                cursorShape: Qt.PointingHandCursor
                onClicked: photos.currentIndex = photo.index
            }
        }
    }

    // previous / next, as Qt buttons
    QQC2.RoundButton {
        anchors { left: parent.left; leftMargin: Kirigami.Units.gridUnit; verticalCenter: parent.verticalCenter }
        icon.name: "go-previous"
        icon.width: Kirigami.Units.iconSizes.medium
        icon.height: Kirigami.Units.iconSizes.medium
        width: Kirigami.Units.gridUnit * 3
        height: width
        visible: viewer.urls.length > 1
        enabled: photos.currentIndex > 0
        onClicked: photos.decrementCurrentIndex()
        QQC2.ToolTip.text: "Precedente"
        QQC2.ToolTip.visible: hovered
    }
    QQC2.RoundButton {
        anchors { right: parent.right; rightMargin: Kirigami.Units.gridUnit; verticalCenter: parent.verticalCenter }
        icon.name: "go-next"
        icon.width: Kirigami.Units.iconSizes.medium
        icon.height: Kirigami.Units.iconSizes.medium
        width: Kirigami.Units.gridUnit * 3
        height: width
        visible: viewer.urls.length > 1
        enabled: photos.currentIndex < viewer.urls.length - 1
        onClicked: photos.incrementCurrentIndex()
        QQC2.ToolTip.text: "Successiva"
        QQC2.ToolTip.visible: hovered
    }

    // which photo, and close
    QQC2.Label {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Kirigami.Units.gridUnit }
        text: (photos.currentIndex + 1) + " / " + viewer.urls.length
        color: "white"
        visible: viewer.urls.length > 1
    }
    QQC2.RoundButton {
        anchors { right: parent.right; top: parent.top; margins: Kirigami.Units.largeSpacing }
        icon.name: "window-close"
        onClicked: viewer.close()
        QQC2.ToolTip.text: "Chiudi (Esc)"
        QQC2.ToolTip.visible: hovered
    }
}
