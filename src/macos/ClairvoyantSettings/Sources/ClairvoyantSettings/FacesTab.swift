import SwiftUI
import UniformTypeIdentifiers
import AppKit

/// Faces tab — manage enrolled family members and add new sample images.
///
/// Communicates with the daemon over IPC (Unix domain socket) to:
///   - List enrolled faces (`faces.list`)
///   - Add sample images for a person (`faces.enroll_image`)
///   - Delete enrolled persons (`faces.delete`)
struct FacesTab: View {
    @EnvironmentObject var store: ConfigStore
    @State private var faces: [FaceEntry] = []
    @State private var isLoading = false
    @State private var statusMessage: String = ""
    @State private var statusIsError = false

    // Enrollment form state
    @State private var newPersonName: String = ""
    @State private var pendingImage: NSImage? = nil
    @State private var pendingImagePath: String = ""
    @State private var isEnrolling = false

    var body: some View {
        HSplitView {
            // Left: list of enrolled persons
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text("Enrolled Persons")
                        .font(.headline)
                        .accessibilityIdentifier("faces_header")
                    Spacer()
                    Button {
                        Task { await refreshFaces() }
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .accessibilityLabel("Refresh enrolled persons list")
                    .accessibilityIdentifier("faces_refresh")
                }
                .padding(.bottom, 4)

                if isLoading {
                    HStack {
                        ProgressView()
                            .controlSize(.small)
                        Text("Loading…")
                            .foregroundStyle(.secondary)
                    }
                } else if faces.isEmpty {
                    VStack(spacing: 12) {
                        Image(systemName: "person.crop.circle.badge.questionmark")
                            .font(.system(size: 48))
                            .foregroundStyle(.secondary)
                        Text("No enrolled persons")
                            .font(.title3)
                            .foregroundStyle(.secondary)
                        Text("Use the form on the right to add family members.")
                            .font(.caption)
                            .foregroundStyle(.tertiary)
                            .multilineTextAlignment(.center)
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .accessibilityElement(children: .combine)
                    .accessibilityIdentifier("faces_empty_state")
                } else {
                    List {
                        ForEach(faces, id: \.name) { face in
                            HStack {
                                Image(systemName: "person.crop.circle.fill")
                                    .foregroundStyle(.tint)
                                VStack(alignment: .leading) {
                                    Text(face.name)
                                        .fontWeight(.medium)
                                    Text("\(face.samples) sample\(face.samples == 1 ? "" : "s")")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                                Spacer()
                                Button {
                                    Task { await deleteFace(name: face.name) }
                                } label: {
                                    Image(systemName: "trash")
                                        .foregroundStyle(.red)
                                }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Delete \(face.name)")
                                .accessibilityIdentifier("face_delete_\(face.name)")
                            }
                            .accessibilityElement(children: .combine)
                            .accessibilityIdentifier("face_row_\(face.name)")
                        }
                    }
                    .listStyle(.bordered)
                }

                if !statusMessage.isEmpty {
                    HStack {
                        Image(systemName: statusIsError ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                            .foregroundStyle(statusIsError ? .red : .green)
                        Text(statusMessage)
                            .font(.caption)
                            .lineLimit(2)
                    }
                    .padding(.top, 4)
                    .accessibilityElement(children: .combine)
                    .accessibilityIdentifier("faces_status")
                }
            }
            .frame(minWidth: 280, idealWidth: 320, maxWidth: 420)
            .padding()

            // Right: enrollment form
            VStack(alignment: .leading, spacing: 16) {
                Text("Add Sample Image")
                    .font(.headline)
                    .accessibilityIdentifier("enroll_header")

                Text("Add a clear, well-lit photo of a family member. The daemon will detect the face and add it to the recognition gallery. Add 3-5 samples per person for best accuracy.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

                Divider()

                VStack(alignment: .leading, spacing: 4) {
                    Text("Name:")
                        .fontWeight(.medium)
                    TextField("e.g. John Doe", text: $newPersonName)
                        .textFieldStyle(.roundedBorder)
                        .accessibilityLabel("Person name")
                        .accessibilityHint("Enter the family member's name")
                        .accessibilityIdentifier("enroll_name_field")
                }

                VStack(alignment: .leading, spacing: 4) {
                    Text("Sample image:")
                        .fontWeight(.medium)
                    HStack {
                        if let img = pendingImage {
                            Image(nsImage: img)
                                .resizable()
                                .scaledToFit()
                                .frame(maxWidth: 240, maxHeight: 180)
                                .border(Color.secondary.opacity(0.3))
                                .accessibilityLabel("Selected sample image preview")
                                .accessibilityIdentifier("enroll_preview")
                        } else {
                            RoundedRectangle(cornerRadius: 6)
                                .strokeBorder(style: StrokeStyle(lineWidth: 1, dash: [4]))
                                .frame(maxWidth: 240, maxHeight: 180)
                                .foregroundStyle(.tertiary)
                                .overlay(
                                    VStack {
                                        Image(systemName: "photo.badge.plus")
                                            .font(.system(size: 32))
                                        Text("No image selected")
                                            .font(.caption)
                                    }
                                    .foregroundStyle(.tertiary)
                                )
                                .accessibilityElement(children: .combine)
                                .accessibilityLabel("No image selected")
                                .accessibilityIdentifier("enroll_empty_preview")
                        }
                        VStack(spacing: 8) {
                            Button("Choose Image…") {
                                pickImage()
                            }
                            .accessibilityLabel("Choose a sample image from disk")
                            .accessibilityHint("Opens a file picker to select a JPEG or PNG image")
                            .accessibilityIdentifier("enroll_choose_button")
                            if pendingImage != nil {
                                Button("Clear") {
                                    pendingImage = nil
                                    pendingImagePath = ""
                                }
                                .accessibilityLabel("Clear selected image")
                                .accessibilityIdentifier("enroll_clear_button")
                            }
                        }
                    }
                }

                HStack {
                    Spacer()
                    Button("Add to Gallery") {
                        Task { await enrollCurrentImage() }
                    }
                    .disabled(newPersonName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                              || pendingImage == nil
                              || isEnrolling)
                    .keyboardShortcut(.return, modifiers: .command)
                    .accessibilityLabel("Add sample image to gallery")
                    .accessibilityHint("Sends the image and name to the daemon for face recognition enrollment")
                    .accessibilityIdentifier("enroll_submit_button")

                    if isEnrolling {
                        ProgressView()
                            .controlSize(.small)
                    }
                }

                Spacer()

                VStack(alignment: .leading, spacing: 4) {
                    Text("Tips:")
                        .font(.caption)
                        .fontWeight(.medium)
                    Text("• Use a single, clear face per image")
                    Text("• Add 3-5 photos per person (different angles/lighting)")
                    Text("• Avoid sunglasses, heavy shadows, or face masks")
                    Text("• The first sample creates a new entry; later samples improve accuracy")
                }
                .font(.caption)
                .foregroundStyle(.secondary)
            }
            .frame(minWidth: 320)
            .padding()
        }
        .task { await refreshFaces() }
    }

    // MARK: - Data loading

    private func refreshFaces() async {
        isLoading = true
        defer { isLoading = false }
        let ipc = store.ipc
        guard let resp = await ipc.call(method: "faces.list") else {
            setStatus("Could not reach daemon", error: true)
            return
        }
        if let list = resp["faces"] as? [[String: Any]] {
            self.faces = list.map { FaceEntry(from: $0) }
            setStatus("Loaded \(self.faces.count) enrolled person(s)", error: false)
        }
    }

    private func deleteFace(name: String) async {
        let ipc = store.ipc
        _ = await ipc.call(method: "faces.delete", params: ["name": name])
        await refreshFaces()
    }

    // MARK: - Image picking

    private func pickImage() {
        let panel = NSOpenPanel()
        panel.title = "Choose a sample image"
        panel.message = "Select a clear photo of the family member"
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        if #available(macOS 11.0, *) {
            var types: [UTType] = [.image]
            types.append(.jpeg)
            types.append(.png)
            types.append(.heic)
            panel.allowedContentTypes = types
        } else {
            panel.allowedFileTypes = ["jpg", "jpeg", "png", "heic"]
        }

        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard let img = NSImage(contentsOf: url) else {
            setStatus("Could not load image", error: true)
            return
        }
        self.pendingImage = img
        self.pendingImagePath = url.path
        setStatus("Image loaded — click 'Add to Gallery'", error: false)
    }

    // MARK: - Enrollment

    private func enrollCurrentImage() async {
        let name = newPersonName.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, let img = pendingImage, !pendingImagePath.isEmpty else { return }

        isEnrolling = true
        defer { isEnrolling = false }

        // Convert to JPEG bytes via NSBitmapImageRep
        guard let tiff = img.tiffRepresentation,
              let rep = NSBitmapImageRep(data: tiff),
              let jpeg = rep.representation(using: .jpeg, properties: [:]) else {
            setStatus("Could not encode image to JPEG", error: true)
            return
        }

        let b64 = jpeg.base64EncodedString()
        let ipc = store.ipc
        guard let resp = await ipc.call(method: "faces.enroll_image",
                                         params: ["name": name, "image": b64]) else {
            setStatus("Enrollment failed (no response from daemon)", error: true)
            return
        }

        if let result = resp["result"] as? [String: Any] {
            if let ok = result["ok"] as? Bool, ok {
                let samples = result["samples"] as? Int ?? 0
                setStatus("Added sample for '\(name)' (total: \(samples))", error: false)
                newPersonName = ""
                pendingImage = nil
                pendingImagePath = ""
                await refreshFaces()
            } else if let msg = result["message"] as? String {
                setStatus(msg, error: true)
            } else {
                setStatus("Enrollment failed", error: true)
            }
        } else if let err = resp["error"] as? [String: Any],
                  let msg = err["message"] as? String {
            setStatus(msg, error: true)
        } else {
            setStatus("Unknown response from daemon", error: true)
        }
    }

    private func setStatus(_ msg: String, error: Bool) {
        self.statusMessage = msg
        self.statusIsError = error
    }
}

/// Lightweight view-model for a single enrolled face.
struct FaceEntry: Identifiable {
    let name: String
    let samples: Int
    let lastSeen: String
    let createdAt: String
    let camera: String

    var id: String { name }

    init(from dict: [String: Any]) {
        self.name = (dict["name"] as? String) ?? "(unknown)"
        self.samples = (dict["samples"] as? Int) ?? 1
        self.lastSeen = (dict["last_seen"] as? String) ?? ""
        self.createdAt = (dict["created_at"] as? String) ?? ""
        self.camera = (dict["camera"] as? String) ?? ""
    }
}
