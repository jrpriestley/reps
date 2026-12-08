import Charts
import SwiftUI

/// Loads something from homehub for a screen; nil until it's here, or the problem.
@MainActor @Observable
final class Fetched<Value: Decodable> {
    private(set) var value: Value?
    private(set) var problem: String?
    /// Here, or failed with a word to show: either way the page can appear.
    var done: Bool { value != nil || problem != nil }

    func load(_ path: String, token: String?) async {
        #if DEBUG
        if ProcessInfo.processInfo.arguments.contains("-demo") {  // screenshots, from tools/demo.py
            let name = "demo" + path.replacingOccurrences(of: "/api", with: "")
                .replacingOccurrences(of: "/", with: "-").split(separator: "?").first.map(String.init)!
            if let file = Bundle.main.url(forResource: name, withExtension: "json"),
               let data = try? Data(contentsOf: file) {
                value = try? JSONDecoder.reps.decode(Value.self, from: data)
            }
            return
        }
        #endif
        do {
            value = try await API.live.get(path, token: token)
            problem = nil
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// A stat tile: a big number and what it counts.
struct Tile: View {
    let value: String
    let label: String

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value).font(.emberDisplay(1.5)).foregroundStyle(Color.text)
                .lineLimit(1).minimumScaleFactor(0.6)
            Text(label).font(.ember(0.8)).foregroundStyle(Color.muted)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.radius))
        .overlay(RoundedRectangle(cornerRadius: Measure.radius).strokeBorder(Color.border))
    }
}

struct Tiles: View {
    let tiles: [[String]]

    var body: some View {
        HStack(spacing: 8) {
            ForEach(Array(tiles.enumerated()), id: \.offset) { _, tile in
                Tile(value: tile.first ?? "", label: tile.last ?? "")
            }
        }
    }
}

// Week --------------------------------------------------------------------------

struct WeekView: View {
    @Environment(AppModel.self) private var model
    @State private var week = Fetched<WeekData>()
    let open: (Int) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            if let shown = week.value {
                Tiles(tiles: shown.tiles)
                RowsPanel {
                    ForEach(shown.days) { day in
                        Button { if let session = day.session { open(session) } } label: {
                            HStack(spacing: 12) {
                                VStack(spacing: 0) {
                                    Text(day.name).font(.ember(0.75, 700))
                                    Text(String(day.day)).font(.emberDisplay(1.2))
                                }
                                .foregroundStyle(day.now ? Color.accent : Color.muted)
                                .frame(width: 40)
                                let words = Text(day.words)
                                    .font(.emberBody(day.state == "rest" ? 400 : 700))
                                    .foregroundStyle(day.state == "rest" ? Color.muted : Color.text)
                                if let kcal = day.kcal {
                                    let burned = Text(" · ≈ \(kcal) kcal").font(.emberBody())
                                        .foregroundStyle(Color.muted)
                                    Text("\(words)\(burned)").lineLimit(1)
                                } else {
                                    words.lineLimit(1)
                                }
                                Spacer()
                                if day.state == "done" {
                                    Text("Done").font(.ember(0.8, 700))
                                        .foregroundStyle(Color(light: 0x0D5B3C, dark: 0x8FE6BD))
                                        .padding(.horizontal, 10).padding(.vertical, 4)
                                        .background(Color(light: 0xD8F3E6, dark: 0x123A2B),
                                                    in: Capsule())
                                    Glyph("go").foregroundStyle(Color.muted)
                                }
                            }
                            .padding(.horizontal, 14).frame(minHeight: 54)
                            .background(day.now ? Color.accent.opacity(0.06) : .clear)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .allowsHitTesting(day.session != nil)  // nothing to open, not dimmed
                    }
                }
                Note(words: shown.note).frame(maxWidth: .infinity)
            } else {
                Loading(problem: week.problem)
            }
        }
        .whole(week.done)
        .task { await week.load("/api/week", token: model.token) }
    }
}

struct Loading: View {
    let problem: String?

