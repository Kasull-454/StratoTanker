// The questions of the gems during an action (confirmations, forms): the answer goes back to the worker thread
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property var request: ({})     // {title, body, confirm, deny, denyButton, confirmButton, components}
    property var components: []
    property var values: ({})
    property bool answered: false

    title: request.title || ""
    preferredWidth: Math.min(Kirigami.Units.gridUnit * 36, root.width - Kirigami.Units.gridUnit * 2)
    maximumHeight: root.height - Kirigami.Units.gridUnit * 2
    padding: Kirigami.Units.largeSpacing * 2
    closePolicy: QQC2.Popup.NoAutoClose
    showCloseButton: false

    function ask(req) {
        request = req
        components = req.components || []
        values = {}
        answered = false
        open()
    }

    function reply(confirmed) {
        if (answered) return
        answered = true
        backend.answer(confirmed, values)
        close()
    }

    Connections {
        target: backend.actionWatcher
        function onFormUpdated(components) { dialog.components = components }
    }

    customFooterActions: [
        Kirigami.Action {
            text: dialog.request.confirm || "Procedi"
            icon.name: "dialog-ok-apply"
            visible: dialog.request.confirmButton !== false
            onTriggered: dialog.reply(true)
        },
        Kirigami.Action {
            text: dialog.request.deny || "Annulla"
            icon.name: "dialog-cancel"
            visible: dialog.request.denyButton !== false
            onTriggered: dialog.reply(false)
        }
    ]

    ColumnLayout {
        // a width of its own: the wrapped texts and the fields need it to show at all
        Layout.preferredWidth: dialog.preferredWidth - dialog.leftPadding - dialog.rightPadding
        implicitWidth: dialog.preferredWidth - dialog.leftPadding - dialog.rightPadding
        spacing: Kirigami.Units.largeSpacing

        QQC2.Label {
            Layout.fillWidth: true
            visible: text !== ""
            text: dialog.request.body || ""
            textFormat: Text.RichText
            wrapMode: Text.WordWrap
            onLinkActivated: link => Qt.openUrlExternally(link)
        }

        Repeater {
            model: dialog.components
            delegate: FormItem {
                required property var modelData
                field: modelData
                values: dialog.values
                // a field the gem watches (a file chosen, a choice): all the values go, the form comes back updated
                onEdited: (uid, value, live) => { if (live) backend.formChanged(dialog.values) }
            }
        }
    }
}
