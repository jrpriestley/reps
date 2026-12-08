import SwiftUI

/// A page's head: a back arrow, the title and a line under it.
struct Head: View {
    let title: String
    var sub = ""
    var back: (() -> Void)?

    var body: some View {
        HStack(spacing: 10) {
            if let back {
                Button(action: back) {
                    Glyph("back", size: 25.6).foregroundStyle(Color.text)
                        .frame(width: 44, height: 48)
                }
                .buttonStyle(.plain)
                .padding(.leading, -10)
                .accessibilityLabel("Back")
            }
            VStack(alignment: .leading, spacing: 1) {
                Text(title).font(.emberDisplay(1.55)).foregroundStyle(Color.text).lineLimit(1)
                if !sub.isEmpty {
                    Text(sub).font(.ember(0.85)).foregroundStyle(Color.muted).lineLimit(1)
                }
            }
            Spacer()
        }
        .frame(minHeight: 48)
    }
}

/// A group's heading inside a card: small, spaced capitals, muted.
struct GroupTitle: View {
    let words: String

    var body: some View {
        Text(words.uppercased()).font(.ember(0.75, 700)).tracking(1)
            .foregroundStyle(Color.muted)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.bottom, 4)
    }
}

/// A tick box or a radio button with its words.
struct CheckRow: View {
    let words: String
    var about = ""
    let on: Bool
    var round = false
    var disabled = false
    let toggle: () -> Void

