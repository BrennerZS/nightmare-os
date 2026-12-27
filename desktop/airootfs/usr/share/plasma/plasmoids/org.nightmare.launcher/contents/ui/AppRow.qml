import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// One application per row: icon, name and one-line comment. Used by Recommended, All apps and search results.
QQC2.ItemDelegate {
    id: row

    property var app: ({ id: "", name: "", comment: "", icon: "" })
    property var pal
    signal activated(string appId)

    hoverEnabled: true
    activeFocusOnTab: true
    leftPadding: Kirigami.Units.largeSpacing
    rightPadding: Kirigami.Units.largeSpacing
    Accessible.role: Accessible.Button
    Accessible.name: row.app.name
    Accessible.description: row.app.comment

    onClicked: row.activated(row.app.id)
    Keys.onReturnPressed: row.activated(row.app.id)
    Keys.onEnterPressed: row.activated(row.app.id)

    contentItem: RowLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.Icon {
            source: row.app.icon
            fallback: "application-x-executable"
            Layout.preferredWidth: Kirigami.Units.iconSizes.medium
            Layout.preferredHeight: Kirigami.Units.iconSizes.medium
        }
        ColumnLayout {
            spacing: 0
            Layout.fillWidth: true
            Text {
                text: row.app.name
                color: row.pal.text
                font.pixelSize: 13
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Text {
                text: row.app.comment
                color: row.pal.muted
                font.pixelSize: 11
                elide: Text.ElideRight
                visible: text !== ""
                Layout.fillWidth: true
            }
        }
    }

    background: Rectangle {
        radius: 10
        color: row.down ? row.pal.pressed : ((row.hovered || row.highlighted) ? row.pal.hover : "transparent")
        border.width: row.visualFocus || row.highlighted ? 2 : 0
        border.color: row.pal.red
    }
}
