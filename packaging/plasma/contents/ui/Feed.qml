import QtQuick
import org.kde.plasma.workspace.dbus as DBus

Item {
    id: feed
    readonly property string service: "io.github.DronCorleone.UWC"
    readonly property string iface: service + ".Panel"
    property var devices: []

    function load(payload) {
        try {
            const rows = JSON.parse(payload)
            devices = Array.isArray(rows) ? rows : []
        } catch (error) {
            devices = []
        }
    }

    function showDevice(index) {
        DBus.SessionBus.asyncCall({
            service, path: "/Panel", iface, member: "Show",
            signature: "(i)", arguments: [new DBus.int32(index)]
        }, () => {}, () => {})
    }

    DBus.SignalWatcher {
        busType: DBus.BusType.Session
        service: feed.service
        path: "/Panel"
        iface: feed.iface
        function dbusDevicesChanged(payload) {
            feed.load(payload)
        }
    }

    DBus.DBusServiceWatcher {
        busType: DBus.BusType.Session
        watchedService: feed.service
        onRegisteredChanged: {
            if (!registered) {
                feed.devices = []
                return
            }
            DBus.SessionBus.asyncCall({
                service: feed.service, path: "/Panel", iface: feed.iface, member: "Devices"
            }, result => feed.load(result.value), () => feed.load("[]"))
        }
    }
}
