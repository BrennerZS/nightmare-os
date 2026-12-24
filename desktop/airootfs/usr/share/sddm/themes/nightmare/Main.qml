import QtQuick 2.15
import QtQuick.Controls 2.15
import SddmComponents 2.0

// NIGHTMARE OS login. Palette: #050505 #101010 #F5F5F5 #A6A6A6 #E32636 #9F1423 #FF781F #D95716.
Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#050505"

    property string failure: ""

    Image { anchors.fill: parent; source: "background.jpg"; fillMode: Image.PreserveAspectCrop; asynchronous: true }
    Rectangle { anchors.fill: parent; color: "#050505"; opacity: 0.45 }

    Column {
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: 48; bottomMargin: 40 }
        spacing: 2
        Text { id: clock; color: "#F5F5F5"; font.pixelSize: 64; font.family: "monospace"; text: Qt.formatTime(new Date(), "hh:mm") }
        Text { color: "#A6A6A6"; font.pixelSize: 16; font.family: "monospace"; text: Qt.formatDate(new Date(), "dddd, d MMMM yyyy") }
        Timer { interval: 10000; running: true; repeat: true; onTriggered: clock.text = Qt.formatTime(new Date(), "hh:mm") }
    }

    Connections {
        target: sddm
        function onLoginFailed() { root.failure = "Usuário ou senha incorretos."; password.text = ""; password.focus = true }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(452, root.width - 16)
        height: form.implicitHeight + 48
        color: "#101010"; opacity: 0.92; border.color: "#9F1423"
    }

    Column {
        id: form
        anchors.centerIn: parent
        width: Math.min(420, root.width - 32)
        spacing: 12

        Rectangle { width: parent.width; height: 3; color: "#E32636" }
        Text { text: "NIGHTMARE OS"; color: "#F5F5F5"; font.pixelSize: 28; font.bold: true; font.letterSpacing: 4; font.family: "monospace" }
        Text { text: "BUILD FROM ZERO. ENGINEER EVERYTHING."; color: "#A6A6A6"; font.pixelSize: 11; font.letterSpacing: 2; font.family: "monospace" }

        Rectangle {
            visible: config.notice !== ""
            width: parent.width
            height: noticeText.implicitHeight + 24
            color: "#101010"
            border.color: "#D95716"
            Text { id: noticeText; anchors.fill: parent; anchors.margins: 12; text: config.notice; color: "#F5F5F5"; wrapMode: Text.WordWrap; font.pixelSize: 13 }
        }

        TextField { id: user; width: parent.width; placeholderText: "Usuário"; text: userModel.lastUser; color: "#F5F5F5"; background: Rectangle { color: "#050505"; border.color: user.activeFocus ? "#FF781F" : "#A6A6A6" }
            KeyNavigation.tab: password; Keys.onReturnPressed: password.focus = true }
        TextField { id: password; width: parent.width; placeholderText: "Senha"; echoMode: TextInput.Password; color: "#F5F5F5"; background: Rectangle { color: "#050505"; border.color: password.activeFocus ? "#FF781F" : "#A6A6A6" }
            KeyNavigation.tab: session; Keys.onReturnPressed: sddm.login(user.text, password.text, session.currentIndex) }
        ComboBox { id: session; width: parent.width; model: sessionModel; textRole: "name"; currentIndex: sessionModel.lastIndex; KeyNavigation.tab: go }

        Text { text: root.failure; color: "#FF781F"; font.pixelSize: 13; visible: root.failure !== "" }

        Button { id: go; width: parent.width; text: "Entrar"; onClicked: sddm.login(user.text, password.text, session.currentIndex)
            contentItem: Text { text: go.text; color: "#F5F5F5"; horizontalAlignment: Text.AlignHCenter; font.bold: true }
            background: Rectangle { color: go.hovered || go.activeFocus ? "#D95716" : "#9F1423"; border.color: "#E32636" } }
    }

    Component.onCompleted: { if (user.text === "") user.focus = true; else password.focus = true }
}
