import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// Pinned-grid tile: icon above a one-line name. Data and colors come in as plain properties; the tile never
// runs anything itself, it only emits `activated` with the desktop-entry id, and main.qml validates it.
QQC2.ItemDelegate {
    id: tile

    property var app: ({ id: "", name: "", comment: "", icon: "" })
    property var pal
    signal activated(string appId)

    padding: Kirigami.Units.smallSpacing
    hoverEnabled: true
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: tile.app.name
    Accessible.description: tile.app.comment

    onClicked: tile.activated(tile.app.id)
    Keys.onReturnPressed: tile.activated(tile.app.id)
    Keys.onEnterPressed: tile.activated(tile.app.id)

    contentItem: ColumnLayout {
        spacing: Kirigami.Units.smallSpacing
        Item { Layout.fillHeight: true }
        Kirigami.Icon {
            source: tile.app.icon
            fallback: "application-x-executable"
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: Kirigami.Units.iconSizes.large
            Layout.preferredHeight: Kirigami.Units.iconSizes.large
        }
        Text {
            text: tile.app.name
            color: tile.pal.text
            font.pixelSize: 12
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignHCenter
            Layout.fillWidth: true
        }
        Item { Layout.fillHeight: true }
    }

    background: Rectangle {
        radius: 12
        color: tile.down ? tile.pal.pressed : ((tile.hovered || tile.highlighted) ? tile.pal.hover : "transparent")
        border.width: tile.visualFocus || tile.highlighted ? 2 : 0
        border.color: tile.pal.red
    }
}
