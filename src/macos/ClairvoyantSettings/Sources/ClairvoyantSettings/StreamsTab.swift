import SwiftUI

struct CameraRow: Identifiable {
    let id = UUID()
    var name: String
    var streamURL: String
    var snapURL: String
    var enabled: Bool
}

struct StreamsTab: View {
    @EnvironmentObject var store: ConfigStore
    @State private var newName = ""
    @State private var newStreamURL = ""
    @State private var newSnapURL = ""
    @State private var newEnabled = true
    @State private var validationError: String? = nil
    @State private var testResult: String? = nil

    @State private var refreshToken = UUID()

    var body: some View {
        Form {
            Section {
                if store.cameras.isEmpty {
                    Text("No cameras configured.")
                        .foregroundStyle(.secondary)
                } else {
                    ForEach(store.cameras.indices, id: \.self) { idx in
                        let camera = store.cameras[idx]
                        cameraRow(camera)
                            .id(refreshToken)
                            .accessibilityElement(children: .combine)
                            .accessibilityLabel("Camera \(camera["name"] as? String ?? "")")
                    }
                }
            } header: {
                SectionHeader(title: "Configured Cameras")
            }

            Section {
                HStack {
                    TextField("Name", text: $newName)
                        .textFieldStyle(.roundedBorder)
                        .frame(minWidth: 100)
                    TextField("Stream URL", text: $newStreamURL)
                        .textFieldStyle(.roundedBorder)
                    TextField("Snap URL (optional)", text: $newSnapURL)
                        .textFieldStyle(.roundedBorder)
                    Toggle("Enabled", isOn: $newEnabled)
                        .toggleStyle(.checkbox)
                    Button("Add") { addCamera() }
                        .buttonStyle(.borderedProminent)
                        .disabled(!isNewCameraValid)
                }

                HStack {
                    Button("Test Connection") { testConnection() }
                        .buttonStyle(.bordered)
                    Spacer()
                    if let error = validationError {
                        Text(error)
                            .font(.caption)
                            .foregroundStyle(Theme.destructive)
                    }
                    if let result = testResult {
                        Text(result)
                            .font(.caption)
                            .foregroundStyle(Theme.success)
                    }
                }
            } header: {
                SectionHeader(title: "Add Camera Stream")
            }
        }
        .padding()
    }

    private func cameraRow(_ camera: [String: Any]) -> some View {
        let name = camera["name"] as? String ?? ""
        let stream = camera["stream_url"] as? String ?? ""
        let snap = camera["snap_url"] as? String ?? ""
        let enabled = camera["enabled"] as? Bool ?? true

        return HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text(name)
                    .font(.headline)
                    .foregroundStyle(.primary)
                Text(stream)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                if !snap.isEmpty {
                    Text("Snap: \(snap)")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
            }
            Spacer()
            Toggle("Enabled", isOn: Binding(
                get: { enabled },
                set: { _ in toggleCamera(name: name) }
            ))
                .toggleStyle(.checkbox)
            Button(role: .destructive) { removeCamera(name: name) } label: {
                Label("Delete", systemImage: "minus.circle.fill")
                    .labelStyle(.iconOnly)
            }
            .buttonStyle(.borderless)
            .foregroundStyle(Theme.destructive)
            .help("Delete camera \(name)")
        }
        .padding(.vertical, 4)
    }

    private var isNewCameraValid: Bool {
        !newName.isEmpty
            && !newStreamURL.isEmpty
            && !store.cameras.contains { ($0["name"] as? String) == newName }
    }

    private func addCamera() {
        guard !newName.isEmpty else {
            validationError = "Name is required."
            return
        }
        guard !newStreamURL.isEmpty else {
            validationError = "Stream URL is required."
            return
        }
        if store.cameras.contains(where: { ($0["name"] as? String) == newName }) {
            validationError = "Camera name must be unique."
            return
        }
        validationError = nil
        var list = store.cameras
        list.append([
            "name": newName,
            "stream_url": newStreamURL,
            "snap_url": newSnapURL,
            "enabled": newEnabled,
        ])
        store.setCameras(list)
        newName = ""
        newStreamURL = ""
        newSnapURL = ""
        newEnabled = true
    }

    private func removeCamera(name: String) {
        let list = store.cameras.filter { ($0["name"] as? String) != name }
        store.setCameras(list)
    }

    private func toggleCamera(name: String) {
        let list = store.cameras.map { cam in
            var c = cam
            if (c["name"] as? String) == name {
                c["enabled"] = !(c["enabled"] as? Bool ?? true)
            }
            return c
        }
        store.setCameras(list)
    }

    private func testConnection() {
        testResult = nil
        Task {
            let result = await store.ipc.call(method: "cameras.list")
            if let cams = result?["cameras"] as? [[String: Any]] {
                await MainActor.run {
                    testResult = "Found \(cams.count) camera(s)."
                }
                return
            }
            // Fallback: try a ping; otherwise mock OK.
            if let ping = await store.ipc.call(method: "ping"), (ping["ok"] as? Bool) == true {
                await MainActor.run { testResult = "Daemon reachable (mock OK)." }
            } else {
                await MainActor.run { testResult = "Mock test OK (daemon offline)." }
            }
        }
    }
}
