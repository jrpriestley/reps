import SwiftUI

/// Music mixes: a playlist for each stage of a workout. Made, renamed and changed here.
nonisolated struct MixList: Decodable {
    let mixes: [MixShown]
    let usual: Int?
    let linked: Bool
    let stages: [[String]]  // [key, words]
    let most: Int
}

nonisolated struct MixShown: Decodable, Identifiable {
    let id: Int
    let name: String
    let stages: [String: [Playlist]]
}

nonisolated struct Playlist: Decodable, Hashable {
    let name: String
    let uri: String
}

nonisolated struct Playlists: Decodable {
    let playlists: [Playlist]
}

nonisolated struct MixMade: Decodable {
    let id: Int
}

nonisolated struct Named: Encodable {
    let name: String
}

nonisolated struct StageChange: Encodable {
    var add: String?
    var drop: String?
    var link: String?
}


/// The mixes: each opens its stages; a new one by name.
struct MixesView: View {
    @Environment(AppModel.self) private var model
    let back: () -> Void
    let open: (Int) -> Void
    @State private var list = Fetched<MixList>()
    @State private var name = ""
    @State private var problem: String?

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: "Music mixes", sub: "A playlist for each part", back: back)
            if let shown = list.value {
                ScrollView {
                    VStack(alignment: .leading, spacing: Measure.gap) {
                        if !shown.mixes.isEmpty {
                            RowsPanel {
                                ForEach(shown.mixes) { mix in
                                    LinkRow(name: mix.name, under: summary(mix, shown.stages),
                                            icon: "note", tone: "cooldown") { open(mix.id) }
                                }
                            }
                        }
                        Panel {
                            VStack(alignment: .leading, spacing: 8) {
                                InputRow(prompt: "New mix", text: $name) {
                                    Task { await make() }
                                }
                                if let problem {
                                    Text(problem).font(.ember(0.85)).foregroundStyle(Color.danger)
                                }
                            }
                            .padding(14)
                        }
                        Note(words: "One playlist: fill Whole session. Add stages to change it as you go.")
                    }
                }
                .scrollBounceBehavior(.basedOnSize)
            } else {
                Loading(problem: list.problem)
            }
        }
        .whole(list.done)
        .task { await list.load("/api/mixes", token: model.token) }
    }

    private func summary(_ mix: MixShown, _ stages: [[String]]) -> String {
        let filled = stages.filter { !(mix.stages[$0[0]] ?? []).isEmpty }.map { $0[1] }
        return filled.isEmpty ? "Nothing chosen yet" : filled.joined(separator: ", ")
    }

    private func make() async {
        do {
            let made: MixMade = try await API.live.post("/api/mixes", Named(name: name),
                                                        token: model.token)
            open(made.id)
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// A mix: its name, and each stage's playlists; Delete.
struct MixView: View {
    @Environment(AppModel.self) private var model
    let number: Int
    let back: () -> Void
    let stage: (String) -> Void
    @State private var list = Fetched<MixList>()
    @State private var name = ""
    @State private var deleting = false

    var body: some View {
        let mix = list.value?.mixes.first { $0.id == number }
        VStack(alignment: .leading, spacing: Measure.gap) {
            HStack {
                Head(title: mix?.name ?? "Mix", sub: "Saved", back: back)
                Button("Delete") { deleting = true }.font(.emberBody(600))
                    .foregroundStyle(Color.danger)
            }
            if let mix, let stages = list.value?.stages {
                ScrollView {
                    VStack(alignment: .leading, spacing: Measure.gap) {
                        RowsPanel {
                            ForEach(stages, id: \.self) { pair in
                                let chosen = mix.stages[pair[0]] ?? []
                                LinkRow(name: pair[1], under: detail(pair[0], chosen, mix),
                                        icon: icon(pair[0]), tone: pair[0]) { stage(pair[0]) }
                                    .opacity(chosen.isEmpty ? 0.6 : 1)
                            }
                        }
                        Panel {
                            InputRow(prompt: "Mix name", text: $name, symbol: "check",
                                     disabled: name == mix.name) {
                                Task {
                                    let _: MixShown? = try? await API.live.post(
                                        "/api/mixes/\(number)", Named(name: name), token: model.token)
                                    await list.load("/api/mixes", token: model.token)
                                }
                            }
                            .padding(14)
                        }
                    }
                }
                .scrollBounceBehavior(.basedOnSize)
            } else {
                Loading(problem: list.problem)
            }
        }
        .whole(list.done)
        .task {
            await list.load("/api/mixes", token: model.token)
            name = list.value?.mixes.first { $0.id == number }?.name ?? ""
        }
        .confirmationDialog("Delete this mix?", isPresented: $deleting, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                Task {
                    let _: Nothing? = try? await API.live.post("/api/mixes/\(number)/delete",
                                                               Nothing(), token: model.token)
                    back()
                }
            }
        }
    }

    private func detail(_ key: String, _ chosen: [Playlist], _ mix: MixShown) -> String {
        if !chosen.isEmpty { return chosen.map(\.name).joined(separator: ", ") }
        if key == "all" { return "Choose a playlist" }
        return (mix.stages["all"] ?? []).isEmpty ? "No change" : "Same as whole session"
    }
}

/// The icon for each stage (shown.TONE_ICONS).
func icon(_ stage: String) -> String {
    ["all": "note", "warmup": "sun", "lifting": "lift", "flatout": "bolt", "steady": "wave",
     "cooldown": "leaf"][stage] ?? "note"
}

/// A stage of a mix: its playlists (up to three, taking turns), and adding one.
struct StageView: View {
    @Environment(AppModel.self) private var model
    let number: Int
    let stage: String
    let back: () -> Void
    @State private var list = Fetched<MixList>()
    @State private var own = Fetched<Playlists>()
    @State private var link = ""
    @State private var problem: String?

    var body: some View {
        let mix = list.value?.mixes.first { $0.id == number }
        let chosen = mix?.stages[stage] ?? []
        let words = list.value?.stages.first { $0[0] == stage }?[1] ?? "Stage"
        let most = list.value?.most ?? 3
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: words, sub: mix?.name ?? "", back: back)
            ScrollView {
                VStack(alignment: .leading, spacing: Measure.gap) {
                    if chosen.isEmpty {
                        Note(words: "No playlist for this stage.")
                    } else {
                        RowsPanel {
                            ForEach(chosen, id: \.uri) { each in
                                HStack(spacing: 13) {
                                    Chip(icon: icon(stage), tone: stage)
                                    Text(each.name).font(.emberBody(700)).foregroundStyle(Color.text)
                                    Spacer()
                                    Button("Take out") { Task { await change(StageChange(drop: each.uri)) } }
                                        .font(.ember(0.9, 700)).foregroundStyle(Color.accent)
                                }
                                .padding(.horizontal, 14).frame(minHeight: 58)
                            }
                        }
                    }
                    Note(words: chosen.count > 1 ? "Several take turns, one workout each."
                         : "Add up to \(most).")
                    if let problem {
                        Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
                    }
                    if chosen.count < most {
                        GroupTitle(words: "Your playlists").padding(.leading, 6)
                        if let found = own.value?.playlists, !found.isEmpty {
                            RowsPanel {
                                ForEach(found.filter { !chosen.contains($0) }, id: \.uri) { each in
                                    Button { Task { await change(StageChange(add: each.uri)) } } label: {
                                        HStack(spacing: 13) {
                                            Chip(icon: "note", tone: stage)
                                            Text(each.name).font(.emberBody(600))
                                                .foregroundStyle(Color.text).lineLimit(1)
                                            Spacer()
                                            Glyph("plus").foregroundStyle(Color.accent)
                                        }
                                        .padding(.horizontal, 14).frame(minHeight: 54)
                                        .contentShape(Rectangle())
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        } else {
                            Note(words: own.value == nil ? "Asking Spotify…"
                                 : "None found: link Spotify in Settings, Music.")
                        }
                        InputRow(prompt: "Spotify playlist link", text: $link, link: true) {
                            Task { await change(StageChange(link: link)) }
                        }
                    }
                }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .whole(list.done && own.done)
        .task {
            async let mixes: () = list.load("/api/mixes", token: model.token)
            async let playlists: () = own.load("/api/playlists", token: model.token)
            _ = await (mixes, playlists)
        }
    }

    private func change(_ asked: StageChange) async {
        do {
            let _: MixShown = try await API.live.post("/api/mixes/\(number)/\(stage)", asked,
                                                      token: model.token)
            problem = nil
            link = ""
        } catch {
            problem = error.localizedDescription
        }
        await list.load("/api/mixes", token: model.token)
    }
}