    var body: some View {
        Group {
            if let problem {
                Text(problem).font(.emberBody()).foregroundStyle(Color.muted)
            } else {
                ProgressView()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// History -------------------------------------------------------------------------

struct HistoryView: View {
    @Environment(AppModel.self) private var model
    @State private var history = Fetched<HistoryData>()
    @AppStorage("historyView") private var view = "calendar"
    @State private var month = Calendar.current.date(
        from: Calendar.current.dateComponents([.year, .month], from: .now)) ?? .now
    let open: (Int) -> Void
    let line: (ExerciseLine) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            PlainSegments(choices: [("calendar", "Month"), ("list", "List"),
                                    ("progress", "Progress")], chosen: $view)
            if view == "progress" {
                ProgressList(line: line)
            } else if let sessions = history.value?.sessions {
                if view == "list" {
                    ScrollView { sessionRows(sessions) }.scrollBounceBehavior(.basedOnSize)
                } else {
                    ScrollView {
                        VStack(spacing: Measure.gap) {
                            MonthGrid(month: $month, sessions: sessions, open: open)
                            sessionRows(sessions.filter { $0.date.hasPrefix(monthKey) })
                        }
                    }
                    .scrollBounceBehavior(.basedOnSize)
                }
            } else {
                Loading(problem: history.problem)
            }
        }
        .whole(history.done || view == "progress")
        .task { await history.load("/api/history", token: model.token) }
    }

    private var monthKey: String {
        let parts = Calendar.current.dateComponents([.year, .month], from: month)
        return String(format: "%04d-%02d", parts.year ?? 0, parts.month ?? 0)
    }

    @ViewBuilder private func sessionRows(_ sessions: [PastRow]) -> some View {
        if sessions.isEmpty {
            Note(words: "Nothing yet. Your workouts will show here.")
                .frame(maxWidth: .infinity).padding(.top, 20)
        } else {
            RowsPanel {
                ForEach(sessions) { each in
                    Button { open(each.id) } label: {
                        HStack(spacing: 13) {
                            Chip(icon: each.extra ? "wave" : "lift",
                                 tone: each.extra ? "steady" : "lifting")
                            VStack(alignment: .leading, spacing: 1) {
                                Text(each.title).font(.emberBody(700)).foregroundStyle(Color.text)
                                    .lineLimit(1)
                                Text(each.day + (each.kcal.map { " · ≈ \($0) kcal" } ?? ""))
                                    .font(.ember(0.83)).foregroundStyle(Color.muted)
                            }
                            Spacer()
                            Text("\(each.minutes) min").font(.emberDisplay(1.1))
                                .foregroundStyle(Color.text)
                            Glyph("go").foregroundStyle(Color.muted)
                        }
                        .padding(.horizontal, 14).frame(minHeight: 58).contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }
}

/// A pill of choices on the page.
struct PlainSegments: View {
    let choices: [(String, String)]
    @Binding var chosen: String

    var body: some View {
        HStack(spacing: 0) {
            ForEach(choices, id: \.0) { key, label in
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

/// A month with its workout days marked; a marked day opens what was done.
private struct MonthGrid: View {
    @Binding var month: Date
    let sessions: [PastRow]
    let open: (Int) -> Void

    var body: some View {
        let calendar = Calendar(identifier: .iso8601)
        let days = calendar.range(of: .day, in: .month, for: month) ?? 1..<31
        let first = (calendar.component(.weekday, from: month) + 5) % 7  // Monday first
        let done = Dictionary(grouping: sessions, by: \.date)
        Panel {
            VStack(spacing: 8) {
                HStack {
                    Button { shift(-1) } label: { Glyph("back").frame(width: 44, height: 44) }
                    Spacer()
                    Text(month.formatted(.dateTime.month(.wide).year())).font(.emberBody(700))
                    Spacer()
                    Button { shift(1) } label: { Glyph("go").frame(width: 44, height: 44) }
                        .disabled(month > .now)
                }
                .foregroundStyle(Color.text)
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 4), count: 7),
                          spacing: 6) {
                    ForEach(["M", "T", "W", "T", "F", "S", "S"].indices, id: \.self) { place in
                        Text(["M", "T", "W", "T", "F", "S", "S"][place]).font(.ember(0.75, 700))
                            .foregroundStyle(Color.muted)
                    }
                    // Blanks before the 1st: ids apart from the days', or the grid drops days.
                    ForEach(0..<first, id: \.self) { blank in
                        Color.clear.frame(height: 36).id("blank-\(blank)")
                    }
                    ForEach(days.map { $0 + 100 }, id: \.self) { shifted in
                        let day = shifted - 100
                        let key = String(format: "%@-%02d", monthKey, day)
                        let those = done[key] ?? []
                        Button { if let one = those.first { open(one.id) } } label: {
                            Text(String(day)).font(.ember(0.9, those.isEmpty ? 400 : 700))
                                .frame(maxWidth: .infinity, minHeight: 36)
                                .foregroundStyle(those.isEmpty ? Color.text : Color.onAccent)
                                .background(those.isEmpty ? Color.clear
                                            : those.allSatisfy(\.extra) ? Color.steady : Color.accent,
                                            in: RoundedRectangle(cornerRadius: 10))
                        }
                        .buttonStyle(.plain)
                        .disabled(those.isEmpty)
                    }
                }
                let here = sessions.filter { $0.date.hasPrefix(monthKey) }
                Note(words: "\(here.count) done · \(here.reduce(0) { $0 + $1.minutes }) min")
                    .frame(maxWidth: .infinity)
            }
            .padding(12)
        }
    }

    private var monthKey: String {
        let parts = Calendar.current.dateComponents([.year, .month], from: month)
        return String(format: "%04d-%02d", parts.year ?? 0, parts.month ?? 0)
    }

    private func shift(_ by: Int) {
        month = Calendar.current.date(byAdding: .month, value: by, to: month) ?? month
    }
}

/// A past workout: what was done of each part, its time and heart rate; Delete.
struct PastView: View {
    @Environment(AppModel.self) private var model
    let number: Int
    let back: () -> Void
    @State private var past = Fetched<PastData>()
    @State private var deleting = false

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            if let shown = past.value {
                HStack {
                    Head(title: shown.title, sub: shown.day, back: back)
                    Button("Delete") { deleting = true }.font(.emberBody(600))
                        .foregroundStyle(Color.danger)
                }
                Tiles(tiles: shown.tiles)
                ScrollView {
                    RowsPanel {
                        ForEach(Array(shown.rows.enumerated()), id: \.offset) { _, line in
                            HStack(spacing: 13) {
                                if line.tone.isEmpty {
                                    RoundedRectangle(cornerRadius: 12).fill(Color.muted.opacity(0.15))
                                        .overlay(Glyph(line.icon).foregroundStyle(Color.muted))
                                        .frame(width: 37.6, height: 37.6)
                                } else {
                                    Chip(icon: line.icon, tone: line.tone)
                                }
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(line.name).font(.emberBody(700)).foregroundStyle(Color.text)
                                    Text(line.under).font(.ember(0.83)).foregroundStyle(Color.muted)
                                        .lineLimit(1)
                                }
                                Spacer()
                                Text(line.amount).font(.emberDisplay(1.1)).foregroundStyle(Color.text)
                            }
                            .padding(.horizontal, 14).frame(minHeight: 58)
                        }
                    }
                }
                .scrollBounceBehavior(.basedOnSize)
            } else {
                Head(title: "Workout", back: back)
                Loading(problem: past.problem)
            }
        }
        .whole(past.done)
        .task { await past.load("/api/history/\(number)", token: model.token) }
        .confirmationDialog("Delete this workout?", isPresented: $deleting,
                            titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                Task {
                    let _: Nothing? = try? await API.live.post(
                        "/api/history/\(number)/delete", Nothing(), token: model.token)
                    back()
                }
            }
        } message: {
            Text("Its sets go from your history, and the coach forgets them.")
        }
    }
}

// Progress --------------------------------------------------------------------------

private struct ProgressList: View {
    @Environment(AppModel.self) private var model
    @State private var progress = Fetched<ProgressData>()
    let line: (ExerciseLine) -> Void

    var body: some View {
        Group {
            if let shown = progress.value {
                if shown.lines.isEmpty && !shown.weeks.contains(where: { $0.cardioKcal != nil }) {
                    Note(words: "Nothing yet. What you lift will show here.")
                        .frame(maxWidth: .infinity).padding(.top, 20)
                } else {
                    ScrollView {
                        VStack(spacing: Measure.gap) {
                            if shown.weeks.contains(where: { $0.total > 0 }) {
                                Panel {
                                    VStack(alignment: .leading, spacing: 6) {
                                        GroupTitle(words: "Lifted each week")
                                        Chart(shown.weeks) { week in
                                            BarMark(x: .value("Week", week.label),
                                                    y: .value("lb", week.total))
                                                .foregroundStyle(Color.lifting)
                                                .cornerRadius(4)
                                        }
                                        .chartXAxis(.hidden)
                                        .frame(height: 140)
                                        // The first week, and this one.
                                        HStack {
                                            Text(shown.weeks.first?.label ?? "")
                                            Spacer()
                                            Text("This week")
                                        }
                                        .font(.ember(0.8)).foregroundStyle(Color.muted)
                                    }
                                    .padding(14)
                                }
                            }
                            if shown.weeks.contains(where: { $0.cardioKcal != nil }) {
                                BurnedChart(weeks: shown.weeks)
                            }
                            if !shown.lines.isEmpty {
                                RowsPanel {
                                    ForEach(shown.lines) { each in
                                        Button { line(each) } label: { ProgressRow(line: each) }
                                            .buttonStyle(.plain)
                                    }
                                }
                            }
                        }
                    }
                    .scrollBounceBehavior(.basedOnSize)
                }
            } else {
                Loading(problem: progress.problem)
            }
        }
        .whole(progress.done)
        .task { await progress.load("/api/progress", token: model.token) }
    }
}

/// Calories each week, cardio and lifting stacked apart: heart rate overstates lifting, so a
/// week of more lifting shouldn't pass for a harder one. Rough, as the "≈" says.
private struct BurnedChart: View {
    let weeks: [WeekTotal]

    var body: some View {
        Panel {
            VStack(alignment: .leading, spacing: 6) {
                GroupTitle(words: "Calories each week, roughly")
                Chart(weeks) { week in
                    BarMark(x: .value("Week", week.label), y: .value("kcal", week.liftingKcal ?? 0))
                        .foregroundStyle(by: .value("Kind", "Lifting"))
                    BarMark(x: .value("Week", week.label), y: .value("kcal", week.cardioKcal ?? 0))
                        .foregroundStyle(by: .value("Kind", "Cardio"))
                }
                .chartForegroundStyleScale(["Lifting": Color.lifting, "Cardio": Color.steady])
                .chartLegend(.hidden)
                .chartXAxis(.hidden)
                .frame(height: 140)
                HStack(spacing: 14) {
                    Key(words: "Cardio", colour: .steady)
                    Key(words: "Lifting", colour: .lifting)
                    Spacer()
                    if let this = weeks.last, let cardio = this.cardioKcal,
                       let lifting = this.liftingKcal {
                        Text("This week ≈ \(cardio + lifting) kcal")
                    }
                }
                .font(.ember(0.8)).foregroundStyle(Color.muted)
            }
            .padding(14)
        }
    }

    private struct Key: View {
        let words: String
        let colour: Color

        var body: some View {
            HStack(spacing: 5) {
                RoundedRectangle(cornerRadius: 2).fill(colour).frame(width: 10, height: 10)
                Text(words)
            }
        }
    }
}

private struct ProgressRow: View {
    let line: ExerciseLine

    var body: some View {
        HStack(spacing: 13) {
            Chip(icon: line.icon, tone: line.tone)
            VStack(alignment: .leading, spacing: 1) {
                Text(line.name).font(.emberBody(700)).foregroundStyle(Color.text).lineLimit(1)
                Text(since).font(.ember(0.83)).foregroundStyle(Color.muted)
            }
            Spacer()
            Chart(line.points.suffix(12)) { point in
                LineMark(x: .value("Day", point.date), y: .value("Value", point.value))
                    .foregroundStyle(Color.tone(line.tone))
            }
            .chartXAxis(.hidden).chartYAxis(.hidden)
            .frame(width: 54, height: 24)
            Text(line.latest).font(.emberDisplay(1.1)).foregroundStyle(Color.text)
            Glyph("go").foregroundStyle(Color.muted)
        }
        .padding(.horizontal, 14).frame(minHeight: 58).contentShape(Rectangle())
    }

    private var since: String {
        guard let first = line.points.first, let last = line.points.last else { return "" }
        let day = first.date.formatted(.dateTime.day().month(.abbreviated))
        if line.points.count == 1 { return "First on \(day)" }
        return first.value == last.value ? "Same since \(day)" : "\(first.said) on \(day)"
    }
}

/// One exercise's line: the heaviest (or most) each day, and the days themselves.
struct LineView: View {
    let line: ExerciseLine
    let back: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: line.name, sub: "Progress", back: back)
            Panel {
                VStack(alignment: .leading, spacing: 6) {
                    GroupTitle(words: line.unit == "lb" ? "Heaviest that day"
                               : line.unit == "reps" ? "Most reps that day" : "Longest that day")
                    Chart(line.points) { point in
                        LineMark(x: .value("Day", point.date), y: .value("Value", point.value))
                            .foregroundStyle(Color.tone(line.tone))
                        PointMark(x: .value("Day", point.date), y: .value("Value", point.value))
                            .foregroundStyle(Color.tone(line.tone))
                    }
                    .frame(height: 170)
                }
                .padding(14)
            }
            ScrollView {
                RowsPanel {
                    ForEach(line.points.reversed()) { point in
                        HStack {
                            VStack(alignment: .leading, spacing: 1) {
                                Text(point.label).font(.emberBody(700))
                                if let reps = point.reps, reps > 0 {
                                    Text("\(reps) reps at that").font(.ember(0.83))
                                        .foregroundStyle(Color.muted)
                                }
                            }
                            Spacer()
                            Text(point.said).font(.emberDisplay(1.1))
                        }
                        .foregroundStyle(Color.text)
                        .padding(.horizontal, 14).frame(minHeight: 54)
                    }
                }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
    }
}

// Adjust, guides, music -------------------------------------------------------------

/// Today's weights and reps, changed before starting; changed weights stay for next time.
struct AdjustView: View {
    @Environment(AppModel.self) private var model
    let minutes: Int
    let back: () -> Void
    @State private var adjust = Fetched<AdjustData>()
    @State private var loads: [String: Double] = [:]
    @State private var reps = 0
    @State private var problem: String?

    var body: some View {
        VStack(spacing: Measure.gap) {
            Head(title: "Adjust", sub: "Today's weights and reps", back: back)
            if let problem {
                Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
            }
            if let shown = adjust.value {
                Panel {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 4) {
                            GroupTitle(words: "Weights")
                            ForEach(shown.lifts) { lift in
                                SelectRow(label: lift.name,
                                          choices: lift.loads.map { ($0, pounds($0)) },
                                          chosen: Binding(get: { loads[lift.key] ?? lift.now },
                                                          set: { loads[lift.key] = $0 }))
                            }
                            Note(words: "A weight changed here is the new one from now on.")
                            GroupTitle(words: "Reps").padding(.top, 8)
                            SelectRow(label: "Reps per set",
                                      choices: [(0, shown.usual)] + shown.choices.map { ($0, "\($0) reps") },
                                      chosen: $reps)
                            Note(words: "Reps: \(shown.whose).")
                        }
                        .padding(14)
                    }
                    .scrollBounceBehavior(.basedOnSize)
                }
                Button("Save") {
                    Task {
                        let changed = loads.filter { key, load in
                            shown.lifts.first { $0.key == key }?.now != load
                        }
                        do {
                            let _: Nothing = try await API.live.post(
                                "/api/adjust", AdjustSaved(minutes: shown.minutes, reps: reps,
                                                           loads: changed), token: model.token)
                            await model.refresh(minutes: shown.minutes)
                            back()
                        } catch {
                            problem = error.localizedDescription
                        }
                    }
                }
                .buttonStyle(RepsButton(primary: true, big: true))
            } else {
                Loading(problem: adjust.problem)
            }
        }
        .whole(adjust.done)
        .task {
            await adjust.load("/api/adjust?minutes=\(minutes)", token: model.token)
            reps = adjust.value?.reps ?? 0
        }
    }
}

