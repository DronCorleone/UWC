// Run with the PlasmaShell scripting API. Leave every existing applet in order.
const plugin = "io.github.DronCorleone.uwc";
const tasks = ["org.kde.plasma.icontasks", "org.kde.plasma.taskmanager"];
for (const panel of panels()) {
    const widgets = panel.widgets();
    const existing = widgets.filter(item => item.type === plugin);
    if (removeUwc) {
        for (const item of existing) item.remove();
        continue;
    }
    const task = widgets.find(item => tasks.includes(item.type));
    if (panel.formFactor !== "horizontal" || !task) continue;
    if (!existing.length) {
        const index = task.index + 1;
        const widget = panel.addWidget(plugin);
        widget.index = index;
    }
    print("UWC · панель " + panel.id + " · экран " + (panel.screen + 1) + "\n");
}
