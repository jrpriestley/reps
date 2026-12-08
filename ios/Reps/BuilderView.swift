import SwiftUI

/// The builder: a saved workout as blocks in order, made or changed by hand. A block is
/// tapped to set it, held to move it, swiped to take it out. Its length is homehub's.
struct BuilderView: View {
    @Environment(AppModel.self) private var model
    let number: Int?  // nil: a new one
    var forToday = false  // saved, and picked for today
    let back: () -> Void
    let done: () -> Void
    @State private var built = Fetched<BuilderData>()
    @State private var blocks: [Block] = []
    @State private var name = ""
    @State private var minutes = 0
    @State private var editing: UUID?
    @State private var adding = false
    @State private var naming = false
    @State private var called = ""
    @State private var renamed = ""
    @State private var saving = false
    @State private var problem: String?

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: name.isEmpty ? "New workout" : name,
                 sub: blocks.isEmpty ? "Add the first block" : "About \(minutes) min", back: back)
            if let problem {
                Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
            }
            if number != nil, built.value != nil {
                InputRow(prompt: "Workout name", text: $renamed, symbol: "check",
                         disabled: renamed.trimmingCharacters(in: .whitespaces) == name) {
                    Task { await rename() }
                }
            }
            if let shown = built.value {
                if blocks.isEmpty {
                    Panel {
                        Note(words: "Add exercises and machines in the order you'll do them. "
                             + "Hold one to move it; swipe it to take it out.")
                            .padding(14)
                    }
                    Spacer(minLength: 0)
                } else {
                    list
                }
                HStack(spacing: 10) {
                    Button { adding = true } label: {
                        HStack(spacing: 8) { Glyph("plus", size: 20); Text("Add") }
                    }
                    .buttonStyle(RepsButton(big: true))
                    .disabled(blocks.count >= shown.offered.most)
                    Button(saving ? "Saving…" : "Save") {
                        called = name
                        naming = true
                    }
                    .buttonStyle(RepsButton(primary: true, big: true))
                    .disabled(blocks.isEmpty || saving)
                }
            } else {
                Loading(problem: built.problem)
            }
        }
        .whole(built.done)
        .task {
            await built.load("/api/builder/\(number.map(String.init) ?? "new")", token: model.token)
            if let shown = built.value {
                blocks = shown.blocks
                name = shown.name
                renamed = shown.name
                minutes = shown.minutes
            }
            #if DEBUG  // screenshots: -builderEdit opens the first machine, -builderSteps the
            // first steps (-builderStep its first step too), -builderAdd the list
            let given = ProcessInfo.processInfo.arguments
            if given.contains("-builderEdit") { editing = blocks.first { $0.kind == "machine" }?.id }
            if given.contains("-builderSteps") || given.contains("-builderStep") {
                editing = blocks.first { $0.kind == "steps" }?.id
            }
            if given.contains("-builderAdd") { adding = true }
            #endif
        }
        // Its length, asked again a moment after the blocks stop changing.
        .task(id: blocks) {
            guard built.value != nil, !blocks.isEmpty else { return }
            try? await Task.sleep(for: .milliseconds(300))
            guard !Task.isCancelled else { return }
            await size()
        }
        .sheet(isPresented: Binding(get: { editing != nil }, set: { if !$0 { editing = nil } })) {
            if let place = blocks.firstIndex(where: { $0.id == editing }),
               let offered = built.value?.offered {
                BlockSheet(block: $blocks[place], offered: offered)
            }
        }
        .sheet(isPresented: $adding) {
            if let offered = built.value?.offered {
                AddBlockSheet(offered: offered) { blocks.append($0) }
            }
        }
        .alert("Save as", isPresented: $naming) {
            TextField("Workout name", text: $called)
            Button("Save") { Task { await save() } }
            Button("Cancel", role: .cancel) {}
        }
    }

    private var list: some View {
        List {
            ForEach(blocks) { block in
                Button {
                    if block.kind != "kept" { editing = block.id }
                } label: {
                    BlockRow(block: block, offered: built.value?.offered)
                }
                .buttonStyle(.plain)
                .listRowBackground(Color.surface)
                .listRowSeparatorTint(Color.border)
                .listRowInsets(EdgeInsets(top: 0, leading: 14, bottom: 0, trailing: 10))
            }
            .onMove { blocks.move(fromOffsets: $0, toOffset: $1) }
            .onDelete { blocks.remove(atOffsets: $0) }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .scrollBounceBehavior(.basedOnSize)
        .background(Color.surface)
        .clipShape(RoundedRectangle(cornerRadius: Measure.radius))
        .overlay(RoundedRectangle(cornerRadius: Measure.radius).strokeBorder(Color.border))
    }

    private var demo: Bool { ProcessInfo.processInfo.arguments.contains("-demo") }

    private func size() async {
        guard !demo else { return }
        let sized: Sized? = try? await API.live.post(
            "/api/builder/minutes", Built(id: number, name: "", blocks: blocks, today: false),
            token: model.token)
        if let sized { minutes = sized.minutes }
    }

    /// Renamed at once on homehub, leaving the blocks as they are until Save.
    private func rename() async {
        let wanted = renamed.trimmingCharacters(in: .whitespaces)
        guard let number, !wanted.isEmpty else { return }
        guard !demo else { return name = wanted }
        do {
            let made: Renamed = try await API.live.post(
                "/api/saved/\(number)/rename", Named(name: wanted), token: model.token)
            name = made.name
            renamed = made.name
            problem = nil
            await model.loadChange()
        } catch {
            problem = error.localizedDescription
        }
    }

    private func save() async {
        let called = called.trimmingCharacters(in: .whitespaces)
        guard !called.isEmpty else {
            problem = "Give it a name."
            return
        }
        guard !demo else { return done() }
        saving = true
        defer { saving = false }
        do {
            let _: Nothing = try await API.live.post(
                "/api/builder/save",
                Built(id: number, name: called, blocks: blocks, today: forToday),
                token: model.token)
            await model.refresh()
            await model.loadChange()
            done()
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// A block in the list: what it is and how much of it.
private struct BlockRow: View {
    let block: Block
    let offered: Offered?

    var body: some View {
        HStack(spacing: 13) {
            Chip(icon: block.icon, tone: block.tone)
            VStack(alignment: .leading, spacing: 1) {
                Text(block.name).font(.emberBody(700)).foregroundStyle(Color.text).lineLimit(1)
                Text(block.said(offered)).font(.ember(0.83)).foregroundStyle(Color.muted)
                    .lineLimit(1)
            }
            Spacer()
            if block.kind != "kept" {
                Glyph("go").foregroundStyle(Color.muted)
            }
        }
        .frame(minHeight: 58)
        .contentShape(Rectangle())
    }
}

/// A block's settings: an exercise's sets and reps, a machine's minutes, style and level, or
/// its steps.
private struct BlockSheet: View {
    @Binding var block: Block
    let offered: Offered
    @Environment(\.dismiss) private var dismiss
    @State private var stepping: UUID?

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            HStack(spacing: 13) {
                Chip(icon: block.icon, tone: block.tone)
                Text(block.name).font(.emberDisplay(1.3)).foregroundStyle(Color.text)
                Spacer()
                Button("Done") { dismiss() }.font(.emberBody(700)).foregroundStyle(Color.accent)
            }
            Panel {
                VStack(spacing: 4) {
                    if block.kind == "steps" {
                        SelectRow(label: "Style", choices: styles, chosen: style)
                    } else if block.kind == "machine" {
                        SelectRow(label: "Minutes",
                                  choices: Set(offered.minutes + [block.minutes ?? 15]).sorted()
                                      .map { ($0, "\($0) min") },
                                  chosen: field(\.minutes, 15))
                        SelectRow(label: "Style", choices: styles, chosen: style)
                        if block.levelled == true {
                            SelectRow(label: "Level",
                                      choices: [(0, "As last time")] + offered.levels.enumerated()
                                          .map { ($0.offset + 1, $0.element) },
                                      chosen: field(\.level, 0))
                        }
                    } else {
                        SelectRow(label: "Sets", choices: offered.sets.map { ($0, "\($0) sets") },
                                  chosen: field(\.sets, 3))
                        SelectRow(label: "Reps", choices: [(0, "The workout's")]
                                      + offered.reps.map { ($0, "\($0) reps") },
                                  chosen: field(\.reps, 0))
                    }
                }
                .padding(14)
            }
            if block.kind == "steps", let given = offered.steps {
                StepsList(block: $block, offered: offered, given: given, stepping: $stepping)
            } else {
                Spacer(minLength: 0)
            }
        }
        .padding(Measure.edge)
        .background(Color.page)
        .presentationDetents(block.kind == "steps" ? [.large] : [.medium])
        #if DEBUG
        .task {
            if ProcessInfo.processInfo.arguments.contains("-builderStep") {
                stepping = block.steps?.first?.id
            }
        }
        #endif
        .sheet(isPresented: Binding(get: { stepping != nil },
                                    set: { if !$0 { stepping = nil } })) {
            if let place = block.steps?.firstIndex(where: { $0.id == stepping }),
               let given = offered.steps, let key = block.key {
                StepSheet(step: Binding(get: { block.steps![place] },
                                        set: { block.steps![place] = $0 }),
                          machine: key, offered: offered, given: given)
            }
        }
    }

    /// The machine's styles, and Steps where its paces have settings.
    private var styles: [(String, String)] {
        let own = offered.styles.map { ($0.key, $0.name) }
        guard let key = block.key, offered.steps?.settings[key] != nil else { return own }
        return own + [("steps", "Steps")]
    }

    /// A style; Steps turns the block into steps, another back into minutes.
    private var style: Binding<String> {
        Binding(get: { block.kind == "steps" ? "steps" : (block.style ?? "steady") }, set: { chosen in
            if chosen == "steps", block.kind != "steps" {
                block.kind = "steps"
                block.steps = [Step(pace: "moderate", seconds: (block.minutes ?? 15) * 60)]
            } else if chosen != "steps" {
                if block.kind == "steps" {
                    let seconds = (block.steps ?? []).reduce(0) { $0 + $1.seconds }
                    block.kind = "machine"
                    block.minutes = max(1, Int((Double(seconds) / 60).rounded()))
                    block.level = 0
                    block.steps = nil
                    block.keep = nil
                }
                block.style = chosen
            }
        })
    }

    private func field<Value>(_ path: WritableKeyPath<Block, Value?>, _ usual: Value)
        -> Binding<Value> {
        Binding(get: { block[keyPath: path] ?? usual }, set: { block[keyPath: path] = $0 })
    }
}

/// A block's steps in order: tapped to set, held to move, swiped to take out; Add step copies
/// the last, Mirror adds the way back.
private struct StepsList: View {
    @Binding var block: Block
    let offered: Offered
    let given: StepsOffered
    @Binding var stepping: UUID?

    private static let mostSeconds = 3600

    var body: some View {
        let steps = block.steps ?? []
        let seconds = steps.reduce(0) { $0 + $1.seconds }
        VStack(spacing: Measure.gap) {
            HStack(spacing: 10) {
                Button {
                    if let last = steps.last { block.steps = steps + [last.copy] }
                } label: {
                    HStack(spacing: 8) { Glyph("plus", size: 20); Text("Add step") }
                }
                .buttonStyle(RepsButton())
                .disabled(steps.count >= given.most
                          || seconds + (steps.last?.seconds ?? 0) > Self.mostSeconds)
                Button("Mirror") {
                    let back = steps.dropLast().reversed().map(\.copy)
                    block.steps = Array((steps + back).prefix(given.most))
                }
                .buttonStyle(RepsButton())
                .disabled(steps.count < 2 || steps.count >= given.most
                          || seconds * 2 - (steps.last?.seconds ?? 0) > Self.mostSeconds)
            }
            List {
                ForEach(steps) { step in
                    Button { stepping = step.id } label: {
                        HStack(spacing: 13) {
                            VStack(alignment: .leading, spacing: 1) {
                                Text(step.said(block.key ?? "", offered)).font(.emberBody(600))
                                    .foregroundStyle(Color.text).lineLimit(1)
                                if let name = step.name, !name.isEmpty {
                                    Text(name).font(.ember(0.83)).foregroundStyle(Color.muted)
                                        .lineLimit(1)
                                }
                            }
                            Spacer()
                            Glyph("go").foregroundStyle(Color.muted)
                        }
                        .frame(minHeight: 50)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .listRowBackground(Color.surface)
                    .listRowSeparatorTint(Color.border)
                    .listRowInsets(EdgeInsets(top: 0, leading: 14, bottom: 0, trailing: 10))
                    .deleteDisabled(steps.count == 1)
                }
                .onMove { block.steps?.move(fromOffsets: $0, toOffset: $1) }
                .onDelete { block.steps?.remove(atOffsets: $0) }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .scrollBounceBehavior(.basedOnSize)
            .background(Color.surface)
            .clipShape(RoundedRectangle(cornerRadius: Measure.radius))
            .overlay(RoundedRectangle(cornerRadius: Measure.radius).strokeBorder(Color.border))
        }
    }
}

/// A step's length, effort and setting; each setting first its effort's, for this person.
private struct StepSheet: View {
    @Binding var step: Step
    let machine: String
    let offered: Offered
    let given: StepsOffered
    @Environment(\.dismiss) private var dismiss
    @State private var named = ""

    private static let longestName = 30

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            HStack {
                Text("Step").font(.emberDisplay(1.3)).foregroundStyle(Color.text)
                Spacer()
                Button("Done") { dismiss() }.font(.emberBody(700)).foregroundStyle(Color.accent)
            }
            Panel {
                VStack(spacing: 4) {
                    SelectRow(label: "Time",
                              choices: Set((given.seconds[machine] ?? []) + [step.seconds]).sorted()
                                  .map { ($0, clock_(Double($0))) },
                              chosen: $step.seconds)
                    SelectRow(label: "Effort",
                              choices: given.paces.filter { given.settings[machine]?[$0.key] != nil }
                                  .map { ($0.key, $0.name) },
                              chosen: $step.pace)
                    settings
                    InputRow(prompt: "Step name", text: $named, symbol: "check",
                             disabled: trimmed == (step.name ?? ""), clears: true) {
                        step.name = trimmed.isEmpty ? nil : trimmed
                        named = trimmed
                    }
                    .padding(.top, 6)
                }
                .padding(14)
            }
            Spacer(minLength: 0)
        }
        .padding(Measure.edge)
        .background(Color.page)
        .presentationDetents([.medium, .large])
        .onAppear { named = step.name ?? "" }
    }

    private var trimmed: String {
        String(named.trimmingCharacters(in: .whitespaces).prefix(Self.longestName))
    }

    private var usual: [Double] { given.settings[machine]?[step.pace] ?? [0, 0] }

    @ViewBuilder private var settings: some View {
        switch machine {
        case "treadmill":
            SelectRow(label: "Speed",
                      choices: [(0, String(format: "Effort's (%.1f mph)", usual[0]))]
                          + given.speeds.map { (Int(($0 * 10).rounded()), String(format: "%.1f mph", $0)) },
                      chosen: speed)
            SelectRow(label: "Incline",
                      choices: [(-1, "Effort's (\(Int(usual.count > 1 ? usual[1] : 0)))")]
                          + given.inclines.map { ($0, "\($0)") },
                      chosen: incline)
        case "rower":
            SelectRow(label: "Watts",
                      choices: [(0, "Effort's (\(Int(usual[0])) W)")] + given.watts.map { ($0, "\($0) W") },
                      chosen: Binding(get: { step.watts ?? 0 },
                                      set: { step.watts = $0 == 0 ? nil : $0 }))
        default:
            SelectRow(label: "Level",
                      choices: [(0, "Effort's (\(levelName(Int(usual[0]))))")]
                          + offered.levels.indices.map { ($0 + 1, offered.levels[$0]) },
                      chosen: Binding(get: { step.level ?? 0 },
                                      set: { step.level = $0 == 0 ? nil : $0 }))
        }
    }

    private func levelName(_ level: Int) -> String {
        offered.levels.indices.contains(level - 1) ? offered.levels[level - 1] : ""
    }

    /// Speed in tenths of a mph, 0 the effort's. The treadmill's speed and incline are set
    /// together: one chosen takes the effort's other.
    private var speed: Binding<Int> {
        Binding(get: { step.speed.map { Int(($0 * 10).rounded()) } ?? 0 }, set: { tenths in
            if tenths == 0 {
                step.speed = nil
                step.incline = nil
            } else {
                step.speed = Double(tenths) / 10
                step.incline = step.incline ?? Int(usual.count > 1 ? usual[1] : 0)
            }
        })
    }

    /// Incline, -1 the effort's.
    private var incline: Binding<Int> {
        Binding(get: { step.speed == nil ? -1 : step.incline ?? 0 }, set: { chosen in
            if chosen < 0 {
                step.speed = nil
                step.incline = nil
            } else {
                step.incline = chosen
                step.speed = step.speed ?? usual[0]
            }
        })
    }
}

/// What may be added, by movement, each group opened by a tap.
private struct AddBlockSheet: View {
    let offered: Offered
    let add: (Block) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var open: String? =
        ProcessInfo.processInfo.arguments.contains("-builderAdd") ? "Cardio" : nil

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            HStack {
                Text("Add a block").font(.emberDisplay(1.3)).foregroundStyle(Color.text)
                Spacer()
                Button("Cancel") { dismiss() }.font(.emberBody(600)).foregroundStyle(Color.accent)
            }
            ScrollView {
                RowsPanel {
                    ForEach(offered.groups) { group in
                        VStack(spacing: 0) {
                            Button { open = open == group.title ? nil : group.title } label: {
                                HStack {
                                    Text(group.title).font(.emberBody(700))
                                    Spacer()
                                    Text("\(group.items.count)").font(.ember(0.85))
                                        .foregroundStyle(Color.muted)
                                    Glyph(open == group.title ? "back" : "go")
                                        .rotationEffect(.degrees(open == group.title ? -90 : 0))
                                        .foregroundStyle(Color.muted)
                                }
                                .foregroundStyle(Color.text)
                                .padding(.horizontal, 14).frame(minHeight: 54)
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            if open == group.title {
                                ForEach(group.items) { each in
                                    Color.border.frame(height: 1)
                                    Button {
                                        add(Block(adding: each))
                                        dismiss()
                                    } label: {
                                        HStack(spacing: 13) {
                                            Chip(icon: each.icon, tone: each.tone)
                                            Text(each.name).font(.emberBody(600))
                                                .foregroundStyle(Color.text)
                                            Spacer()
                                            Glyph("plus").foregroundStyle(Color.accent)
                                        }
                                        .padding(.horizontal, 14).frame(minHeight: 54)
                                        .contentShape(Rectangle())
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        }
                    }
                }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .padding(Measure.edge)
        .background(Color.page)
    }
}

// What homehub sends and is sent -----------------------------------------------------------

nonisolated struct BuilderData: Decodable {
    let id: Int?
    let name: String
    let blocks: [Block]
    let minutes: Int
    let offered: Offered
}

/// A block: an exercise for sets, a machine for minutes, or a part it came with (kept), sent
/// back by its place.
nonisolated struct Block: Codable, Identifiable, Equatable {
    var id = UUID()
    var kind: String  // exercise, machine, steps or kept
    var key: String?
    let name: String
    let icon: String
    let tone: String
    var sets: Int?
    var reps: Int?
    var minutes: Int?
    var style: String?
    var level: Int?
    var levelled: Bool?
    var keep: Int?
    var about: String?
    var steps: [Step]?
    var carried: [String: Carried]?  // what the block's part holds that the builder doesn't show

    enum CodingKeys: String, CodingKey {
        case kind, key, name, icon, tone, sets, reps, minutes, style, level, levelled, keep,
             about, steps, carried
    }

    init(adding choice: Offered.Choice) {
        kind = choice.machine ? "machine" : "exercise"
        key = choice.key
        name = choice.name
        icon = choice.icon
        tone = choice.tone
        if choice.machine {
            minutes = 15
            style = "steady"
            level = 0
            levelled = choice.levelled
        } else {
            sets = 3
            reps = 0
        }
    }

    /// What's under its name: "3 sets · 10 reps", "15 min · 0:30 on, 0:30 off · Hard".
    func said(_ offered: Offered?) -> String {
        let levels = offered?.levels ?? []
        switch kind {
        case "exercise":
            let count = sets ?? 3
            return "\(count) \(count == 1 ? "set" : "sets")" + ((reps ?? 0) > 0 ? " · \(reps!) reps" : "")
        case "steps":
            let count = steps?.count ?? 0
            let seconds = (steps ?? []).reduce(0) { $0 + $1.seconds }
            return "\(count) \(count == 1 ? "step" : "steps") · \(clock_(Double(seconds)))"
        case "machine":
            let at = (level ?? 0) > 0 && levels.indices.contains(level! - 1) ? levels[level! - 1] : ""
            let way = offered?.styles.first { $0.key == (style ?? "steady") }?.name ?? "Steady"
            return ["\(minutes ?? 15) min", way, at].filter { !$0.isEmpty }.joined(separator: " · ")
        default:
            return about ?? ""
        }
    }
}

/// A step of a machine's steps: an effort for so long, at its setting or one of its own.
nonisolated struct Step: Codable, Identifiable, Equatable {
    var id = UUID()
    var pace: String
    var seconds: Int
    var speed: Double?
    var incline: Int?
    var watts: Int?
    var level: Int?
    var spm: [Int]?
    var name: String?

    enum CodingKeys: String, CodingKey {
        case pace, seconds, speed, incline, watts, level, spm, name
    }

    init(pace: String, seconds: Int) {
        self.pace = pace
        self.seconds = seconds
    }

    /// The same step again, as a new one.
    var copy: Step {
        var made = self
        made.id = UUID()
        return made
    }

    /// Its setting in words: its own, else its effort's for this person.
    func setting(_ machine: String, _ offered: Offered) -> String {
        let usual = offered.steps?.settings[machine]?[pace] ?? []
        switch machine {
        case "treadmill":
            let mph = speed ?? usual.first ?? 0
            let up = incline ?? Int(usual.count > 1 ? usual[1] : 0)
            return String(format: "%.1f mph, %d", mph, up)
        case "rower":
            return "\(watts ?? Int(usual.first ?? 0)) W"
        default:  // the bike's levels are named as efforts are: only its own is said
            guard let level, offered.levels.indices.contains(level - 1) else { return "" }
            return "Level: " + offered.levels[level - 1]
        }
    }

    /// "3:00 · Hard · 3.3 mph, 10".
    func said(_ machine: String, _ offered: Offered) -> String {
        let effort = offered.steps?.paces.first { $0.key == pace }?.name ?? pace
        return [clock_(Double(seconds)), effort, setting(machine, offered)]
            .filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

/// A word or a number a part holds: a name or a cue, a speed or an incline.
nonisolated enum Carried: Codable, Equatable {
    case words(String)
    case number(Double)

    init(from decoder: Decoder) throws {
        let value = try decoder.singleValueContainer()
        if let number = try? value.decode(Double.self) {
            self = .number(number)
        } else {
            self = .words(try value.decode(String.self))
        }
    }

    func encode(to encoder: Encoder) throws {
        var value = encoder.singleValueContainer()
        switch self {
        case .words(let words): try value.encode(words)
        case .number(let number): try value.encode(number)
        }
    }
}

nonisolated struct Offered: Decodable {
    let groups: [Group]
    let sets: [Int]
    let reps: [Int]
    let minutes: [Int]
    let styles: [Style]
    let levels: [String]
    let most: Int
    let steps: StepsOffered?

    struct Group: Decodable, Identifiable {
        let title: String
        let items: [Choice]
        var id: String { title }
    }

    struct Choice: Decodable, Identifiable {
        let key: String
        let name: String
        let icon: String
        let tone: String
        let machine: Bool
        let levelled: Bool
        var id: String { key }
    }

    struct Style: Decodable {
        let key: String
        let name: String
    }
}

/// What a step may be: its lengths on each machine, the paces and this person's setting for
/// each, and the machines' own settings.
nonisolated struct StepsOffered: Decodable {
    let most: Int
    let seconds: [String: [Int]]
    let settings: [String: [String: [Double]]]
    let paces: [Offered.Style]
    let speeds: [Double]
    let inclines: [Int]
    let watts: [Int]
}

nonisolated private struct Built: Encodable {
    let id: Int?
    let name: String
    let blocks: [Block]
    let today: Bool
}

nonisolated private struct Renamed: Decodable {
    let name: String
}

nonisolated private struct Sized: Decodable {
    let minutes: Int
}
