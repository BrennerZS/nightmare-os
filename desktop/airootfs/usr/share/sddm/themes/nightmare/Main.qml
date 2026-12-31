import QtQuick 2.15
import QtQuick.Controls 2.15

// NIGHTMARE OS login — institutional style. Palette: #050505 #101010 #F5F5F5 #A6A6A6 #E32636 #9F1423 #FF781F #D95716.
Rectangle {
    id: root
    width: 1280
    height: 720
    color: "#050505"

    property string failure: ""
    // Wide screens: emblem on the left, access card on the right. Narrow screens: card centred, emblem faint behind it.
    readonly property bool wide: root.width >= 1000
    readonly property real cardOffset: wide ? root.width * 0.29 : 0
    // Cinematic backdrop: the project's wallpapers, cross-fading with a slow zoom. background.jpg stays underneath.
    property int scene: 0
    readonly property var scenes: ["NightmareTrinity", "NightmareWolf", "NightmareRonin"]
    // HUD corner brackets around the whole screen
    Repeater {
        model: 4
        delegate: Item {
            z: 5; width: 46; height: 46
            x: index % 2 ? root.width - width - 14 : 14
            y: index > 1 ? root.height - height - 14 : 14
            Rectangle { width: parent.width; height: 3; color: "#FF781F"; y: index > 1 ? parent.height - 3 : 0 }
            Rectangle { width: 3; height: parent.height; color: "#FF781F"; x: index % 2 ? parent.width - 3 : 0 }
        }
    }
    Text {
        z: 5; visible: root.wide
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: 74; bottomMargin: 34 }
        text: "▶ PRESSIONE ENTER PARA ENTRAR"; color: "#F5F5F5"
        font.family: "monospace"; font.bold: true; font.pixelSize: 15; font.letterSpacing: 3
        SequentialAnimation on opacity { loops: Animation.Infinite
            NumberAnimation { to: 0.25; duration: 900 }
            NumberAnimation { to: 1.0; duration: 900 } }
    }
    Timer { interval: 12000; running: true; repeat: true; onTriggered: root.scene = (root.scene + 1) % root.scenes.length }

    Image { anchors.fill: parent; source: "background.jpg"; fillMode: Image.PreserveAspectCrop; asynchronous: true }
    Repeater {
        model: root.scenes
        delegate: Image {
            readonly property bool current: index === root.scene
            anchors.fill: parent
            source: "file:///usr/share/wallpapers/" + modelData + "/contents/images/1920x1080.jpg"
            fillMode: Image.PreserveAspectCrop; asynchronous: true
            mirror: modelData === "NightmareRonin"  // keeps the figure clear of the access card
            opacity: current ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 2500; easing.type: Easing.InOutQuad } }
            scale: current ? 1.09 : 1.0
            Behavior on scale { NumberAnimation { duration: 14500; easing.type: Easing.OutSine } }
        }
    }
    Rectangle { anchors.fill: parent; color: "#050505"; opacity: 0.12 }

    // rising embers: a few dozen tiny squares, animated on the scene graph only (no shaders, no particles module)
    Repeater {
        model: 36
        delegate: Rectangle {
            id: spark
            readonly property real lane: (index * 0.618034) % 1
            readonly property int rise: 5200 + (index * 977) % 6800
            width: 2 + index % 3; height: width; radius: width / 2
            color: index % 3 === 0 ? "#FF781F" : "#E32636"
            x: lane * root.width; y: root.height + 10
            SequentialAnimation on y { loops: Animation.Infinite
                PauseAnimation { duration: (index * 431) % 5000 }
                NumberAnimation { from: root.height + 10; to: root.height * 0.12; duration: spark.rise } }
            opacity: Math.max(0, Math.min(1, (y - root.height * 0.12) / (root.height * 0.5)))
        }
    }

    // emblem: still base plus two animated layers (halo pulse, eyes flicker). Same square, so they stack exactly.
    Item {
        id: emblem
        height: 120
        width: height
        x: 32
        y: 24
        visible: root.wide
        Image { id: emblemBase; anchors.fill: parent; source: "emblem.png"; smooth: true; fillMode: Image.PreserveAspectFit
            opacity: 0
            NumberAnimation on opacity { from: 0; to: 1; duration: 2200; easing.type: Easing.InOutQuad } }
        Image { anchors.fill: parent; source: "emblem-halo.png"; smooth: true; fillMode: Image.PreserveAspectFit; opacity: 0.2
            SequentialAnimation on opacity { loops: Animation.Infinite
                NumberAnimation { to: 1.0; duration: 1200; easing.type: Easing.InOutSine }
                NumberAnimation { to: 0.25; duration: 1200; easing.type: Easing.InOutSine } } }
        Image { anchors.fill: parent; source: "emblem-eyes.png"; smooth: true; fillMode: Image.PreserveAspectFit; opacity: 0.8
            SequentialAnimation on opacity { loops: Animation.Infinite
                NumberAnimation { to: 1.0; duration: 140 }
                NumberAnimation { to: 0.7; duration: 380 }
                NumberAnimation { to: 0.9; duration: 220 }
                NumberAnimation { to: 0.55; duration: 600 }
                NumberAnimation { to: 1.0; duration: 260 }
                PauseAnimation { duration: 1400 }
                NumberAnimation { to: 0.1; duration: 70 }
                NumberAnimation { to: 0.9; duration: 110 } } }
    }

    // letterhead
    Rectangle { anchors { top: parent.top; left: parent.left; right: parent.right } height: 3; color: "#E32636" }
    Column {
        anchors { top: parent.top; left: parent.left; leftMargin: root.wide ? 164 : 24; topMargin: 52 }
        spacing: 6
        Text { text: "NIGHTMARE OS"; color: "#F5F5F5"; font.pixelSize: root.wide ? 42 : 24; font.bold: true; font.letterSpacing: root.wide ? 10 : 4; style: Text.Outline; styleColor: "#9F1423"; font.family: "monospace" }
        Text { text: "PLATAFORMA DE OPERAÇÕES AVANÇADAS"; color: "#FF781F"; font.pixelSize: 12; font.letterSpacing: 3; font.family: "monospace" }
    }

    // official clock, lower-left, formal
    Column {
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: 48; bottomMargin: 40 }
        spacing: 2
        Text { id: clock; color: "#F5F5F5"; font.pixelSize: 56; font.family: "monospace"; text: Qt.formatTime(new Date(), "hh:mm") }
        Text { color: "#A6A6A6"; font.pixelSize: 15; font.family: "monospace"; text: Qt.formatDate(new Date(), "dddd, d MMMM yyyy") }
        Timer { interval: 10000; running: true; repeat: true; onTriggered: clock.text = Qt.formatTime(new Date(), "hh:mm") }
    }

    // Login by user name, local e-mail (name@nightmare.local) or Nightmare ID. The ID is in the account's full name.
    Repeater {
        id: accounts
        model: userModel
        delegate: Item { visible: false; property string login: model.name; property string full: model.realName || "" }
    }
    function resolveLogin(typed) {
        var t = typed.trim()
        var mail = "@nightmare.local"
        if (t.toLowerCase().slice(-mail.length) === mail) return t.slice(0, -mail.length)
        if (t.indexOf("@") !== -1) {
            for (var j = 0; j < accounts.count; j++) {
                var u = accounts.itemAt(j)
                if (u && u.full.toLowerCase().split(" ").indexOf(t.toLowerCase()) !== -1) return u.login
            }
        }
        var id = t.toUpperCase()
        if (/^NM-[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$/.test(id)) {
            for (var i = 0; i < accounts.count; i++) {
                var a = accounts.itemAt(i)
                if (a && a.full.split(" ").indexOf(id) !== -1) return a.login
            }
        }
        return t
    }
    function authenticate() { root.failure = ""; sddm.login(resolveLogin(user.text), password.text, session.currentIndex) }

    Connections {
        target: sddm
        function onLoginFailed() { root.failure = "Acesso negado: usuário ou senha incorretos."; password.text = ""; password.focus = true }
    }

    // access card: centered, strict, single red rule
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.horizontalCenterOffset: root.cardOffset
        width: Math.min(452, root.width - 16)
        height: form.implicitHeight + 48
        color: "#e00a0a0c"; radius: 18; border.width: 2; border.color: "#E32636"
        SequentialAnimation on border.color { loops: Animation.Infinite
            ColorAnimation { to: "#FF781F"; duration: 2200 }
            ColorAnimation { to: "#E32636"; duration: 2200 } }
        opacity: 0; NumberAnimation on opacity { from: 0; to: 1; duration: 600; easing.type: Easing.OutCubic }
    }

    Column {
        id: form
        anchors.verticalCenter: parent.verticalCenter
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.horizontalCenterOffset: root.cardOffset
        width: Math.min(420, root.width - 32)
        spacing: 12

        Rectangle { width: parent.width; height: 3
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#E32636" }
                GradientStop { position: 0.6; color: "#FF781F" }
                GradientStop { position: 1.0; color: "#00FF781F" } } }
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

        TextField { id: user; width: parent.width; placeholderText: "Usuário, e-mail ou Nightmare ID"; placeholderTextColor: "#A6A6A6"; text: userModel.lastUser; color: "#F5F5F5"; background: Rectangle { radius: 10; color: "#050505"; border.color: user.activeFocus ? "#E32636" : "#A6A6A6" }
            KeyNavigation.tab: password; Keys.onReturnPressed: password.focus = true }
        TextField { id: password; width: parent.width; placeholderText: "Senha"; placeholderTextColor: "#A6A6A6"; echoMode: TextInput.Password; color: "#F5F5F5"; background: Rectangle { radius: 10; color: "#050505"; border.color: password.activeFocus ? "#E32636" : "#A6A6A6" }
            KeyNavigation.tab: session; Keys.onReturnPressed: root.authenticate() }
        ComboBox { id: session; height: 40
            contentItem: Text { leftPadding: 12; text: session.displayText; color: "#F5F5F5"; verticalAlignment: Text.AlignVCenter; font.pixelSize: 13 }
            background: Rectangle { radius: 10; color: "#050505"; border.color: session.activeFocus ? "#E32636" : "#A6A6A6" } width: parent.width; model: sessionModel; textRole: "name"; currentIndex: sessionModel.lastIndex; KeyNavigation.tab: go }

        Text { text: root.failure; color: "#E32636"; font.pixelSize: 13; visible: root.failure !== "" }

        Button { id: go; width: parent.width; text: "Autenticar"; onClicked: root.authenticate()
            contentItem: Text { text: go.text; color: "#F5F5F5"; horizontalAlignment: Text.AlignHCenter; font.bold: true; font.letterSpacing: 1 }
            background: Rectangle { radius: 10
                gradient: Gradient { orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: go.hovered || go.activeFocus ? "#E32636" : "#9F1423" }
                    GradientStop { position: 1.0; color: go.hovered || go.activeFocus ? "#FF781F" : "#E32636" } } } }
    }

    Component.onCompleted: { if (user.text === "") user.focus = true; else password.focus = true }
}
