import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

// NIGHTMARE OS application menu. Palette: #050505 #101010 #F5F5F5 #A6A6A6 #E32636 #9F1423 (#FF781F #D95716 kept for focus).
// All data comes from the `nightmare-apps` command. This file builds no shell text from user input:
// the only dynamic part of a command is a desktop-entry id taken from that command's own JSON.
PlasmoidItem {
    id: root

    readonly property color cBlack: "#050505"
    readonly property color cSurface: "#101010"
    readonly property color cText: "#F5F5F5"
    readonly property color cMuted: "#A6A6A6"
    readonly property color cRed: "#E32636"
    readonly property color cRedDark: "#9F1423"

    property var allApps: []
    property var groups: []
    property string currentGroup: ""
    property string query: ""
    property string loadError: ""

    readonly property var shown: {
        var q = query.trim().toLowerCase()
        var list = []
        for (var i = 0; i < allApps.length; i++) {
            var a = allApps[i]
            if (q === "") {
                if (currentGroup === "" || a.group === currentGroup) list.push(a)
            } else if (a.name.toLowerCase().indexOf(q) >= 0 || a.comment.toLowerCase().indexOf(q) >= 0 || a.id.toLowerCase().indexOf(q) >= 0) {
                list.push(a)
            }
        }
        return list
    }

    function countIn(group) {
        var n = 0
        for (var i = 0; i < allApps.length; i++) if (allApps[i].group === group) n++
        return n
    }

    function load() {
        loadError = ""
        runner.connectSource("nightmare-apps list")
    }

    function launch(appId) {
        if (!/^[A-Za-z0-9._+-]+\.desktop$/.test(appId)) return
        runner.connectSource("nightmare-apps launch '" + appId + "'")
        root.expanded = false
    }

    function session(action) {
        if (["lock", "logout", "reboot", "poweroff", "suspend"].indexOf(action) < 0) return
        runner.connectSource("nightmare-apps session " + action)
        root.expanded = false
    }

    P5Support.DataSource {
        id: runner
        engine: "executable"
        connectedSources: []
        onNewData: function (source, data) {
            disconnectSource(source)
            if (source === "nightmare-apps list") {
                try {
                    var parsed = JSON.parse(data["stdout"])
                    root.allApps = parsed.apps
                    var withApps = []
                    for (var i = 0; i < parsed.groups.length; i++) {
                        if (root.countIn(parsed.groups[i]) > 0) withApps.push(parsed.groups[i])
                    }
                    root.groups = withApps
                    if (root.currentGroup === "" && withApps.length > 0) root.currentGroup = withApps[0]
                } catch (e) {
                    root.loadError = "Nao foi possivel ler a lista de aplicativos (nightmare-apps list)."
                }
            }
        }
    }

    Component.onCompleted: load()
    onExpandedChanged: {
        if (expanded) {
            query = ""
            search.forceActiveFocus()
            if (allApps.length === 0) load()
        }
    }

    preferredRepresentation: compactRepresentation

    compactRepresentation: MouseArea {
        id: button
        implicitWidth: label.implicitWidth + Kirigami.Units.largeSpacing * 2
        Layout.minimumWidth: implicitWidth
        hoverEnabled: true
        onClicked: root.expanded = !root.expanded
        Accessible.role: Accessible.Button
        Accessible.name: "Menu Nightmare"

        Rectangle {
            anchors.fill: parent
            color: root.expanded ? root.cRedDark : (button.containsMouse ? root.cSurface : "transparent")
            Rectangle { anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom; width: 3; color: root.cRed }
        }
        Text {
            id: label
            anchors.centerIn: parent
            text: "NIGHTMARE"
            color: root.cText
            font.family: "monospace"
            font.bold: true
            font.letterSpacing: 2
            font.pixelSize: Math.max(11, Math.min(parent.height * 0.34, 16))
        }
    }

    fullRepresentation: Rectangle {
        id: menu
        implicitWidth: Kirigami.Units.gridUnit * 38
        implicitHeight: Kirigami.Units.gridUnit * 26
        Layout.minimumWidth: implicitWidth
        Layout.minimumHeight: implicitHeight
        color: root.cBlack
        border.color: root.cRedDark
        border.width: 1

        Keys.onEscapePressed: root.expanded = false

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.smallSpacing

            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: "NIGHTMARE OS"
                    color: root.cText
                    font.family: "monospace"; font.bold: true; font.letterSpacing: 3; font.pixelSize: 15
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: root.cRedDark }
            }

            QQC2.TextField {
                id: search
                Layout.fillWidth: true
                placeholderText: "Buscar aplicativos"
                text: root.query
                color: root.cText
                placeholderTextColor: root.cMuted
                onTextChanged: root.query = text
                Accessible.name: "Buscar aplicativos"
                background: Rectangle {
                    color: root.cSurface
                    border.color: search.activeFocus ? root.cRed : root.cMuted
                    border.width: 1
                }
                Keys.onReturnPressed: { if (root.shown.length > 0) root.launch(root.shown[0].id) }
                Keys.onEscapePressed: root.expanded = false
                KeyNavigation.tab: apps
            }

            Text {
                visible: root.loadError !== ""
                text: root.loadError
                color: root.cRed
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Kirigami.Units.largeSpacing

                ListView {
                    id: groupList
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 10
                    Layout.fillHeight: true
                    clip: true
                    model: root.groups
                    enabled: root.query === ""
                    opacity: enabled ? 1 : 0.4
                    delegate: QQC2.ItemDelegate {
                        width: ListView.view.width
                        highlighted: modelData === root.currentGroup
                        onClicked: root.currentGroup = modelData
                        Accessible.name: modelData
                        contentItem: RowLayout {
                            Text { text: modelData; color: root.cText; font.pixelSize: 14; Layout.fillWidth: true }
                            Text { text: root.countIn(modelData); color: root.cMuted; font.pixelSize: 12 }
                        }
                        background: Rectangle {
                            color: highlighted ? root.cRedDark : (hovered ? root.cSurface : "transparent")
                            Rectangle { visible: highlighted; width: 3; height: parent.height; color: root.cRed }
                        }
                    }
                }

                Rectangle { Layout.fillHeight: true; width: 1; color: root.cSurface }

                ListView {
                    id: apps
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.shown
                    keyNavigationEnabled: true
                    focus: true
                    currentIndex: 0
                    delegate: QQC2.ItemDelegate {
                        width: ListView.view.width
                        highlighted: ListView.isCurrentItem
                        onClicked: root.launch(modelData.id)
                        Keys.onReturnPressed: root.launch(modelData.id)
                        Accessible.name: modelData.name
                        contentItem: RowLayout {
                            spacing: Kirigami.Units.largeSpacing
                            Kirigami.Icon { source: modelData.icon; Layout.preferredWidth: Kirigami.Units.iconSizes.medium; Layout.preferredHeight: Kirigami.Units.iconSizes.medium }
                            ColumnLayout {
                                spacing: 0
                                Layout.fillWidth: true
                                Text { text: modelData.name; color: root.cText; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                                Text { text: modelData.comment; color: root.cMuted; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true; visible: text !== "" }
                            }
                        }
                        background: Rectangle { color: highlighted ? root.cRedDark : (hovered ? root.cSurface : "transparent") }
                    }
                    Text {
                        anchors.centerIn: parent
                        visible: apps.count === 0 && root.loadError === ""
                        text: root.allApps.length === 0 ? "Carregando..." : "Nenhum aplicativo encontrado"
                        color: root.cMuted
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: root.cSurface }

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: [
                        { label: "Bloquear", action: "lock" },
                        { label: "Sair", action: "logout" },
                        { label: "Reiniciar", action: "reboot" },
                        { label: "Desligar", action: "poweroff" }
                    ]
                    delegate: QQC2.Button {
                        text: modelData.label
                        onClicked: root.session(modelData.action)
                        Accessible.name: modelData.label
                        contentItem: Text { text: parent.text; color: root.cText; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.pixelSize: 13 }
                        background: Rectangle {
                            color: modelData.action === "poweroff" || modelData.action === "reboot" ? (parent.hovered ? root.cRed : root.cRedDark) : (parent.hovered ? root.cSurface : root.cBlack)
                            border.color: parent.activeFocus ? "#FF781F" : root.cMuted
                            border.width: 1
                        }
                    }
                }
                Item { Layout.fillWidth: true }
            }
        }
    }
}
