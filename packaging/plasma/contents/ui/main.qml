pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root
    preferredRepresentation: fullRepresentation
    readonly property bool empty: feed.devices.length === 0
    Plasmoid.status: empty ? PlasmaCore.Types.HiddenStatus : PlasmaCore.Types.ActiveStatus
    toolTipMainText: ""
    toolTipSubText: ""

    Feed { id: feed }

    // The task manager expands to the left of us. Reserve only the trailing
    // gap needed to center the badges relative to this particular panel.
    property int trailing: 0
    readonly property int stripWidth: Math.ceil(fullRepresentationItem?.implicitWidth ?? 0)
    readonly property int limit: Math.max(100, Math.floor((Window.width || 1200) * 0.38))
    readonly property int extent: empty ? 32 : Math.min(stripWidth, limit)
    Layout.minimumWidth: Math.max(1, extent)
    Layout.preferredWidth: Layout.minimumWidth + (empty ? 0 : trailing)
    Layout.maximumWidth: Layout.preferredWidth
    Layout.fillWidth: false

    function alignStrip() {
        if (empty || !Window.window || width <= 0 || !stripWidth) return
        const right = mapToItem(null, width, 0).x
        const gap = Math.round(right - Window.width / 2 - extent / 2)
        trailing = Math.max(0, Math.min(gap, Math.floor(Window.width / 2) - extent))
    }

    Timer {
        id: alignTimer
        interval: 80
        onTriggered: root.alignStrip()
    }
    onWidthChanged: alignTimer.restart()
    onExtentChanged: alignTimer.restart()
    onEmptyChanged: alignTimer.restart()
    Connections {
        target: root.parent
        function onXChanged() { alignTimer.restart() }
    }
    Connections {
        target: root.Window.window
        function onWidthChanged() { alignTimer.restart() }
    }

    fullRepresentation: Item {
        implicitWidth: strip.implicitWidth

        Flickable {
            id: viewport
            width: Math.min(parent.width, root.extent)
            height: parent.height
            contentWidth: strip.implicitWidth
            contentHeight: height
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            interactive: contentWidth > width
            WheelHandler {
                enabled: viewport.interactive
                onWheel: event => {
                    viewport.contentX = Math.min(viewport.contentWidth - viewport.width,
                        Math.max(0, viewport.contentX - event.angleDelta.y / 2))
                    event.accepted = true
                }
            }
            Strip {
                id: strip
                height: viewport.height
                devices: feed.devices
                onSelected: index => feed.showDevice(index)
            }
        }
    }
}