/// A guide opened from Today's list.
struct GuideView: View {
    @Environment(AppModel.self) private var model
    let key: String
    let back: () -> Void
    @State private var guide = Fetched<GuideData>()

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: guide.value?.name ?? "How", sub: "How to do it", back: back)
            if let shown = guide.value {
                Panel {
                    ScrollView {
                        HowSteps(how: shown.how).padding(14)
                    }
                    .scrollBounceBehavior(.basedOnSize)
                }
            } else {
                Loading(problem: guide.problem)
            }
        }
        .whole(guide.done)
        .task { await guide.load("/api/how/\(key)", token: model.token) }
    }
}

/// A guide's photos, steps and what to watch for.
struct HowSteps: View {
    @Environment(AppModel.self) private var model
    let how: HowTo

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(how.photos, id: \.self) { path in
                SignedImage(path: path, token: model.token)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
            }
            ForEach(Array(how.steps.enumerated()), id: \.offset) { number, step in
                HStack(alignment: .top, spacing: 8) {
                    Text("\(number + 1).").font(.emberBody(700))
                    Text(step).font(.emberBody())
                }
            }
            if how.watch.isEmpty {
                Text("From free-exercise-db: not checked by reps.").font(.ember(0.85))
                    .foregroundStyle(Color.muted)
            } else {
                Text("\(Text("Watch for:").bold()) \(how.watch)").font(.emberBody())
            }
        }
        .foregroundStyle(Color.text)
    }
}

