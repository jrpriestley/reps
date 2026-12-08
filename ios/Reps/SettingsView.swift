import SwiftUI

/// Settings: five areas and saved workouts, each one page. Three taps to any setting.
struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @Binding var web: String?
    let music: () -> Void
    let workouts: () -> Void
    let theme: () -> Void
    @State private var area: Area? = {
        #if DEBUG
        // Screenshots: -openArea coach, say.
        return UserDefaults.standard.string(forKey: "openArea").flatMap(Area.init(rawValue:))
        #else
        return nil
        #endif
    }()

    enum Area: String { case coach, equipment, workout, app }

    var body: some View {
        Group {
            if let settings = model.settings {
                switch area {
                case .coach: CoachSettings(given: settings) { area = nil }
                case .equipment: EquipmentSettings(given: settings, web: $web) { area = nil }
                case .workout: WorkoutSettings(given: settings) { area = nil }
                case .app: AppSettings { area = nil }
                case nil: areas(settings.values, settings.choices)
                }
            } else if let problem = model.problem {
                Text(problem).font(.emberBody()).foregroundStyle(Color.muted).padding(32)
            } else {
                ProgressView().frame(maxHeight: .infinity)
            }
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .whole(model.settings != nil || model.problem != nil)
        .task { await model.loadSettings() }
    }

    private func areas(_ values: Values, _ choices: Choices) -> some View {
        VStack(spacing: Measure.gap) {
            RowsPanel {
                LinkRow(name: "Workouts", under: "Your saved workouts",
                        icon: "stack", tone: "lifting", open: workouts)
                LinkRow(name: "Coach", under: coachLine(values, choices), icon: "target",
                        tone: "lifting") { area = .coach }
                LinkRow(name: "Equipment",
                        under: "\(values.equipment.count) of \(choices.equipment.count) items",
                        icon: "lift", tone: "lifting") { area = .equipment }
                LinkRow(name: "In a workout", under: workoutLine(values, choices),
                        icon: "today", tone: "steady") { area = .workout }
                LinkRow(name: "Music", under: "Mixes, where it plays, Spotify", icon: "note",
                        tone: "cooldown", open: music)
                LinkRow(name: "Theme", under: Theme.current.name, icon: "sun", tone: "warmup",
                        open: theme)
                LinkRow(name: "Versions", under: versionsLine, icon: "shield") { area = .app }
                LinkRow(name: "Sign out", under: model.me?.person ?? "", icon: "out",
                        chevron: false) { Task { await model.signOut() } }
            }
        }
    }

    /// "App 1.0.0 · homehub 1.0.0": each has its own version.
    private var versionsLine: String {
        let app = "App \(Bundle.main.shortVersion)"
        guard let server = model.me?.version else { return app }
        return "\(app) · homehub \(server)"
    }

    private func coachLine(_ values: Values, _ choices: Choices) -> String {
        let goals = choices.goals.filter { values.goals.contains($0.key) }.map(\.words)
        let days = values.days.sorted().map { choices.days[$0] }.joined(separator: " ")
        return "\(goals.joined(separator: ", ")) · \(days) · \(values.minutes) min"
    }

    private func workoutLine(_ values: Values, _ choices: Choices) -> String {
        let sounds = choices.sounds.first { $0.key == values.sounds }?.words ?? ""
        let rest = values.rest == 0 ? "the coach's rests"
            : "rests of " + (choices.rest.first { $0.number == values.rest }?.words ?? "")
        return "\(sounds), \(rest)"
    }
}

/// An area's page: a head, its settings in a card that scrolls inside, one Save.
private struct AreaPage<Inside: View>: View {
    let title: String
    let sub: String
    let problem: String?
    let busy: Bool
    let back: () -> Void
    let save: (() -> Void)?
    @ViewBuilder let inside: Inside

    var body: some View {
        VStack(spacing: Measure.gap) {
            Head(title: title, sub: sub, back: back)
            Panel {
                ScrollView {
                    VStack(alignment: .leading, spacing: 0) {
                        if let problem {
                            Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
                                .padding(.vertical, 8)
                        }
                        inside
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 6)
                }
                .scrollBounceBehavior(.basedOnSize)
            }
            if let save {
                Button("Save", action: save).buttonStyle(RepsButton(primary: true, big: true))
                    .disabled(busy)
            }
        }
    }
}

/// A group in an area's page: its heading, then its settings, a hairline above the next.
private struct SettingsGroup<Inside: View>: View {
    let title: String
    var first = false
    @ViewBuilder let inside: Inside

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            if !first {
                Color.border.frame(height: 1).padding(.bottom, 10)
            }
            GroupTitle(words: title)
            inside
        }
        .padding(.top, first ? 8 : 4)
        .padding(.bottom, 10)
    }
}

private struct CoachSettings: View {
    @Environment(AppModel.self) private var model
    let given: SettingsData
    let back: () -> Void
    @State private var values: Values
    @State private var problem: String?

    init(given: SettingsData, back: @escaping () -> Void) {
        self.given = given
        self.back = back
        _values = State(initialValue: given.values)
    }