    var body: some View {
        Button(action: toggle) {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                // The mark's middle on the first line's middle, a note under it or not.
                mark.alignmentGuide(.firstTextBaseline) { $0[VerticalAlignment.center] + 5 }
                VStack(alignment: .leading, spacing: 2) {
                    Text(words).font(.ember(1)).foregroundStyle(Color.text)
                    if !about.isEmpty {
                        Text(about).font(.ember(0.85)).foregroundStyle(Color.muted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                Spacer(minLength: 0)
            }
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(disabled)
        .opacity(disabled ? 0.5 : 1)
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    @ViewBuilder private var mark: some View {
        if round {
            Circle().strokeBorder(on ? Color.accent : Color.border, lineWidth: 2)
                .overlay(Circle().fill(Color.accent).padding(5).opacity(on ? 1 : 0))
                .frame(width: 24, height: 24)
        } else {
            RoundedRectangle(cornerRadius: 5)
                .fill(on ? Color.accent : Color.surface)
                .overlay(RoundedRectangle(cornerRadius: 5)
                    .strokeBorder(on ? Color.accent : Color.border, lineWidth: 2))
                .overlay(Glyph("check", size: 16).foregroundStyle(Color.onAccent)
                    .opacity(on ? 1 : 0))
                .frame(width: 24, height: 24)
        }
    }
}

/// A labelled choice: the words, then a box with the choice and a chevron.
struct SelectRow<Key: Hashable>: View {
    let label: String
    let choices: [(Key, String)]
    @Binding var chosen: Key

    var body: some View {
        HStack(spacing: 12) {
            Text(label).font(.ember(1)).foregroundStyle(Color.text)
                .frame(maxWidth: 120, alignment: .leading)
            Menu {
                ForEach(choices, id: \.0) { key, words in
                    Button(words) { chosen = key }
                }
            } label: {
                HStack {
                    Text(choices.first { $0.0 == chosen }?.1 ?? "").font(.ember(1))
                        .foregroundStyle(Color.text).lineLimit(1)
                    Spacer(minLength: 6)
                    Image(systemName: "chevron.up.chevron.down").font(.system(size: 12))
                        .foregroundStyle(Color.muted)
                }
                .padding(.horizontal, 13)
                .frame(height: Measure.touch)
                .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.control))
                .overlay(RoundedRectangle(cornerRadius: Measure.control)
                    .strokeBorder(Color.border))
            }
        }
        .padding(.vertical, 3)
    }
}

/// A labelled number: kg, bpm.
struct NumberRow: View {
    let label: String
    let hint: String
    @Binding var text: String

    var body: some View {
        HStack(spacing: 12) {
            Text(label).font(.ember(1)).foregroundStyle(Color.text)
                .frame(maxWidth: 160, alignment: .leading)
            TextField(hint, text: $text)
                .keyboardType(.decimalPad)
                .font(.ember(1))
                .boxed()
        }
        .padding(.vertical, 3)
    }
}

/// A muted note under a group.
struct Note: View {
    let words: String

    var body: some View {
        Text(words).font(.ember(0.85)).foregroundStyle(Color.muted)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// A row in a card that opens something: chip, name, a line under, and the chevron.
struct LinkRow: View {
    let name: String
    var under = ""
    var icon = ""
    var tone = ""
    var chevron = true
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(spacing: 13) {
                if !icon.isEmpty {
                    if tone.isEmpty {
                        RoundedRectangle(cornerRadius: 12).fill(Color.muted.opacity(0.15))
                            .overlay(Glyph(icon).foregroundStyle(Color.muted))
                            .frame(width: 37.6, height: 37.6)
                    } else {
                        Chip(icon: icon, tone: tone)
                    }
                }
                VStack(alignment: .leading, spacing: 1) {
                    Text(name).font(.emberBody(700)).foregroundStyle(Color.text)
                    if !under.isEmpty {
                        Text(under).font(.ember(0.83)).foregroundStyle(Color.muted).lineLimit(1)
                    }
                }
                Spacer(minLength: 8)
                if chevron {
                    Glyph("go").foregroundStyle(Color.muted)
                }
            }
            .padding(.horizontal, 14).padding(.vertical, 7)
            .frame(minHeight: 58)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

/// Rows in a card, divided by hairlines.
struct RowsPanel<Inside: View>: View {
    @ViewBuilder let inside: Inside

    var body: some View {
        Panel {
            VStack(spacing: 0) {
                Group(subviews: inside) { rows in
                    ForEach(Array(rows.enumerated()), id: \.offset) { place, row in
                        if place > 0 {
                            Color.border.frame(height: 1)
                        }
                        row
                    }
                }
            }
        }
    }
}

/// Claude writing a workout, which takes a while: a short strip that sweeps to and fro along a
/// button's bottom edge, as the countdowns' strips sit, so the button's words stay readable.
struct Working: ViewModifier {
    let on: Bool
    var tint: Color = .onAccent
    var corner: CGFloat = Measure.control

    func body(content: Content) -> some View {
        content.overlay(alignment: .bottom) {
            if on {
                Sweep(tint: tint)
                    .clipShape(RoundedRectangle(cornerRadius: corner))
                    .allowsHitTesting(false)
            }
        }
    }
}

/// The strip itself: new each time work starts, so it always begins its sweep from the left.
private struct Sweep: View {
    let tint: Color
    @State private var across = false

    var body: some View {
        GeometryReader { box in
            Capsule().fill(tint.opacity(0.85))
                .frame(width: box.size.width * 0.3, height: Measure.countdown)
                .offset(x: across ? box.size.width * 0.7 : 0)
                .frame(maxHeight: .infinity, alignment: .bottom)
        }
        .onAppear {
            withAnimation(.easeInOut(duration: 0.9).repeatForever(autoreverses: true)) {
                across = true
            }
        }
    }
}

extension View {
    func working(_ on: Bool, tint: Color = .onAccent, corner: CGFloat = Measure.control)
        -> some View {
        modifier(Working(on: on, tint: tint, corner: corner))
    }
}

/// A number that rolls to its next value digit by digit, as on a wheel: a countdown rolls down,
/// all else up. A change of width (15:00 to 0:45) comes at once: rolling while the text narrows
/// would carry the old digits past the panel's edge. At once too where less motion is asked for.
struct Rolling: ViewModifier {
    let value: String
    var down = false
    var on = true
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var width = 0  // characters last shown

    func body(content: Content) -> some View {
        let rolls = on && !still && value.count == width
        content
            .contentTransition(rolls ? .numericText(countsDown: down) : .identity)
            .animation(rolls ? .snappy(duration: 0.35) : nil, value: value)
            .onAppear { width = value.count }
            .onChange(of: value) { _, now in width = now.count }
    }
}

extension View {
    /// Off, it changes at once: a small time rolling all the while is only a flicker.
    func rolling(_ value: String, down: Bool = false, on: Bool = true) -> some View {
        modifier(Rolling(value: value, down: down, on: on))
    }
}

/// A page appears whole: hidden while what it shows loads, then in at once, so nothing fills
/// in piece by piece. Loading that runs past a second shows the page as it stands (its
/// spinner), rather than leave the screen blank.
struct Whole: ViewModifier {
    let ready: Bool
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var late = false

    func body(content: Content) -> some View {
        let shown = ready || late
        content
            .opacity(shown ? 1 : 0)
            .allowsHitTesting(shown)
            .animation(still ? nil : .easeOut(duration: 0.15), value: shown)
            .task {
                try? await Task.sleep(for: .seconds(1))
                late = true
            }
    }
}

extension View {
    func whole(_ ready: Bool) -> some View { modifier(Whole(ready: ready)) }
}

/// A text box with a small button to its right: "+" to add what's typed, a tick to save a
/// change. The words in the box say plainly what goes there ("New mix", "Mix name").
struct InputRow: View {
    let prompt: String
    @Binding var text: String
    var symbol = "plus"  // a Glyph: plus, or check
    var link = false  // a web address: no capitals, no corrections
    var disabled = false
    var clears = false  // an empty box may be kept too: it clears what was there
    let action: () -> Void

    var body: some View {
        HStack(spacing: 8) {
            TextField(prompt, text: $text)
                .textInputAutocapitalization(link ? .never : .sentences)
                .autocorrectionDisabled(link)
                .submitLabel(.done)
                .onSubmit { if !blocked { action() } }
                .font(.ember(1))
                .boxed()
            Button(action: action) {
                // Nothing to add yet: outlined and muted, still plainly a "+".
                Glyph(symbol, size: 20)
                    .frame(width: Measure.touch, height: Measure.touch)
                    .foregroundStyle(blocked ? Color.muted : Color.onAccent)
                    .background(blocked ? Color.surface : Color.accent,
                                in: RoundedRectangle(cornerRadius: Measure.control))
                    .overlay(RoundedRectangle(cornerRadius: Measure.control)
                        .strokeBorder(blocked ? Color.border : .clear))
            }
            .buttonStyle(.plain)
            .disabled(blocked)
            .accessibilityLabel(symbol == "plus" ? "Add" : "Save")
        }
    }

    private var blocked: Bool {
        disabled || (!clears && text.trimmingCharacters(in: .whitespaces).isEmpty)
    }
}

extension View {
    /// A text box's look, one for every field: the surface, rounded, a thin border.
    func boxed(height: CGFloat = Measure.touch) -> some View {
        padding(.horizontal, 13)
            .frame(height: height)
            .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.control))
            .overlay(RoundedRectangle(cornerRadius: Measure.control).strokeBorder(Color.border))
    }
}
