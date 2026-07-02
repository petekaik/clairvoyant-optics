import SwiftUI

struct AdvancedTab: View {
    @EnvironmentObject var store: ConfigStore

    var body: some View {
        Form {
            Section(header: Text("Updates").font(.headline).foregroundStyle(.primary)) {
                Toggle("Auto-update", isOn: Binding(
                    get: { store.config["auto_update"] as? Bool ?? false },
                    set: { store.set(section: "telemetry", key: "auto_update", value: $0) }
                ))
            }

            Section(header: Text("Privacy").font(.headline).foregroundStyle(.primary)) {
                Toggle("Error reporting", isOn: Binding(
                    get: { store.config["error_reporting"] as? Bool ?? false },
                    set: { store.set(section: "telemetry", key: "error_reporting", value: $0) }
                ))
            }

            Section(header: Text("Home WiFi SSIDs").font(.headline).foregroundStyle(.primary)) {
                TextEditor(text: Binding(
                    get: { store.config["home_ssids"] as? String ?? "" },
                    set: { store.set(section: "battery", key: "home_ssids", value: $0) }
                ))
                .font(.body)
                .frame(minHeight: 80)
                Text("Comma-separated list of trusted home SSIDs")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            HStack {
                Spacer()
                Button("Reload Config") { store.reload() }
                    .buttonStyle(.bordered)
                Button("Test Notification") { testNotify() }
                    .buttonStyle(.borderedProminent)
                Spacer()
            }
        }
        .padding()
    }

    private func testNotify() {
        Task {
            _ = await store.ipc.call(method: "test_notify", params: [
                "title": "Clairvoyant Settings",
                "message": "Test notification from SwiftUI settings",
                "sound_name": "default",
            ])
        }
    }
}