    var body: some View {
        let choices = given.choices
        AreaPage(title: "Coach", sub: "What the coach plans for you", problem: problem,
                 busy: model.busy, back: back, save: save) {
            SettingsGroup(title: "Goals and reps", first: true) {
                Note(words: "Pick one or two.")
                ForEach(choices.goals, id: \.key) { goal in
                    CheckRow(words: goal.words, on: values.goals.contains(goal.key)) {
                        values.goals.toggle(goal.key)
                    }
                }
                SelectRow(label: "Reps per set",
                          choices: [(0, choices.coachReps.map { "Coach's choice (\($0))" }
                                        ?? "Coach's choice")]
                              + choices.reps.map { ($0, "\($0) reps") },
                          chosen: $values.reps)
                SelectRow(label: "Weights go up",
                          choices: [(false, "When earned"), (true, "Only when I say")],
                          chosen: $values.hold)
                Note(words: "Reps climb from here until the next weight is earned. A saved "
                     + "workout can have its own.")
            }
            SettingsGroup(title: "Days") {
                Note(words: "Three or more. Missed days slide along.")
                LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())],
                          alignment: .leading, spacing: 0) {
                    ForEach(Array(choices.days.enumerated()), id: \.offset) { day, name in
                        CheckRow(words: name, on: values.days.contains(day)) {
                            values.days.toggle(day)
                        }
                    }
                }
            }
            SettingsGroup(title: "Typical time") {
                SelectRow(label: "Usually", choices: choices.minutes.map { ($0, "\($0) min") },
                          chosen: $values.minutes)
                ForEach(Array(choices.days.enumerated()), id: \.offset) { day, name in
                    SelectRow(label: name,
                              choices: [(0, "Usual (\(values.minutes) min)")]
                                  + choices.minutes.map { ($0, "\($0) min") },
                              chosen: dayMinutes(day))
                }
            }
            SettingsGroup(title: "Warm-up") {
                SelectRow(label: "Warm-up", choices: choices.warmUp.map { ($0.number, $0.words) },
                          chosen: $values.warmUp)
                Note(words: "How long the easy start is: a class's warm-up, the one before "
                     + "generated intervals, and the time the coach leaves for one.")
            }
            SettingsGroup(title: "Intervals") {
                SelectRow(label: "Intervals",
                          choices: [(true, "Finishers high and low"), (false, "Steady only")],
                          chosen: $values.intervals)
            }
            SettingsGroup(title: "Experience") {
                ForEach(choices.experience, id: \.key) { level in
                    CheckRow(words: level.words, on: values.experience == level.key,
                             round: true) { values.experience = level.key }
                }
            }
            SettingsGroup(title: "Avoid") {
                Note(words: "Leave out of my plan")
                LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())],
                          alignment: .leading, spacing: 0) {
                    ForEach(choices.avoid, id: \.key) { move in
                        CheckRow(words: move.words, on: values.avoid.contains(move.key)) {
                            values.avoid.toggle(move.key)
                        }
                    }
                }
                ForEach(choices.hurts, id: \.key) { hurt in
                    CheckRow(words: "\(hurt.words) hurts", on: values.hurts.contains(hurt.key)) {
                        values.hurts.toggle(hurt.key)
                    }
                }
            }
            SettingsGroup(title: "Exercises from") {
                ForEach(choices.libraries, id: \.key) { library in
                    CheckRow(words: library.words,
                             on: library.key.isEmpty || values.libraries.contains(library.key),
                             disabled: library.key.isEmpty) {
                        values.libraries.toggle(library.key)
                    }
                }
            }
        }
    }

    private func dayMinutes(_ day: Int) -> Binding<Int> {
        Binding(get: { values.dayMinutes[String(day)] ?? 0 },
                set: { values.dayMinutes[String(day)] = $0 == 0 ? nil : $0 })
    }

    private func save() {
        Task {
            problem = await model.saveSettings("coach", CoachSaved(values))
            if problem == nil { back() }
        }
    }
}

private struct WorkoutSettings: View {
    @Environment(AppModel.self) private var model
    let given: SettingsData
    let back: () -> Void
    @State private var values: Values
    @State private var maxHr: String
    @State private var bodyLb: String
    private static let kgPerLb = 0.45359237
    @State private var born: String
    @State private var sex: String
    @State private var problem: String?

    init(given: SettingsData, back: @escaping () -> Void) {
        self.given = given
        self.back = back
        _values = State(initialValue: given.values)
        _maxHr = State(initialValue: given.values.maxHr > 0 ? String(given.values.maxHr) : "")
        _bodyLb = State(initialValue: given.values.bodyKg.map {
            String(Int(($0 / Self.kgPerLb).rounded())) } ?? "")
        _born = State(initialValue: (given.values.born ?? 0) > 0 ? String(given.values.born!) : "")
        _sex = State(initialValue: given.values.sex ?? "")
    }

