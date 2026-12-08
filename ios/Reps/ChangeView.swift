import SwiftUI

/// Change: what to do today. The coach's plan and saved workouts, then Create. Tapping one makes it today's, and Today shows it.
struct ChangeView: View {
    @Environment(AppModel.self) private var model
    let back: () -> Void
    let create: () -> Void
    @State private var problem: String?

    var body: some View {
        VStack(spacing: Measure.gap) {
            Head(title: "Change", sub: "What to do today", back: back)
            if let change = model.change {
                ScrollView {
                    VStack(alignment: .leading, spacing: Measure.gap) {
                        if let problem {
                            Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
                        }
                        RowsPanel {
                            choice("Coach's plan", "As the week has it", icon: "target",
                                   tone: "lifting", chosen: change.chosen == "coach") {
                                await pick(PickSaved(workout: nil))
                            }
                            if change.chosen == "made" {
                                choice("Made today: \(change.today.title)",
                                       "\(change.today.minutes) min · Save it on Today",
                                       icon: "plus", tone: "cooldown", chosen: true) {}
                            }
                        }
                        if !change.classes.isEmpty {
                            GroupTitle(words: "Classes").padding(.leading, 6)
                            RowsPanel {
                                ForEach(change.classes) { each in
                                    choice(each.name, "\(each.minutes) min · \(each.about)",
                                           icon: each.icon, tone: each.tone,
                                           chosen: change.chosen == "class-\(each.key)") {
                                        await pick(PickClass(class: each.key, minutes: 0,
                                                             effort: "normal", area: "full",
                                                             cardio: []))
                                    }
                                }
                            }
                        }
                        if !change.workouts.isEmpty {
                            GroupTitle(words: "Your workouts").padding(.leading, 6)
                            RowsPanel {
                                ForEach(change.workouts) { each in
                                    choice(each.name,
                                           each.ready ? "\(each.minutes) min · \(each.about)"
                                               : "Not ready: nothing in it fits your equipment",
                                           icon: "stack", tone: "lifting",
                                           chosen: change.chosen == "workout-\(each.id)") {
                                        await pick(PickSaved(workout: each.id))
                                    }
                                }
                            }
                        }
                    }
                }
                .scrollBounceBehavior(.basedOnSize)
            } else {
                ProgressView().frame(maxHeight: .infinity)
            }
            Button(action: create) {
                HStack(spacing: 8) { Glyph("plus", size: 20); Text("Create") }
            }
            .buttonStyle(RepsButton(primary: true, big: true))
        }
        .whole(model.change != nil || model.problem != nil)
        .task { await model.loadChange() }
    }

    private func choice(_ name: String, _ under: String, icon: String, tone: String,
                        chosen: Bool, _ act: @escaping () async -> Void) -> some View {
        Button { Task { await act() } } label: {
            HStack(spacing: 13) {
                Chip(icon: icon, tone: tone)
                VStack(alignment: .leading, spacing: 1) {
                    Text(name).font(.emberBody(700)).foregroundStyle(Color.text).lineLimit(1)
                    Text(under).font(.ember(0.83)).foregroundStyle(Color.muted).lineLimit(1)
                }
                Spacer(minLength: 8)
                if chosen {
                    Text("Today").font(.ember(0.8, 700)).foregroundStyle(Color.accent)
                        .padding(.horizontal, 10).padding(.vertical, 4)
                        .background(Color.accent.opacity(0.14), in: Capsule())
                } else {
                    Text("Use today").font(.ember(0.85, 700)).foregroundStyle(Color.accent)
                }
            }
            .padding(.horizontal, 14).padding(.vertical, 7)
            .frame(minHeight: 58)
            .contentShape(Rectangle())
            .overlay(alignment: .leading) {
                if chosen { Color.accent.frame(width: 4) }
            }
        }
        .buttonStyle(.plain)
        .disabled(model.busy)
    }

    private func pick(_ body: some Encodable) async {
        problem = await model.choose("/api/pick", body)
        if problem == nil { back() }
    }
}

/// Create: a workout, a class or one described, each with a few simple choices. What's made
/// is today's; Save on Today keeps it.
struct CreateView: View {
    @Environment(AppModel.self) private var model
    /// Opened from Workouts: what's made is saved among them, and today stays as it is.
    var keeping = false
    let back: () -> Void
    let done: () -> Void
    // Screenshots: -createKind class, -createClass tabata.
    @State private var kind = UserDefaults.standard.string(forKey: "createKind") ?? "workout"
    @State private var problem: String?
    // A workout
    @State private var focus = "full"
    @State private var minutes = 30
    @State private var effort = "normal"
    @State private var format = "sets"
    @State private var machine = ""
    @State private var style = "steady"
    // A class
    @State private var routine = ""
    @State private var length = 0
    @State private var area = "full"
    @State private var cardio: [String] = []
    @State private var onMachine = ""  // a one-machine class's: "" is the first that suits
    // Described
    @State private var words = ""
    @State private var building = false

    var body: some View {
        if building {
            BuilderView(number: nil, forToday: !keeping, back: { building = false }, done: done)
        } else {
            creating
        }
    }

