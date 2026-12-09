// A small rounded label (the package type, a bundle kind...)
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

QQC2.Label {
    property string label
    text: label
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
