import SwiftUI

struct AdvancedTab: View {
    @EnvironmentObject var store: ConfigStore
    @State private var newSSID = ""
    @State private var ssids: [String] = []
    @State private var showResetConfirmation = false
    @State private var launchAtLogin = false

    var body: some View {
        Form {
            Section {
                Toggle("Auto-update", isOn: Binding(
                    get: { store.config["auto_update"] as? Bool ?? false },
                    set: { store.set(section: "telemetry", key: "auto_update", value: $0) }
                ))
                Toggle("Error reporting", isOn: Binding(
                    get: { store.config["error_reporting"] as? Bool ?? false },
                    set: { store.set(section: "telemetry", key: "error_reporting", value: $0) }
                ))
            } header: {
                SectionHeader(title: "Telemetry")
            }

            Section {
                Toggle("Launch at Login", isOn: $launchAtLogin)
                    .onChange(of: launchAtLogin) { isOn in
                        store.set(section: "general", key: "launch_at_login", value: isOn)
                        updateLaunchAgent(enabled: isOn)
                    }
            } header: {
                SectionHeader(title: "Login Items")
            }

            Section {
                HStack {
                    TextField("New WiFi SSID", text: $newSSID)
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { addSSID() }
                    Button("Add") { addSSID() }
                        .buttonStyle(.borderedProminent)
                }
                if ssids.isEmpty {
                    Text("No home SSIDs configured.")
                        .foregroundStyle(.secondary)
                } else {
                    ForEach(ssids, id: \.self) { ssid in
                        HStack {
                            Text(ssid)
                            Spacer()
                            Button(role: .destructive) { deleteSSID(ssid) } label: {
                                Label("Delete", systemImage: "minus.circle.fill")
                                    .labelStyle(.iconOnly)
                            }
                            .buttonStyle(.borderless)
                            .foregroundStyle(Theme.destructive)
                        }
                    }
                }
            } header: {
                SectionHeader(title: "Home WiFi SSIDs")
            }

            Section {
                HStack {
                    Button("Open Logs Folder") { openLogsFolder() }
                        .buttonStyle(.bordered)
                    Spacer()
                    Button("Reload Config") { store.reload() }
                        .buttonStyle(.bordered)
                    Button("Reset to Defaults…") { showResetConfirmation = true }
                        .buttonStyle(.borderedProminent)
                        .tint(Theme.destructive)
                }
            } header: {
                SectionHeader(title: "Maintenance")
            }
        }
        .padding()
        .alert("Reset to Defaults?", isPresented: $showResetConfirmation) {
            Button("Cancel", role: .cancel) { }
            Button("Reset", role: .destructive) {
                store.resetToDefaults()
            }
        } message: {
            Text("This will restore all settings to their default values. Cameras and custom data will be preserved unless you also delete config.yaml manually.")
        }
        .onAppear {
            syncFromStore()
        }
    }

    private func syncFromStore() {
        let raw = store.config["home_ssids"] as? String ?? ""
        ssids = raw.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        launchAtLogin = store.config["launch_at_login"] as? Bool ?? false
    }

    private func addSSID() {
        let trimmed = newSSID.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty else { return }
        guard !ssids.contains(trimmed) else {
            newSSID = ""
            return
        }
        ssids.append(trimmed)
        store.set(section: "battery", key: "home_ssids", value: ssids)
        newSSID = ""
    }

    private func deleteSSID(_ ssid: String) {
        ssids.removeAll { $0 == ssid }
        store.set(section: "battery", key: "home_ssids", value: ssids)
    }

    private func openLogsFolder() {
        let logs = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Logs/clairvoyantd")
        try? FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true)
        NSWorkspace.shared.open(logs)
    }

    private func updateLaunchAgent(enabled: Bool) {
        let label = "com.nousresearch.clairvoyant.daemon"
        let agentsDir = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/LaunchAgents")
        let plist = agentsDir.appendingPathComponent("\(label).plist")
        try? FileManager.default.createDirectory(at: agentsDir, withIntermediateDirectories: true)
        if enabled {
            let project = "/Users/petekaik/projects/Clairvoyant-Optics"
            let venv = "\(project)/venv/bin/python"
            let daemon = "\(project)/src/service/daemon.py"
            let content = """
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>\(label)</string>
    <key>ProgramArguments</key>
    <array>
        <string>\(venv)</string>
        <string>\(daemon)</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>\(project)/logs/daemon.log</string>
    <key>StandardErrorPath</key>
    <string>\(project)/logs/daemon.log</string>
</dict>
</plist>
"""
            try? content.write(to: plist, atomically: true, encoding: .utf8)
            _ = shell("launchctl load \(plist.path) 2>&1 || true")
        } else {
            _ = shell("launchctl unload \(plist.path) 2>&1 || true")
            try? FileManager.default.removeItem(at: plist)
        }
    }

    private func shell(_ command: String) -> String {
        let task = Process()
        task.launchPath = "/bin/bash"
        task.arguments = ["-c", command]
        let pipe = Pipe()
        task.standardOutput = pipe
        task.standardError = pipe
        do {
            try task.run()
            task.waitUntilExit()
        } catch {
            return ""
        }
        return String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
    }
}