    private var creating: some View {
        VStack(spacing: Measure.gap) {
            Head(title: "Create", sub: keeping ? "Saved to your workouts" : "Today's workout",
                 back: back)
            if let choices = model.change?.create {
                Kinds(kinds: kinds(choices), chosen: $kind)
                Panel {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 4) {
                            if let problem {
                                Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
                                    .padding(.vertical, 6)
                            }
                            switch kind {
                            case "class": classFields(choices)
                            case "describe": describeFields
                            case "build":
                                Note(words: "Put exercises and machines together yourself, in "
                                     + "your own order. It's saved among your workouts"
                                     + (keeping ? "." : " and picked for today."))
                            default: workoutFields(choices)
                            }
                        }
                        .padding(14)
                    }
                    .scrollBounceBehavior(.basedOnSize)
                }
                // Busy, it says what is under way (Claude takes half a minute or so).
                Button(model.busy ? (kind == "describe" ? "Writing it…" : "Making it…")
                       : kind == "describe" ? "Make it" : kind == "build" ? "Start building"
                       : "Create", action: make)
                    .buttonStyle(RepsButton(primary: true, big: true))
                    .disabled(model.busy || (kind == "describe" && words.isEmpty))
                    .working(model.busy && kind == "describe")
            }
        }
        .whole(model.change != nil || model.problem != nil)
        .task {
            if model.change == nil { await model.loadChange() }
            if let first = model.change?.create.classes.first, routine.isEmpty {
                routine = UserDefaults.standard.string(forKey: "createClass") ?? first.key
            }
        }
    }

    private func kinds(_ choices: CreateChoices) -> [(String, String)] {
        [("workout", "Workout")] + (choices.classes.isEmpty ? [] : [("class", "Class")])
            + [("describe", "Describe"), ("build", "Build")]
    }

    @ViewBuilder private func workoutFields(_ choices: CreateChoices) -> some View {
        GroupTitle(words: "Focus")
        LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], alignment: .leading,
                  spacing: 0) {
            ForEach(choices.focuses, id: \.key) { each in
                CheckRow(words: each.words, on: focus == each.key, round: true) {
                    focus = each.key
                }
            }
        }
        SelectRow(label: "Minutes", choices: choices.minutes.map { ($0, "\($0) min") },
                  chosen: $minutes)
        SelectRow(label: "Effort", choices: choices.efforts.map { ($0.key, $0.words) },
                  chosen: $effort)
        if focus == "cardio" {
            SelectRow(label: "On", choices: choices.machines.map { ($0.key, $0.words) },
                      chosen: $machine)
            SelectRow(label: "Style", choices: choices.styles.map { ($0.key, $0.words) },
                      chosen: $style)
        } else if focus != "mobility" {
            SelectRow(label: "Done as", choices: choices.formats.map { ($0.key, $0.words) },
                      chosen: $format)
        }
    }

    @ViewBuilder private func classFields(_ choices: CreateChoices) -> some View {
        SelectRow(label: "Class", choices: choices.classes.map { ($0.key, $0.words) },
                  chosen: $routine)
        let picked = choices.classInfo.first { $0.key == routine }
        let written = picked?.minutes
        // A mixed class is written by distance and sets: it can be cut short, not stretched.
        let lengths = choices.minutes.filter { picked?.mixed != true || $0 < (written ?? 0) }
        SelectRow(label: "Length",
                  choices: [(0, written.map { "As written (\($0) min)" } ?? "As written")]
                      + lengths.map { ($0, "\($0) min") },
                  chosen: $length)
        SelectRow(label: "Effort", choices: choices.efforts.map { ($0.key, $0.words) },
                  chosen: $effort)
        let info = choices.classInfo.first { $0.key == routine }
        if let info { Note(words: info.about) }
        if info?.chooses ?? false {  // only a class that chooses exercises takes an area
            SelectRow(label: "Body area", choices: choices.areas.map { ($0.key, $0.words) },
                      chosen: $area)
        }
        if let info {
            // A template: done on a machine of yours that suits it (a Tabata is never on the
            // treadmill: its 10 s are too short for the belt to change speed).
            let suiting = choices.cardio.filter { info.machines.contains($0.key) }
            if info.mixed {
                GroupTitle(words: "Cardio on").padding(.top, 8)
                Note(words: "None ticked: as the class is written.")
                ForEach(suiting, id: \.key) { each in
                    CheckRow(words: each.words, on: cardio.contains(each.key)) {
                        cardio.toggle(each.key)
                    }
                }
            } else if suiting.count > 1 {
                // "Any that suits" says which: the first of theirs it suits, in homehub's order
                // (machine_for), as class_info lists them.
                let first = choices.cardio.first { $0.key == info.machines.first }?.words ?? ""
                SelectRow(label: "On", choices: [("", "Auto (\(first))")]
                          + suiting.map { ($0.key, $0.words) }, chosen: $onMachine)
            }
        }
    }

    private var describeFields: some View {
        VStack(alignment: .leading, spacing: 8) {
            Note(words: "Describe the workout, for example \"30 minutes, rowing and legs\" or "
                 + "\"rower 15, curl 3x, rower 10\".")
            TextEditor(text: $words)
                .font(.ember(1.05))
                .scrollContentBackground(.hidden)
                .padding(8)
                .frame(minHeight: 140)
                .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.control))
                .overlay(RoundedRectangle(cornerRadius: Measure.control)
                    .strokeBorder(Color.border))
        }
    }

    private func make() {
        if kind == "build" {
            building = true
            return
        }
        Task {
            switch kind {
            case "class":
                let info = model.change?.create.classInfo.first { $0.key == routine }
                problem = await model.choose("/api/pick", PickClass(
                    class: routine, minutes: length, effort: effort,
                    area: info?.chooses == true ? area : "full",
                    cardio: info?.mixed == true ? cardio : (onMachine.isEmpty ? [] : [onMachine]),
                    keep: keeping))
            case "describe":
                problem = await model.choose("/api/describe", Words(words: words, keep: keeping))
            default:
                problem = await model.choose("/api/create", CreateWorkout(
                    focus: focus, minutes: minutes, effort: effort, format: format,
                    machine: machine, style: style, keep: keeping))
            }
            if problem == nil { done() }
        }
    }
}

