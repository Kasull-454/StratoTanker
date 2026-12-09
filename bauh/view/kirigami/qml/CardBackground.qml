// The background of a row as in Bauh DuxDepot: a rounded card, lighter when hovered, outlined when open
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    property bool hovered: false
    property bool open: false

    radius: 12  // the same corner of the Dux cards
    color: open ? Qt.alpha(Kirigami.Theme.highlightColor, 0.10)
                : Qt.alpha(Kirigami.Theme.textColor, hovered ? 0.10 : 0.06)
    border.color: open ? Qt.alpha(Kirigami.Theme.highlightColor, 0.45) : "transparent"
}
