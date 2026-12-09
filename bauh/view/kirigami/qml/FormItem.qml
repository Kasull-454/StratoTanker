// One element of a gem's form (see watcher.py: FormSerializer), groups drawn recursively
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import QtQuick.Dialogs
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: formItem  // not 'item': inside the Loaders that name is the Loader's own property
    required property var field     // {type, uid, label, ...}
    property var values: ({})       // uid -> value, shared by the whole form
    signal edited(string uid, var value, bool live)  // live: the gem may change other fields (observers)

    spacing: Kirigami.Units.smallSpacing
    Layout.fillWidth: true

    function set(value, live) {
        formItem.values[formItem.field.uid] = value
        formItem.edited(formItem.field.uid, value, live)
    }

    QQC2.Label {  // the label of inputs and groups
        visible: text !== "" && formItem.field && formItem.field.type !== "toggle" && formItem.field.type !== "text"
        text: formItem.field ? formItem.field.label || "" : ""
        font.bold: formItem.field && formItem.field.type === "group"
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
    }

    Loader {
        Layout.fillWidth: true
        sourceComponent: formItem.field ? (({ text: textItem, group: groupItem, single: formItem.field.combo ? comboItem : radioItem,
                                          multi: multiItem, input: inputItem, file: fileItem, toggle: toggleItem,
                                          range: rangeItem })[formItem.field.type] || null) : null
    }

    Component {
        id: textItem
        QQC2.Label {
            text: formItem.field.html
            textFormat: Text.RichText
            wrapMode: Text.WordWrap
            onLinkActivated: link => Qt.openUrlExternally(link)
        }
    }

    Component {
        id: groupItem
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            Repeater {
                model: formItem.field ? formItem.field.children : []
                delegate: Loader {  // a FormItem (loaded by URL: a QML type cannot contain itself)
                    id: child
                    required property var modelData
                    Layout.fillWidth: true
                    Component.onCompleted: setSource(Qt.resolvedUrl("FormItem.qml"), { field: modelData, values: formItem.values })
                    Connections {
                        target: child.item
                        function onEdited(uid, value, live) { formItem.edited(uid, value, live) }
                    }
                }
            }
        }
    }

    Component {
        id: comboItem
        QQC2.ComboBox {
            model: formItem.field.options.map(o => o.label)
            currentIndex: formItem.field.current
            onActivated: index => formItem.set(index, true)
        }
    }

    Component {
        id: radioItem
        ColumnLayout {
            spacing: 0
            QQC2.ButtonGroup { id: radios }
            Repeater {
                model: formItem.field.options
                delegate: QQC2.RadioButton {
                    required property var modelData
                    required property int index
                    text: modelData.label
                    checked: index === formItem.field.current
                    QQC2.ButtonGroup.group: radios
                    onClicked: formItem.set(index, true)
                    QQC2.ToolTip.text: modelData.tooltip
                    QQC2.ToolTip.visible: hovered && modelData.tooltip !== ""
                }
            }
        }
    }

    Component {
        id: multiItem
        ColumnLayout {
            id: multi
            spacing: 0
            property var chosen: formItem.field.options.map((o, i) => o.checked ? i : -1).filter(i => i >= 0)
            Repeater {
                model: formItem.field.options
                delegate: QQC2.CheckBox {
                    required property var modelData
                    required property int index
                    text: modelData.label
                    checked: modelData.checked
                    enabled: !modelData.readOnly
                    onToggled: {
                        const chosen = multi.chosen.filter(i => i !== index)
                        if (checked) chosen.push(index)
                        multi.chosen = chosen
                        formItem.set(chosen, false)
                    }
                    QQC2.ToolTip.text: modelData.tooltip
                    QQC2.ToolTip.visible: hovered && modelData.tooltip !== ""
                }
            }
        }
    }

    Component {
        id: inputItem
        QQC2.TextField {
            text: formItem.field.value
            placeholderText: formItem.field.placeholder
            readOnly: formItem.field.readOnly
            validator: formItem.field.onlyInt ? intValidator : null
            onTextEdited: formItem.set(text, false)
            IntValidator { id: intValidator }
        }
    }

    Component {
        id: fileItem
        RowLayout {
            QQC2.TextField {
                id: pathField
                Layout.fillWidth: true
                text: formItem.field.path
                onEditingFinished: formItem.set(text, true)
            }
            QQC2.Button {
                icon.name: "document-open"
                text: "Scegli…"
                onClicked: formItem.field.directory ? folderDialog.open() : fileDialog.open()
            }
            FileDialog {
                id: fileDialog
                currentFolder: formItem.field.searchPath ? "file://" + formItem.field.searchPath : ""
                nameFilters: formItem.field.extensions.length
                             ? ["File (" + formItem.field.extensions.map(e => "*." + e).join(" ") + ")", "Tutti i file (*)"]
                             : ["Tutti i file (*)"]
                onAccepted: formItem.set(decodeURIComponent(selectedFile.toString().replace("file://", "")), true)
            }
            FolderDialog {
                id: folderDialog
                currentFolder: formItem.field.searchPath ? "file://" + formItem.field.searchPath : ""
                onAccepted: formItem.set(decodeURIComponent(selectedFolder.toString().replace("file://", "")), true)
            }
        }
    }

    Component {
        id: toggleItem
        QQC2.CheckBox {
            text: formItem.field.label
            checked: formItem.field.checked
            onToggled: formItem.set(checked, false)
            QQC2.ToolTip.text: formItem.field.tooltip
            QQC2.ToolTip.visible: hovered && formItem.field.tooltip !== ""
        }
    }

    Component {
        id: rangeItem
        QQC2.SpinBox {
            from: formItem.field.min
            to: formItem.field.max
            stepSize: formItem.field.step
            value: formItem.field.value
            editable: true
            onValueModified: formItem.set(value, false)
        }
    }
}
