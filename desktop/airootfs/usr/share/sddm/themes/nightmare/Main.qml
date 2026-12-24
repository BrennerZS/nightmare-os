import QtQuick 2.15
import QtQuick.Controls 2.15
import SddmComponents 2.0

// NIGHTMARE OS login — institutional style. Palette: #050505 #101010 #F5F5F5 #A6A6A6 #E32636 #9F1423 #FF781F #D95716.
Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#050505"

    property string failure: ""

    Image { anchors.fill: parent; source: "background.jpg"; fillMode: Image.PreserveAspectCrop; asynchronous: true }
    Rectangle { anchors.fill: parent; color: "#050505"; opacity: 0.55 }

    // letterhead
    Rectangle { anchors { top: parent.top; left: parent.left; right: parent.right } height: 3; color: "#E32636" }
    Column {
        anchors { top: parent.top; horizontalCenter: parent.horizontalCenter; topMargin: 56 }
        spacing: 6
        Text { text: "NIGHTMARE OS"; color: "#F5F5F5"; font.pixelSize: 30; font.bold: true; font.letterSpacing: 6; font.family: "monospace"; anchors.horizontalCenter: parent.horizontalCenter }
        Text { text: "PLATAFORMA DE OPERAÇÕES AVANÇADAS"; color: "#A6A6A6"; font.pixelSize: 12; font.letterSpacing: 3; font.family: "monospace"; anchors.horizontalCenter: parent.horizontalCenter }
    }

    // official clock, lower-left, formal
    Column {
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: 48; bottomMargin: 40 }
        spacing: 2
        Text { id: clock; color: "#F5F5F5"; font.pixelSize: 56; font.family: "monospace"; text: Qt.formatTime(new Date(), "hh:mm") }
        Text { color: "#A6A6A6"; font.pixelSize: 15; font.family: "monospace"; text: Qt.formatDate(new Date(), "dddd, d MMMM yyyy") }
        Timer { interval: 10000; running: true; repeat: true; onTriggered: clock.text = Qt.formatTime(new Date(), "hh:mm") }
    }

    Connections {
        target: sddm
        function onLoginFailed() { root.failure = "Acesso negado: usuário ou senha incorretos."; password.text = ""; password.focus = true }
    }

    // access card: centered, strict, single red rule
    Rectangle {
        anchors.centerIn: parent
        width: Math.min(452, root.width - 16)
        height: form.implicitHeight + 48
        color: "#101010"; opacity: 0.94; border.color: "#101010"
        Rectangle { width: parent.width; height: 1; color: "#A6A6A6"; anchors { top: parent.top; left: parent.left; right: parent.right; topMargin: 12 } anchors.margins: 0 }
    }

    Column {
        id: form
        anchors.centerIn: parent
        width: Math.min(420, root.width - 32)
        spacing: 12

        Rectangle { width: parent.width; height: 3; color: "#9F1423" }
        Text { text: "IDENTIFICAÇÃO DE OPERADOR"; color: "#F5F5F5"; font.pixelSize: 15; font.bold: true; font.letterSpacing: 2; font.family: "monospace" }
        Text { text: "SISTEMA CONTROLADO · ACESSO REGISTRADO"; color: "#A6A6A6"; font.pixelSize: 10; font.letterSpacing: 2; font.family: "monospace" }

        Rectangle {
            visible: config.notice !== ""
            width: parent.width
            height: noticeText.implicitHeight + 24
            color: "#101010"
            border.color: "#D95716"
            Text { id: noticeText; anchors.fill: parent; anchors.margins: 12; text: config.notice; color: "#F5F5F5"; wrapMode: Text.WordWrap; font.pixelSize: 13 }
        }

        TextField { id: user; width: parent.width; placeholderText: "Usuário"; text: userModel.lastUser; color: "#F5F5F5"; background: Rectangle { color: "#050505"; border.color: user.activeFocus ? "#E32636" : "#A6A6A6" }
            KeyNavigation.tab: password; Keys.onReturnPressed: password.focus = true }
        TextField { id: password; width: parent.width; placeholderText: "Senha"; echoMode: TextInput.Password; color: "#F5F5F5"; background: Rectangle { color: "#050505"; border.color: password.activeFocus ? "#E32636" : "#A6A6A6" }
            KeyNavigation.tab: session; Keys.onReturnPressed: sddm.login(user.text, password.text, session.currentIndex) }
        ComboBox { id: session; width: parent.width; model: sessionModel; textRole: "name"; currentIndex: sessionModel.lastIndex; KeyNavigation.tab: go }

        Text { text: root.failure; color: "#E32636"; font.pixelSize: 13; visible: root.failure !== "" }

        Button { id: go; width: parent.width; text: "Autenticar"; onClicked: sddm.login(user.text, password.text, session.currentIndex)
            contentItem: Text { text: go.text; color: "#F5F5F5"; horizontalAlignment: Text.AlignHCenter; font.bold: true; font.letterSpacing: 1 }
            background: Rectangle { color: go.hovered || go.activeFocus ? "#E32636" : "#9F1423" } }
    }

    Component.onCompleted: { if (user.text === "") user.focus = true; else password.focus = true }
}