/// Music: the mix that plays, and where; linking Spotify is Spotify's own sign-in page.
struct MusicPage: View {
    @Environment(AppModel.self) private var model
    let back: () -> Void
    let link: () -> Void
    let edit: () -> Void
    @State private var mixes = Fetched<MixesData>()
    @State private var devices = Fetched<DevicesData>()

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: "Music", sub: "For your workouts", back: back)
            ScrollView {
                VStack(alignment: .leading, spacing: Measure.gap) {
                    if let shown = mixes.value {
                        GroupTitle(words: "Mix").padding(.leading, 6)
                        RowsPanel {
                            mixRow("Off", chosen: shown.mix == nil, id: nil)
                            ForEach(shown.mixes) { each in
                                mixRow(each.name, chosen: shown.mix?.id == each.id, id: each.id)
                            }
                        }
                    }
                    if let shown = devices.value, shown.linked {
                        GroupTitle(words: "Play on").padding(.leading, 6)
                        RowsPanel {
                            // Spotify on this phone, woken and controlled from here, so it is
                            // never "not found"; the first time, Spotify asks once to allow it.
                            CheckRow(words: "This phone",
                                     about: "Spotify starts with your workout",
                                     on: model.spotify.onPhone, round: true) {
                                model.spotify.onPhone = true
                                choose("")  // what plays: the phone, once Spotify is awake
                            }
                            .padding(.horizontal, 14).padding(.vertical, 7).frame(minHeight: 54)
                            deviceRow("Whatever is playing", "")
                            ForEach(shown.devices, id: \.self) { name in deviceRow(name, name) }
                        }
                    }
                    RowsPanel {
                        LinkRow(name: "Make or change mixes", under: "A playlist for each part",
                                icon: "note", tone: "cooldown", open: edit)
                        LinkRow(name: "Spotify",
                                under: (devices.value?.linked ?? false) ? "Linked" : "Not linked",
                                icon: "link", tone: "cooldown", open: link)
                    }
                }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .whole(mixes.done && devices.done)
        .task {
            async let mix: () = mixes.load("/api/music", token: model.token)
            async let where_: () = devices.load("/api/devices", token: model.token)
            _ = await (mix, where_)
        }
    }

    private func mixRow(_ name: String, chosen: Bool, id: Int?) -> some View {
        CheckRow(words: name, on: chosen, round: true) {
            Task {
                let _: MixesData? = try? await API.live.post("/api/music", MixChosen(mix: id),
                                                             token: model.token)
                await mixes.load("/api/music", token: model.token)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 7).frame(minHeight: 54)
    }

    private func deviceRow(_ name: String, _ value: String) -> some View {
        CheckRow(words: name, on: !model.spotify.onPhone && devices.value?.chosen == value,
                 round: true) {
            model.spotify.onPhone = false
            choose(value)
        }
        .padding(.horizontal, 14).padding(.vertical, 7).frame(minHeight: 54)
    }

    private func choose(_ device: String) {
        Task {
            let _: Nothing? = try? await API.live.post("/api/devices", DeviceChosen(device: device),
                                                       token: model.token)
            await devices.load("/api/devices", token: model.token)
        }
    }
}