    var body: some View {
        let choices = given.choices
        AreaPage(title: "In a workout", sub: "Sounds, rests, the screen, heart rate, calories",
                 problem: problem, busy: model.busy, back: back, save: save) {
            SettingsGroup(title: "As it plays", first: true) {
                SelectRow(label: "Sounds", choices: choices.sounds.map { ($0.key, $0.words) },
                          chosen: $values.sounds)
                SelectRow(label: "Rest between sets",
                          choices: choices.rest.map { ($0.number, $0.words) },
                          chosen: $values.rest)
                SelectRow(label: "Screen",
                          choices: [(true, "Kept on in a workout"), (false, "Sleeps as usual")],
                          chosen: $values.awake)
                Note(words: "Guided or Timed: chosen on Today, as you start.")
            }
            SettingsGroup(title: "Max heart rate") {
                NumberRow(label: "Max heart rate, bpm", hint: "not set", text: $maxHr)
                Note(words: "With it, a class's zones say their heart rates. The best number is "
                     + "the highest you reach flat out; 220 less your age is a rough guess."
                     + (given.topBpm > 0 ? " The highest reps has seen from you is "
                        + "\(given.topBpm)." : ""))
            }
            SettingsGroup(title: "Calories") {
                NumberRow(label: "Body weight, lb", hint: "not set", text: $bodyLb)
                NumberRow(label: "Year born", hint: "not set", text: $born)
                SelectRow(label: "Sex", choices: (given.choices.sex ?? []).map { ($0.key, $0.words) },
                          chosen: $sex)
                Note(words: "With all three, the player shows roughly what a workout burns, "
                     + "from your heart rate: near enough in steady cardio, well off in lifting, "
                     + "where the heart races ahead of the work. A trend, not a count.")
            }
        }
    }

    private func save() {
        Task {
            problem = await model.saveSettings("workout", WorkoutSaved(
                sounds: values.sounds, rest: values.rest, awake: values.awake, maxHr: maxHr,
                bodyLb: bodyLb, born: born, sex: sex))
            if problem == nil { back() }
        }
    }
}

private struct EquipmentSettings: View {
    @Environment(AppModel.self) private var model
    let given: SettingsData
    @Binding var web: String?
    let back: () -> Void
    @State private var chosen: [String]
    @State private var makes: [String: String]
    @State private var problem: String?
    private static let machines: Set = ["treadmill", "rower", "bike"]  // the ones with a make

    init(given: SettingsData, web: Binding<String?>, back: @escaping () -> Void) {
        self.given = given
        _web = web
        self.back = back
        _chosen = State(initialValue: given.values.equipment)
        _makes = State(initialValue: given.values.makes ?? [:])
    }

    var body: some View {
        AreaPage(title: "Equipment", sub: "What you have at home", problem: problem,
                 busy: model.busy, back: back, save: save) {
            SettingsGroup(title: "What you have", first: true) {
                ForEach(given.choices.equipment, id: \.key) { item in
                    CheckRow(words: item.words, on: chosen.contains(item.key)) {
                        chosen.toggle(item.key)
                    }
                    if chosen.contains(item.key) && Self.machines.contains(item.key) {
                        TextField("Make and model", text: Binding(
                            get: { makes[item.key] ?? "" }, set: { makes[item.key] = $0 }))
                            .font(.ember(0.95))
                            .boxed(height: 40)
                            .padding(.leading, 40)
                    }
                }
            }
        }
    }

    private func save() {
        Task {
            let kept = makes.filter { chosen.contains($0.key) }
            problem = await model.saveSettings("equipment",
                                               EquipmentSaved(equipment: chosen, makes: kept))
            if problem == nil { back() }
        }
    }
}

/// Versions: the app's and homehub's, each on its own line, as each has its own.
private struct AppSettings: View {
    @Environment(AppModel.self) private var model
    let back: () -> Void

    var body: some View {
        VStack(spacing: Measure.gap) {
            Head(title: "Versions", back: back)
            RowsPanel {
                LinkRow(name: "App", under: Bundle.main.version, icon: "shield",
                        chevron: false) {}
                LinkRow(name: "homehub", under: model.me?.version ?? "Not reached",
                        icon: "link", chevron: false) {}
            }
        }
    }
}

/// Theme: the look on this phone. It changes at once; this page stays.
struct ThemeView: View {
    @AppStorage(Theme.key) private var chosen = Theme.system.rawValue
    let back: () -> Void

    var body: some View {
        VStack(spacing: Measure.gap) {
            Head(title: "Theme", back: back)
            RowsPanel {
                ForEach(Theme.allCases, id: \.self) { theme in
                    CheckRow(words: words(theme), on: chosen == theme.rawValue, round: true) {
                        chosen = theme.rawValue
                    }
                    .padding(.horizontal, 14).padding(.vertical, 5)
                }
            }
            Spacer(minLength: 0)
        }
    }

    /// The default says what it is now, in brackets: the phone's own setting.
    private func words(_ theme: Theme) -> String {
        guard theme == .system else { return theme.name }
        let phone = UIScreen.main.traitCollection.userInterfaceStyle == .dark ? "Dark" : "Light"
        return "System (\(phone))"
    }
}

extension Array where Element: Equatable {
    /// Add it if it isn't here, take it out if it is: a tick box.
    mutating func toggle(_ each: Element) {
        if let place = firstIndex(of: each) {
            remove(at: place)
        } else {
            append(each)
        }
    }
}
