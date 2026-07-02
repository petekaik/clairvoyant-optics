import SwiftUI

struct NotificationsTab: View {
    @EnvironmentObject var store: ConfigStore
    @State private var dndStart = ""
    @State private var dndEnd = ""
    @State private var showTestResult = false
    @State private var testResultMessage = ""

    let familySounds = ["default", "pop", "ping", "submarine"]
    let alertSounds = ["default", "alarm", "siren", "bell"]

    private var timeRegex: NSRegularExpression {
        try! NSRegularExpression(pattern: "^([01]?[0-9]|2[0-3]):[0-5][0-9]$")
    }

    var body: some View {
        Form {
            Section {
                ToggleRow(title: "Enable notifications", isOn: bindingBool(for: "notifications_enabled", section: "notifications", key: "enabled"))
                ToggleRow(title: "Notify on family detected", isOn: bindingBool(for: "notify_on_family", section: "notifications", key: "notify_on_family"))
                ToggleRow(title: "Notify on unknown person", isOn: bindingBool(for: "notify_on_unknown", section: "notifications", key: "notify_on_unknown"))
            } header: {
                SectionHeader(title: "General")
            }

            Section {
                Picker("Family sound:", selection: bindingString(for: "notification_sound_family", section: "notifications", key: "sound_family")) {
                    ForEach(familySounds, id: \.self) { Text($0) }
                }
                Picker("Alert sound:", selection: bindingString(for: "notification_sound_alert", section: "notifications", key: "sound_alert")) {
                    ForEach(alertSounds, id: \.self) { Text($0) }
                }
            } header: {
                SectionHeader(title: "Sounds")
            }

            Section {
                HStack {
                    FieldRow(label: "Start:", text: $dndStart, prompt: "HH:MM", isValid: isValidTime(dndStart) || dndStart.isEmpty)
                    FieldRow(label: "End:", text: $dndEnd, prompt: "HH:MM", isValid: isValidTime(dndEnd) || dndEnd.isEmpty)
                }
                .onAppear { syncDND() }
                HStack {
                    Button("Test Notification") { testNotification(alert: false) }
                        .buttonStyle(.bordered)
                    Button("Test Alert") { testNotification(alert: true) }
                        .buttonStyle(.borderedProminent)
                    Spacer()
                }
                if showTestResult {
                    Text(testResultMessage)
                        .font(.caption)
                        .foregroundStyle(testResultMessage.hasPrefix("✅") ? Theme.success : Color(.secondaryLabelColor))
                }
            } header: {
                SectionHeader(title: "Do Not Disturb")
            }
        }
        .padding()
    }

    private func syncDND() {
        dndStart = store.config["notification_dnd_start"] as? String ?? ""
        dndEnd = store.config["notification_dnd_end"] as? String ?? ""
    }

    private func isValidTime(_ text: String) -> Bool {
        if text.isEmpty { return true }
        let range = NSRange(text.startIndex..., in: text)
        return timeRegex.firstMatch(in: text, options: [], range: range) != nil
    }

    private func bindingBool(for flatKey: String, section: String, key: String) -> Binding<Bool> {
        Binding(
            get: { store.config[flatKey] as? Bool ?? false },
            set: { store.set(section: section, key: key, value: $0) }
        )
    }

    private func bindingString(for flatKey: String, section: String, key: String) -> Binding<String> {
        Binding(
            get: { store.config[flatKey] as? String ?? "" },
            set: {
                store.set(section: section, key: key, value: $0)
                if flatKey == "notification_dnd_start" { dndStart = $0 }
                if flatKey == "notification_dnd_end" { dndEnd = $0 }
            }
        )
    }

    private func testNotification(alert: Bool) {
        Task {
            let soundKey = alert ? "sound_alert" : "sound_family"
            let cfgValue = store.config["notification_\(soundKey)"] as? String ?? "default"
            let result = await store.ipc.call(method: "test_notify", params: [
                "title": alert ? "Clairvoyant Alert" : "Clairvoyant Notification",
                "message": alert ? "Test alert sound." : "Test notification sound.",
                "sound_key": soundKey,
                "sound_name": cfgValue,
            ])
            await MainActor.run {
                if result != nil {
                    testResultMessage = "✅ Notification sent via daemon."
                } else {
                    testResultMessage = fallbackNotify(title: alert ? "Clairvoyant Alert" : "Clairvoyant Notification",
                                                       message: alert ? "Test alert sound." : "Test notification sound.",
                                                       sound: cfgValue)
                }
                showTestResult = true
            }
        }
    }

    private func fallbackNotify(title: String, message: String, sound: String) -> String {
        let script = "display notification \"\(message)\" with title \"\(title)\" sound name \"\(sound)\""
        let task = Process()
        task.launchPath = "/usr/bin/osascript"
        task.arguments = ["-e", script]
        task.standardOutput = nil
        task.standardError = nil
        do {
            try task.run()
            task.waitUntilExit()
            return task.terminationStatus == 0 ? "✅ Notification sent via osascript." : "⚠️ osascript returned error."
        } catch {
            return "⚠️ Notification fallback failed: \(error.localizedDescription)"
        }
    }
}
