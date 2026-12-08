import SwiftUI

/// The top bar: the logo and name, then the heart rate and who it is.
struct TopBar: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HStack(spacing: 13) {
            HStack(spacing: 9) {
                Logo()
                Text("reps").font(.ember(1.15, 700)).foregroundStyle(Color.text)
            }
            Spacer()
            // Tap to see the heart rate from AirPods now, workout or not; tap again to stop.
            Button { Task { await model.checkHeart() } } label: {
                HStack(spacing: 4) {
                    Beating(bpm: model.heart.bpm, side: 16)
                        .symbolEffect(.pulse, isActive: model.heart.running && model.heart.bpm == nil)
                    Text(model.heart.bpm.map(String.init) ?? (model.heart.running ? "…" : "–"))
                        .font(.emberBody(700).monospacedDigit())
                        .rolling(model.heart.bpm.map(String.init) ?? "")
                }
                .foregroundStyle(model.heart.bpm != nil ? Color.flatout
                                 : model.heart.running ? Color.flatout.opacity(0.6)
                                 : Color.muted.opacity(0.62))
                .frame(minWidth: 52, minHeight: 44, alignment: .trailing)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(model.heart.running ? "Stop heart rate" : "Show heart rate")
            Text(model.me?.person ?? "").font(.ember(0.85)).foregroundStyle(Color.muted)
        }
        .padding(.horizontal, Measure.edge)
        .frame(maxWidth: Measure.column)
        .frame(maxWidth: .infinity, minHeight: 52, maxHeight: 52)
        .background(Color.surface)
        .overlay(alignment: .bottom) { Color.border.frame(height: 1) }
    }
}

enum Tab: String, CaseIterable, Identifiable {
    case today, week, history, me

    var id: String { rawValue }
    var label: String { rawValue == "me" ? "Settings" : rawValue.capitalized }
}

/// The tabs at the foot: the chosen one in the accent, a bar above.
struct TabBar: View {
    let chosen: Tab
    let choose: (Tab) -> Void

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Tab.allCases) { tab in
                Button { choose(tab) } label: {
                    VStack(spacing: 2) {
                        Glyph(tab.rawValue)
                        Text(tab.label).font(.ember(0.8, 600))
                    }
                    .frame(maxWidth: .infinity, minHeight: 56)
                    .foregroundStyle(tab == chosen ? Color.accent : Color.muted)
                    .overlay(alignment: .top) {
                        (tab == chosen ? Color.accent : Color.clear).frame(height: 3)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .frame(maxWidth: Measure.column)
        .frame(maxWidth: .infinity)
        .background(Color.surface.ignoresSafeArea(edges: .bottom))
        .overlay(alignment: .top) { Color.border.frame(height: 1) }
    }
}
