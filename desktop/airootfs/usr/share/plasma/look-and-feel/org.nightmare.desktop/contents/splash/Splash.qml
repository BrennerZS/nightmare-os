import QtQuick

// Game-style loading screen between login and desktop. ksplash raises `stage` from 1 to 6.
Rectangle {
    id: root
    color: "#050505"
    property int stage
    readonly property real progress: Math.min(1, Math.max(0.04, stage / 6))

    Image {
        anchors.fill: parent
        source: "file:///usr/share/wallpapers/NightmareTrinity/contents/images/1920x1080.jpg"
        fillMode: Image.PreserveAspectCrop
        NumberAnimation on scale { from: 1.0; to: 1.08; duration: 12000 }
    }
    Rectangle { anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.45; color: "#00050505" }
            GradientStop { position: 1.0; color: "#f2050505" } } }

    Column {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: parent.height * 0.08 }
        spacing: 14
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "NIGHTMARE OS"; color: "#F5F5F5"
               font.family: "monospace"; font.bold: true; font.pixelSize: 40; font.letterSpacing: 12
               style: Text.Outline; styleColor: "#9F1423" }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 5
            Repeater {
                model: 24
                delegate: Rectangle {
                    width: Math.min(18, root.width / 40); height: 14
                    readonly property bool lit: (index + 1) / 24 <= root.progress
                    color: lit ? (index < 16 ? "#E32636" : "#FF781F") : "#33F5F5F5"
                    Behavior on color { ColorAnimation { duration: 250 + index * 25 } }
                }
            }
        }
        Text { anchors.horizontalCenter: parent.horizontalCenter
               text: "CARREGANDO  " + Math.round(root.progress * 100) + "%"; color: "#A6A6A6"
               font.family: "monospace"; font.pixelSize: 14; font.letterSpacing: 4 }
    }
}