/// Add an exercise to today's generated workout, for today only: by movement.
struct AddView: View {
    @Environment(AppModel.self) private var model
    let back: () -> Void
    @State private var kinds = Fetched<AddData>()
    @State private var open: String?
    @State private var problem: String?

    var body: some View {
        VStack(alignment: .leading, spacing: Measure.gap) {
            Head(title: "Add an exercise", sub: "For today only", back: back)
            if let problem {
                Text(problem).font(.ember(0.9)).foregroundStyle(Color.danger)
            }
            if let shown = kinds.value {
                ScrollView {
                    RowsPanel {
                        ForEach(shown.kinds) { kind in
                            VStack(spacing: 0) {
                                Button { open = open == kind.key ? nil : kind.key } label: {
                                    HStack {
                                        Text(kind.label).font(.emberBody(700))
                                        Spacer()
                                        Text("\(kind.exercises.count)").font(.ember(0.85))
                                            .foregroundStyle(Color.muted)
                                        Glyph(open == kind.key ? "back" : "go")
                                            .rotationEffect(.degrees(open == kind.key ? -90 : 0))
                                            .foregroundStyle(Color.muted)
                                    }
                                    .foregroundStyle(Color.text)
                                    .padding(.horizontal, 14).frame(minHeight: 54)
                                    .contentShape(Rectangle())
                                }
                                .buttonStyle(.plain)
                                if open == kind.key {
                                    ForEach(kind.exercises) { each in
                                        Color.border.frame(height: 1)
                                        Button { Task { await add(each.key) } } label: {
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
            } else {
                Loading(problem: kinds.problem)
            }
        }
        .whole(kinds.done)
        .task { await kinds.load("/api/add", token: model.token) }
    }

    private func add(_ key: String) async {
        problem = await model.choose("/api/add", AddAsked(key: key))
        if problem == nil { back() }
    }
}

nonisolated struct AddData: Decodable {
    let kinds: [AddKind]
}

nonisolated struct AddKind: Decodable, Identifiable {
    let key: String
    let label: String
    let exercises: [AddChoice]

    var id: String { key }
}

nonisolated struct AddChoice: Decodable, Identifiable {
    let key: String
    let name: String
    let icon: String
    let tone: String

    var id: String { key }
}

nonisolated struct AddAsked: Encodable {
    let key: String
}
