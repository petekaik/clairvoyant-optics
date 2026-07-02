import SwiftUI

struct NotificationsTab: View {
    @EnvironmentObject var store: ConfigStore
    let sounds = ["default", "alarm", "chime", "none"]

    var body: some View {
        Form {
            Section(header: Text("General").font(.headline).foregroundStyle(.primary)) {
                Toggle("Enable notifications", isOn: bindingBool(for: "notifications_enabled", section: "notifications", key: "enabled"))
                Toggle("Notify on family detected", isOn: bindingBool(for: "notify_on_family", section: "notifications", key: "notify_on_family"))
                Toggle("Notify on unknown person", isOn: bindingBool(for: "notify_on_unknown", section: "notifications", key: "notify_on_unknown"))
            }

            Section(header: Text("Sounds").font(.headline).foregroundStyle(.primary)) {
                Picker("Family sound:", selection: bindingString(for: "notification_sound_family", section: "notifications", key: "sound_family")) {
                    ForEach(sounds, id: \.self) { Text($0) }
                }
                Picker("Alert sound:", selection: bindingString(for: "notification_sound_alert", section: "notifications", key: "sound_alert")) {
                    ForEach(sounds, id: \.self) { Text($0) }
                }
            }

            Section(header: Text("Do Not Disturb").font(.headline).foregroundStyle(.primary)) {
                HStack {
                    Text("Start:")
                    TextField("HH:MM", text: bindingString(for: "notification_dnd_start", section: "notifications", key: "dnd_start"))
                        .textFieldStyle(.roundedBorder)
                    Text("End:")
                    TextField("HH:MM", text: bindingString(for: "notification_dnd_end", section: "notifications", key: "dnd_end"))
                        .textFieldStyle(.roundedBorder)
                }
            }
        }
        .padding()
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
            set: { store.set(section: section, key: key, value: $0) }
        )
    }
}
