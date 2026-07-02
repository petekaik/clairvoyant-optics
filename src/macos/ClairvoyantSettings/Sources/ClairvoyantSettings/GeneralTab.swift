import SwiftUI

struct GeneralTab: View {
    @EnvironmentObject var store: ConfigStore
    @State private var host = "127.0.0.1"
    @State private var port = "8765"
    @State private var logLevel = "INFO"
    @State private var launchAtLogin = false
    let logLevels = ["DEBUG", "INFO", "WARNING", "ERROR"]

    var body: some View {
        Form {
            Section(header: Text("API").font(.headline).foregroundStyle(.primary)) {
                HStack {
                    Text("Host:")
                        .frame(width: 80, alignment: .trailing)
                    TextField("API host", text: $host)
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { store.set(section: "web", key: "host", value: host) }
                    Text("Port:")
                        .frame(width: 50, alignment: .trailing)
                    TextField("Port", text: $port)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 80)
                        .onSubmit { store.set(section: "web", key: "port", value: Int(port) ?? 8765) }
                    Toggle("Enabled", isOn: Binding(
                        get: { store.config["api_enabled"] as? Bool ?? true },
                        set: { store.set(section: "web", key: "enabled", value: $0) }
                    ))
                }
            }

            Section(header: Text("Startup").font(.headline).foregroundStyle(.primary)) {
                Toggle("Launch at Login", isOn: $launchAtLogin)
                    .onChange(of: launchAtLogin) { store.set(section: "general", key: "launch_at_login", value: $0) }
            }

            Section(header: Text("Logging").font(.headline).foregroundStyle(.primary)) {
                Picker("Log Level:", selection: $logLevel) {
                    ForEach(logLevels, id: \.self) { level in Text(level) }
                }
                .pickerStyle(.segmented)
                .onChange(of: logLevel) { store.set(section: "general", key: "log_level", value: $0) }
            }

            if let err = store.lastError {
                Text("Daemon: \(err)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .onAppear(perform: syncFromStore)
        .task {
            for await _ in store.$config.values {
                syncFromStore()
            }
        }
    }

    private func syncFromStore() {
        host = store.config["api_host"] as? String ?? "127.0.0.1"
        port = String(store.config["api_port"] as? Int ?? 8765)
        logLevel = store.config["log_level"] as? String ?? "INFO"
        launchAtLogin = store.config["launch_at_login"] as? Bool ?? false
    }
}
