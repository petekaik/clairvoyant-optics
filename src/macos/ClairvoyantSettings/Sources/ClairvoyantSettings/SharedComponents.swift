import SwiftUI

struct SectionHeader: View {
    let title: String
    var body: some View {
        Text(title)
            .font(.headline)
            .foregroundStyle(.primary)
    }
}

struct ToggleRow: View {
    let title: String
    @Binding var isOn: Bool
    var body: some View {
        Toggle(title, isOn: $isOn)
    }
}

struct FieldRow: View {
    let label: String
    @Binding var text: String
    var prompt: String = ""
    var isValid: Bool = true
    var body: some View {
        HStack {
            Text(label)
                .frame(width: 80, alignment: .trailing)
            TextField(prompt, text: $text)
                .textFieldStyle(.roundedBorder)
                .overlay(
                    RoundedRectangle(cornerRadius: 4)
                        .stroke(isValid ? Color.clear : Theme.destructive, lineWidth: 1)
                )
        }
    }
}
