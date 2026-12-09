// A package icon, with the icon of its type (Flatpak, AppImage...) in the bottom right corner
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Icon {
    id: appIconItem
    property string appIcon
    property string gemIcon
    property int size: Kirigami.Units.iconSizes.large
    source: appIcon
    fallback: "application-x-executable"
    Layout.preferredWidth: size
    Layout.preferredHeight: size
    implicitWidth: size
    implicitHeight: size

    Kirigami.Icon {
        visible: appIconItem.gemIcon !== ""
        source: appIconItem.gemIcon
        width: Kirigami.Units.iconSizes.small
        height: width
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: -2; bottomMargin: -2 }
    }
}
