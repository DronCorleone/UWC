pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami
import "icons.js" as Icons

Row {
    id: strip
    required property var devices
    signal selected(int index)
    spacing: 3

    Repeater {
        model: strip.devices

        delegate: Item {
            id: badge
            required property int index
            required property var modelData
            readonly property color ink: Kirigami.Theme.textColor
            readonly property color accent: modelData.low ? Kirigami.Theme.negativeTextColor
                : modelData.unknown ? ink : ink.hslLightness > 0.5 ? "#69efbd" : "#00765f"
            readonly property string caption: modelData.name + " · " + modelData.text + "\n" + modelData.detail
            height: strip.height
            width: content.implicitWidth + 14
            opacity: modelData.unknown && !hover.hovered ? 0.6 : 1
            activeFocusOnTab: true
            Accessible.role: Accessible.Button
            Accessible.name: caption
            Accessible.onPressAction: strip.selected(index)
            Keys.onReturnPressed: strip.selected(index)
            Keys.onSpacePressed: strip.selected(index)

            Rectangle {
                anchors.centerIn: parent
                width: parent.width
                height: Math.min(parent.height, 32)
                radius: 8
                color: badge.ink
                opacity: tap.pressed ? 0.19 : hover.hovered || badge.activeFocus ? 0.1 : 0
            }

            Row {
                id: content
                spacing: 5
                anchors.centerIn: parent
                Image {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(20, badge.height)
                    height: width
                    sourceSize.width: 48
                    sourceSize.height: 48
                    source: Icons.symbol(badge.modelData.kind, badge.accent)
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: (badge.modelData.charging ? "ϟ " : "") + badge.modelData.text
                    textFormat: Text.PlainText
                    color: badge.modelData.low || badge.modelData.charging ? badge.accent : badge.ink
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    font.italic: badge.modelData.manual
                }
            }

            HoverHandler {
                id: hover
                cursorShape: Qt.PointingHandCursor
            }
            TapHandler {
                id: tap
                onTapped: strip.selected(badge.index)
            }
            QQC.ToolTip {
                visible: hover.hovered
                delay: 350
                text: badge.caption
                contentItem: Text {
                    text: badge.caption
                    color: Kirigami.Theme.textColor
                    textFormat: Text.PlainText
                    horizontalAlignment: Text.AlignHCenter
                }
            }
        }
    }
}
