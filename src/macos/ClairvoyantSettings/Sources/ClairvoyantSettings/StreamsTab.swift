import SwiftUI

struct StreamsTab: View {
    @EnvironmentObject var store: ConfigStore
    @State private var newName = ""
    @State private var newStreamURL = ""
    @State private var newSnapURL = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Cameras")
                .font(.title)
                .foregroundStyle(.primary)

            ForEach(store.cameras.indices, id: \.self) { idx in
                let camera = store.cameras[idx]
                HStack {
                    VStack(alignment: .leading) {
                        Text(camera["name"] as? String ?? "")
                            .font(.headline)
                            .foregroundStyle(.primary)
                        Text(camera["stream_url"] as? String ?? "")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Toggle("Enabled", isOn: Binding(
                        get: { camera["enabled"] as? Bool ?? true },
                        set: { _ in toggle(camera: camera) }
                    ))
                    Button(role: .destructive) { remove(camera: camera) } label: {
                        Image(systemName: "minus.circle.fill")
                    }
                    .buttonStyle(.borderless)
                    .foregroundStyle(Theme.destructive)
                }
            }

            GroupBox(label: Text("Add Camera").font(.headline)) {
                HStack(spacing: 12) {
                    TextField("Name", text: $newName)
                        .textFieldStyle(.roundedBorder)
                    TextField("Stream URL", text: $newStreamURL)
                        .textFieldStyle(.roundedBorder)
                    TextField("Snap URL", text: $newSnapURL)
                        .textFieldStyle(.roundedBorder)
                    Button("Add") { addCamera() }
                        .buttonStyle(.borderedProminent)
                }
                .padding(8)
            }

            Spacer()
        }
        .padding()
    }

    private func addCamera() {
        guard !newName.isEmpty else { return }
        var list = store.cameras
        list.append([
            "name": newName,
            "stream_url": newStreamURL,
            "snap_url": newSnapURL,
            "enabled": true,
        ])
        store.setCameras(list)
        newName = ""; newStreamURL = ""; newSnapURL = ""
    }

    private func remove(camera: [String: Any]) {
        let list = store.cameras.filter { ($0["name"] as? String) != (camera["name"] as? String) }
        store.setCameras(list)
    }

    private func toggle(camera: [String: Any]) {
        let list = store.cameras.map { cam in
            var c = cam
            if (c["name"] as? String) == (camera["name"] as? String) {
                c["enabled"] = !(c["enabled"] as? Bool ?? true)
            }
            return c
        }
        store.setCameras(list)
    }
}
