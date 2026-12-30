import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs.Commons
import qs.Widgets

Item {
    id: root

    property var pluginApi: null
    property int batteryPct: -1
    property int currentDpi: 0
    property bool connected: false
    property string mouseMode: ""

    implicitWidth: barLayout.implicitWidth + Style.marginS * 2
    implicitHeight: barLayout.implicitHeight

    Process {
        id: statusProc
        command: ["sh", "-c", "exec python3 \"$HOME/.local/share/dotfiles-ajazz/ajazz_status.py\" --json"]
        running: true

        stdout: SplitParser {
            onRead: data => {
                try {
                    const obj = JSON.parse(data.trim());
                    root.connected = Boolean(obj.connected);
                    root.batteryPct = obj.battery !== null && obj.battery !== undefined ? obj.battery : -1;
                    root.currentDpi = obj.dpi || 0;
                    root.mouseMode = obj.mode || "";
                } catch (e) {
                    root.connected = false;
                }
            }
        }
    }

    Timer {
        interval: pluginApi?.pluginSettings?.pollInterval || 10000
        running: true
        repeat: true
        onTriggered: {
            if (!statusProc.running) {
                statusProc.running = true;
            }
        }
    }

    RowLayout {
        id: barLayout
        anchors.centerIn: parent
        spacing: Style.marginXS

        NIcon {
            icon: "mouse"
            color: root.batteryPct >= 0 && root.batteryPct <= 20
                ? Color.mError
                : Color.mOnSurface
        }

        NText {
            text: {
                if (root.batteryPct < 0) return "--";
                const showDpi = pluginApi?.pluginSettings?.showDpi ?? false;
                return showDpi && root.currentDpi > 0
                    ? `${root.batteryPct}% · ${root.currentDpi}`
                    : `${root.batteryPct}%`;
            }
            color: root.batteryPct >= 0 && root.batteryPct <= 20
                ? Color.mError
                : Color.mOnSurface
        }
    }

    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            if (!statusProc.running) {
                statusProc.running = true;
            }
        }
    }
}
