import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

// NIGHTMARE OS "glass" application menu (Plasma 6 plasmoid).
//
// Look: the popup background (rounded glass, blur) is drawn by the Plasma style "NightmareGlass"
// (dialogs/background.svg); this file draws only content on top of it, so the root item is transparent.
// Palette: #050505 #101010 #F5F5F5 #A6A6A6 #E32636 #9F1423 (red is the only accent).
//
// Security: all data comes from the `nightmare-apps` command. No shell text is built from user input.
// The only dynamic part of a command is a desktop-entry id that passed the regex in launch() below.
//
// Placement: the popup is anchored by Plasma to this applet's button. The panel is a centered island, so the
// popup opens above the island next to the launcher button (the first item of the island), not at the exact
// middle of the screen.
PlasmoidItem {
    id: root

    readonly property var pal: ({
        text: "#F5F5F5",
        muted: "#A6A6A6",
        red: "#E32636",
        redDark: "#9F1423",
        hover: Qt.rgba(0.96, 0.96, 0.96, 0.10),
        pressed: Qt.rgba(0.96, 0.96, 0.96, 0.16),
        field: Qt.rgba(0.96, 0.96, 0.96, 0.08),
        hairline: Qt.rgba(0.96, 0.96, 0.96, 0.18),
        card: Qt.rgba(0.96, 0.96, 0.96, 0.05)
    })

    // Desktop ids shown first in "Fixados". Missing ones are skipped and the grid is filled from the
    // Nightmare and Seguranca groups, so the grid is never empty on a minimal image.
    readonly property var pinnedIds: [
        "nightmare-store.desktop", "org.kde.konsole.desktop", "org.kde.dolphin.desktop",
        "org.kde.falkon.desktop", "nightmare-owner.desktop", "nightmare-ai.desktop",
        "nightmare-ops.desktop", "nightmare-settings.desktop", "systemsettings.desktop",
        "org.kde.spectacle.desktop", "org.kde.plasma-systemmonitor.desktop", "org.kde.ark.desktop"
    ]
    readonly property int pinnedMax: 12
    readonly property int recommendedMax: 6

    property var allApps: []
    property var groups: []
    property var pinned: []
    property var recommended: []
    property var recentIds: []          // this session only (not persisted)
    property string query: ""
    property bool showAll: false
    property string loadError: ""
    property string userName: ""
    property string nightmareId: ""     // shown only when a valid Nightmare ID is read (see load())

    function rank(a, q) {
        var n = a.name.toLowerCase()
        if (n.indexOf(q) === 0) return 0
        if (n.indexOf(q) >= 0) return 1
        if (a.id.toLowerCase().indexOf(q) >= 0) return 2
        if (a.comment.toLowerCase().indexOf(q) >= 0) return 3
        return -1
    }

    // Rebuild the list model used by the search results and by "Todos os aplicativos" (grouped).
    function rebuild() {
        listModel.clear()
        var q = query.trim().toLowerCase()
        var i
        if (q !== "") {
            var hits = []
            for (i = 0; i < allApps.length; i++) {
                var r = rank(allApps[i], q)
                if (r >= 0) hits.push({ r: r, a: allApps[i] })
            }
            hits.sort(function (x, y) { return x.r - y.r || x.a.name.localeCompare(y.a.name) })
            for (i = 0; i < hits.length; i++) listModel.append(hits[i].a)
        } else {
            for (var g = 0; g < groups.length; g++) {
                for (i = 0; i < allApps.length; i++) {
                    if (allApps[i].group === groups[g]) listModel.append(allApps[i])
                }
            }
        }
    }

    function byId(appId) {
        for (var i = 0; i < allApps.length; i++) if (allApps[i].id === appId) return allApps[i]
        return null
    }

    // Pinned grid and Recommended strip.
    function recompute() {
        var used = {}
        var list = []
        var i, a
        for (i = 0; i < pinnedIds.length && list.length < pinnedMax; i++) {
            a = byId(pinnedIds[i])
            if (a) { list.push(a); used[a.id] = true }
        }
        var fillGroups = ["Nightmare", "Seguranca"]
        for (var g = 0; g < fillGroups.length; g++) {
            for (i = 0; i < allApps.length && list.length < pinnedMax; i++) {
                a = allApps[i]
                if (a.group === fillGroups[g] && !used[a.id]) { list.push(a); used[a.id] = true }
            }
        }
        pinned = list

        var rec = []
        var seen = {}
        for (i = 0; i < recentIds.length && rec.length < recommendedMax; i++) {
            a = byId(recentIds[i])
            if (a) { rec.push(a); seen[a.id] = true }
        }
        for (i = 0; i < allApps.length && rec.length < recommendedMax; i++) {
            a = allApps[i]
            if (!used[a.id] && !seen[a.id] && a.group === "Nightmare") { rec.push(a); seen[a.id] = true }
        }
        recommended = rec
    }

    function load() {
        loadError = ""
        runner.connectSource("nightmare-apps list")
    }

    function launch(appId) {
        if (!/^[A-Za-z0-9._+-]+\.desktop$/.test(appId)) return
        runner.connectSource("nightmare-apps launch '" + appId + "'")
        var ids = [appId]
        for (var i = 0; i < recentIds.length; i++) if (recentIds[i] !== appId) ids.push(recentIds[i])
        recentIds = ids.slice(0, recommendedMax)
        recompute()
        root.expanded = false
    }

    function session(action) {
        if (["lock", "logout", "reboot", "poweroff", "suspend"].indexOf(action) < 0) return
        runner.connectSource("nightmare-apps session " + action)
        root.expanded = false
    }

    ListModel { id: listModel }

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
                        for (var j = 0; j < parsed.apps.length; j++) {
                            if (parsed.apps[j].group === parsed.groups[i]) { withApps.push(parsed.groups[i]); break }
                        }
                    }
                    root.groups = withApps
                    root.recompute()
                    root.rebuild()
                } catch (e) {
                    root.loadError = "Não foi possível ler a lista de aplicativos (nightmare-apps list)."
                }
            } else if (source === "nightmare-apps whoami") {
                try {
                    var who = JSON.parse(data["stdout"])
                    root.userName = String(who.user)
                    root.nightmareId = String(who.nightmare_id)   // already shape-checked by nightmare-apps
                } catch (e) {}
            }
        }
    }

    onQueryChanged: rebuild()
    Component.onCompleted: {
        load()
        runner.connectSource("nightmare-apps whoami")
    }
    onExpandedChanged: {
        if (expanded) {
            query = ""
            showAll = false
            search.forceActiveFocus()
            if (allApps.length === 0) load()
        }
    }

    preferredRepresentation: compactRepresentation
    Plasmoid.icon: "nightmare-emblem"

    compactRepresentation: MouseArea {
        id: button
        implicitWidth: Kirigami.Units.iconSizes.medium + Kirigami.Units.largeSpacing * 2
        Layout.minimumWidth: implicitWidth
        hoverEnabled: true
        onClicked: root.expanded = !root.expanded
        Accessible.role: Accessible.Button
        Accessible.name: "Menu Nightmare"

        Rectangle {
            anchors.fill: parent
            anchors.margins: 2
            radius: height / 2
            color: root.expanded ? root.pal.pressed : (button.containsMouse ? root.pal.hover : "transparent")
        }
        Kirigami.Icon {
            anchors.centerIn: parent
            width: Math.min(parent.height - 8, Kirigami.Units.iconSizes.medium)
            height: width
            source: "nightmare-emblem"
            fallback: "start-here"
        }
    }

    fullRepresentation: Item {
        id: menu
        implicitWidth: Kirigami.Units.gridUnit * 34
        implicitHeight: Kirigami.Units.gridUnit * 38
        Layout.minimumWidth: implicitWidth
        Layout.minimumHeight: implicitHeight

        Keys.onEscapePressed: root.expanded = false

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Kirigami.Units.largeSpacing * 1.5
            spacing: Kirigami.Units.largeSpacing

            QQC2.TextField {
                id: search
                Layout.fillWidth: true
                Layout.preferredHeight: Kirigami.Units.gridUnit * 2.4
                leftPadding: Kirigami.Units.gridUnit * 2.4
                placeholderText: "Pesquisar aplicativos"
                text: root.query
                color: root.pal.text
                placeholderTextColor: root.pal.muted
                selectByMouse: true
                onTextChanged: root.query = text
                Accessible.name: "Pesquisar aplicativos"
                background: Rectangle {
                    radius: height / 2
                    color: root.pal.field
                    border.width: search.activeFocus ? 2 : 1
                    border.color: search.activeFocus ? root.pal.red : root.pal.hairline
                    Kirigami.Icon {
                        source: "edit-find"
                        anchors.left: parent.left
                        anchors.leftMargin: Kirigami.Units.largeSpacing * 1.5
                        anchors.verticalCenter: parent.verticalCenter
                        width: Kirigami.Units.iconSizes.small
                        height: width
                    }
                }
                Keys.onReturnPressed: { if (listModel.count > 0 && root.query.trim() !== "") root.launch(listModel.get(0).id) }
                Keys.onEnterPressed: { if (listModel.count > 0 && root.query.trim() !== "") root.launch(listModel.get(0).id) }
                Keys.onEscapePressed: root.expanded = false
                Keys.onDownPressed: {
                    if (root.query !== "" || root.showAll) { results.currentIndex = 0; results.forceActiveFocus() }
                    else { pinnedGrid.currentIndex = 0; pinnedGrid.forceActiveFocus() }
                }
            }

            Text {
                visible: root.loadError !== ""
                text: root.loadError
                color: root.pal.red
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            // ---- Pinned + Recommended ------------------------------------------------------------
            ColumnLayout {
                id: homePage
                visible: root.query === "" && !root.showAll
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Kirigami.Units.smallSpacing

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "Fixados"
                        color: root.pal.text
                        font.pixelSize: 14
                        font.bold: true
                        Layout.fillWidth: true
                        Accessible.role: Accessible.Heading
                    }
                    QQC2.Button {
                        flat: true
                        text: "Todos os aplicativos  ›"
                        onClicked: { root.showAll = true; results.currentIndex = 0; results.forceActiveFocus() }
                        Accessible.name: "Mostrar todos os aplicativos"
                        contentItem: Text { text: parent.text; color: root.pal.text; font.pixelSize: 12; verticalAlignment: Text.AlignVCenter }
                        background: Rectangle {
                            radius: 8
                            color: parent.hovered ? root.pal.hover : root.pal.card
                            border.width: parent.visualFocus ? 2 : 1
                            border.color: parent.visualFocus ? root.pal.red : root.pal.hairline
                        }
                    }
                }

                GridView {
                    id: pinnedGrid
                    readonly property int columns: 6
                    Layout.fillWidth: true
                    Layout.preferredHeight: cellHeight * Math.max(1, Math.ceil(count / columns))
                    cellWidth: Math.floor(width / columns)
                    cellHeight: Kirigami.Units.gridUnit * 4.6
                    model: root.pinned
                    interactive: false
                    keyNavigationEnabled: true
                    keyNavigationWraps: false
                    currentIndex: 0
                    Keys.onReturnPressed: { if (currentItem) root.launch(currentItem.app.id) }
                    Keys.onEnterPressed: { if (currentItem) root.launch(currentItem.app.id) }
                    Keys.onUpPressed: function (event) {
                        if (currentIndex < columns) search.forceActiveFocus()
                        else event.accepted = false
                    }
                    delegate: AppTile {
                        width: pinnedGrid.cellWidth
                        height: pinnedGrid.cellHeight
                        app: modelData
                        pal: root.pal
                        highlighted: GridView.isCurrentItem && pinnedGrid.activeFocus
                        onActivated: function (appId) { root.launch(appId) }
                    }
                }

                Text {
                    visible: root.recommended.length > 0
                    text: "Recomendados"
                    color: root.pal.text
                    font.pixelSize: 14
                    font.bold: true
                    Layout.topMargin: Kirigami.Units.smallSpacing
                    Accessible.role: Accessible.Heading
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: Kirigami.Units.smallSpacing
                    rowSpacing: 0
                    Repeater {
                        model: root.recommended
                        delegate: AppRow {
                            Layout.fillWidth: true
                            Layout.preferredHeight: Kirigami.Units.gridUnit * 2.8
                            app: modelData
                            pal: root.pal
                            onActivated: function (appId) { root.launch(appId) }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
            }

            // ---- Search results and "Todos os aplicativos" (grouped) --------------------------
            ColumnLayout {
                visible: root.query !== "" || root.showAll
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Kirigami.Units.smallSpacing

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: root.query !== "" ? "Resultados" : "Todos os aplicativos"
                        color: root.pal.text
                        font.pixelSize: 14
                        font.bold: true
                        Layout.fillWidth: true
                        Accessible.role: Accessible.Heading
                    }
                    QQC2.Button {
                        visible: root.query === ""
                        flat: true
                        text: "‹  Voltar"
                        onClicked: { root.showAll = false; search.forceActiveFocus() }
                        Accessible.name: "Voltar para os fixados"
                        contentItem: Text { text: parent.text; color: root.pal.text; font.pixelSize: 12; verticalAlignment: Text.AlignVCenter }
                        background: Rectangle {
                            radius: 8
                            color: parent.hovered ? root.pal.hover : root.pal.card
                            border.width: parent.visualFocus ? 2 : 1
                            border.color: parent.visualFocus ? root.pal.red : root.pal.hairline
                        }
                    }
                }

                ListView {
                    id: results
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: listModel
                    keyNavigationEnabled: true
                    currentIndex: 0
                    section.property: root.query === "" ? "group" : ""
                    section.criteria: ViewSection.FullString
                    section.delegate: Text {
                        width: results.width
                        height: Kirigami.Units.gridUnit * 1.8
                        text: section
                        color: root.pal.muted
                        font.pixelSize: 12
                        font.bold: true
                        font.capitalization: Font.AllUppercase
                        font.letterSpacing: 1
                        verticalAlignment: Text.AlignBottom
                        leftPadding: Kirigami.Units.largeSpacing
                    }
                    Keys.onReturnPressed: { if (currentIndex >= 0 && currentIndex < listModel.count) root.launch(listModel.get(currentIndex).id) }
                    Keys.onEnterPressed: { if (currentIndex >= 0 && currentIndex < listModel.count) root.launch(listModel.get(currentIndex).id) }
                    Keys.onUpPressed: function (event) {
                        if (currentIndex === 0) search.forceActiveFocus()
                        else event.accepted = false
                    }
                    delegate: AppRow {
                        width: ListView.view.width
                        height: Kirigami.Units.gridUnit * 2.8
                        app: ({ id: model.id, name: model.name, comment: model.comment, icon: model.icon })
                        pal: root.pal
                        highlighted: ListView.isCurrentItem && results.activeFocus
                        onActivated: function (appId) { root.launch(appId) }
                    }
                    QQC2.ScrollBar.vertical: QQC2.ScrollBar {}
                    Text {
                        anchors.centerIn: parent
                        visible: results.count === 0 && root.loadError === ""
                        text: root.allApps.length === 0 ? "Carregando…" : "Nenhum aplicativo encontrado"
                        color: root.pal.muted
                    }
                }
            }

            // ---- User area ------------------------------------------------------------------------
            Rectangle { Layout.fillWidth: true; height: 1; color: root.pal.hairline }

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.largeSpacing

                Rectangle {
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 2.4
                    Layout.preferredHeight: Kirigami.Units.gridUnit * 2.4
                    radius: width / 2
                    color: root.pal.card
                    border.width: 1
                    border.color: root.pal.hairline
                    Kirigami.Icon {
                        anchors.centerIn: parent
                        width: parent.width * 0.65
                        height: width
                        source: "nightmare-emblem"
                        fallback: "user-identity"
                    }
                }
                ColumnLayout {
                    spacing: 0
                    Layout.fillWidth: true
                    Text {
                        text: root.userName !== "" ? root.userName : "Conta local"
                        color: root.pal.text
                        font.pixelSize: 13
                        font.bold: true
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        visible: root.nightmareId !== ""
                        text: root.nightmareId
                        color: root.pal.muted
                        font.family: "monospace"
                        font.pixelSize: 11
                        Accessible.name: "Nightmare ID " + root.nightmareId
                    }
                }

                QQC2.ToolButton {
                    id: powerButton
                    icon.name: "system-shutdown"
                    icon.color: root.pal.text
                    onClicked: powerMenu.open()
                    Accessible.name: "Energia e sessão"
                    background: Rectangle {
                        radius: width / 2
                        color: powerButton.down ? root.pal.pressed : (powerButton.hovered ? root.pal.hover : "transparent")
                        border.width: powerButton.visualFocus ? 2 : 0
                        border.color: root.pal.red
                    }
                    QQC2.Menu {
                        id: powerMenu
                        x: powerButton.width - width
                        y: -height - Kirigami.Units.smallSpacing
                        QQC2.MenuItem { text: "Bloquear"; icon.name: "system-lock-screen"; onTriggered: root.session("lock"); Accessible.name: "Bloquear a sessão" }
                        QQC2.MenuItem { text: "Sair"; icon.name: "system-log-out"; onTriggered: root.session("logout"); Accessible.name: "Encerrar a sessão" }
                        QQC2.MenuItem { text: "Reiniciar"; icon.name: "system-reboot"; onTriggered: root.session("reboot"); Accessible.name: "Reiniciar o computador" }
                        QQC2.MenuItem { text: "Desligar"; icon.name: "system-shutdown"; onTriggered: root.session("poweroff"); Accessible.name: "Desligar o computador" }
                    }
                }
            }
        }
    }
}