/// The kinds to create, in a pill on the page.
private struct Kinds: View {
    let kinds: [(String, String)]
    @Binding var chosen: String

    var body: some View {
        HStack(spacing: 0) {
            ForEach(kinds, id: \.0) { key, label in
                Button { chosen = key } label: {
                    Text(label).font(.emberBody(600)).lineLimit(1)
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .foregroundStyle(key == chosen ? Color.text : Color.muted)
                        .background(key == chosen ? Color.surface : .clear,
                                    in: RoundedRectangle(cornerRadius: 11))
                        .shadow(color: key == chosen ? .black.opacity(0.08) : .clear, radius: 2)
                }
                .buttonStyle(.plain)
            }
        }
        .padding(3)
        .background(Color.surface2, in: RoundedRectangle(cornerRadius: Measure.control))
    }
}

/// Settings, Workouts: saved workouts as Change lists them, with Delete and Add (Create).
struct WorkoutsView: View {
    @Environment(AppModel.self) private var model
    let back: () -> Void
    let add: () -> Void
    @State private var deleting: SavedRow?
    @State private var changing: Int?

    var body: some View {
        if let changing {
            BuilderView(number: changing, back: { self.changing = nil },
                        done: { self.changing = nil })
        } else {
            listed
        }
    }

    private var listed: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: "Workouts", sub: "Your classes and saved workouts", back: back)
            if let change = model.change {
                ScrollView {
                    VStack(alignment: .leading, spacing: Measure.gap) {
                        if !change.classes.isEmpty {
                            GroupTitle(words: "Classes").padding(.leading, 6)
                            RowsPanel {
                                ForEach(change.classes) { each in
                                    LinkRow(name: each.name,
                                            under: "\(each.minutes) min · \(each.about)",
                                            icon: each.icon, tone: each.tone, chevron: false) {}
                                }
                            }
                        }
                        GroupTitle(words: "Your workouts").padding(.leading, 6)
                        if change.workouts.isEmpty {
                            Note(words: "None saved yet. Create one, then Save it.")
                        } else {
                            RowsPanel {
                                ForEach(change.workouts) { each in
                                    HStack(spacing: 13) {
                                        Button { changing = each.id } label: {
                                            HStack(spacing: 13) {
                                                Chip(icon: "stack", tone: "lifting")
                                                VStack(alignment: .leading, spacing: 1) {
                                                    Text(each.name).font(.emberBody(700))
                                                        .foregroundStyle(Color.text).lineLimit(1)
                                                    Text("\(each.minutes) min · \(each.about)")
                                                        .font(.ember(0.83))
                                                        .foregroundStyle(Color.muted).lineLimit(1)
                                                }
                                                Spacer()
                                            }
                                            .contentShape(Rectangle())
                                        }
                                        .buttonStyle(.plain)
                                        Button { deleting = each } label: {
                                            Glyph("bin").foregroundStyle(Color.danger)
                                                .frame(width: 44, height: 44)
                                        }
                                        .buttonStyle(.plain)
                                        .accessibilityLabel("Delete \(each.name)")
                                    }
                                    .padding(.leading, 14).padding(.trailing, 6)
                                    .frame(minHeight: 58)
                                }
                            }
                        }
                    }
                }
                .scrollBounceBehavior(.basedOnSize)
            } else {
                Loading(problem: model.problem)
            }
            Button(action: add) {
                HStack(spacing: 8) { Glyph("plus", size: 20); Text("Add") }
            }
            .buttonStyle(RepsButton(primary: true, big: true))
        }
        .whole(model.change != nil || model.problem != nil)
        .task { await model.loadChange() }
        .confirmationDialog("Delete \(deleting?.name ?? "")?", isPresented: Binding(
            get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                if let each = deleting {
                    Task {
                        _ = await model.choose("/api/saved/\(each.id)/delete", Nothing())
                        await model.loadChange()
                    }
                }
            }
        }
    }
}
