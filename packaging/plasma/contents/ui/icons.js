.pragma library

const shapes = {
    "mouse": "<rect x=\"5\" y=\"2\" width=\"14\" height=\"20\" rx=\"7\"/><path d=\"M12 6v4\"/>",
    "keyboard": "<rect x=\"1\" y=\"5\" width=\"22\" height=\"14\" rx=\"3\"/><path d=\"M5 9h.1M9 9h.1M13 9h.1M18 9h.1M5 12h.1M9 12h.1M13 12h.1M18 12h.1M8 15.5h8\"/>",
    "gamepad": "<path d=\"M8 6h8q4 0 5 5l1 6q0 5-6-1H8q-6 6-6 1l1-6q1-5 5-5zM6 11h4m-2-2v4m7-1h.1M18 10h.1\"/>",
    "buds": "<path d=\"M3 9a4 4 0 118 0v9a2 2 0 01-4 0v-5q-4 0-4-4zM21 9a4 4 0 10-8 0v9a2 2 0 004 0v-5q4 0 4-4z\"/>",
    "headset": "<path d=\"M3 15v-3a9 9 0 0118 0v3M5 12h2v8H5q-2 0-2-2v-4q0-2 2-2zM19 12h-2v8h2q2 0 2-2v-4q0-2-2-2z\"/>",
    "bluetooth": "<path d=\"M6 6l12 12-6 4V2l6 4L6 18\"/>",
    "device": "<rect x=\"5\" y=\"2\" width=\"14\" height=\"20\" rx=\"3\"/><path d=\"M11 18h2\"/>"
}

function symbol(kind, color) {
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">'
        + '<g fill="none" stroke="' + color + '" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'
        + (shapes[kind] || shapes.device) + '</g></svg>'
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg)
}
