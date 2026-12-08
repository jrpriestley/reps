import SwiftUI

/// Today: the hero card with the plan and Start, then its exercises.
struct TodayView: View {
    @Environment(AppModel.self) private var model
    @State private var why = false
    @State private var style = "guided"
    @Binding var web: String?
    let change: () -> Void
    @State private var saved = false
    @State private var naming = false
    @State private var name = ""

    var body: some View {
        Group {
            if let today = model.today {
                VStack(spacing: Measure.gap) {
                    Hero(today: today, style: $style, web: $web, change: change)
                    if let problem = model.heart.problem {  // the top bar shows the rate itself
                        Text(problem).font(.ember(0.85)).foregroundStyle(Color.muted)
                    }
                    if model.outdated {
                        Text("reps has moved on: update this app from TestFlight.")
                            .font(.ember(0.85)).foregroundStyle(Color.danger)
                    }
                    Exercises(today: today, why: why, web: $web)
                    HStack(spacing: 24) {
                        if !today.byParts {  // a class is as written: no "why"
                            Button(why ? "Show loads" : "Why these?") { why.toggle() }
                        }
                        if today.lifts && !today.active {
                            Button("Adjust") { web = "/adjust?minutes=\(today.plan.minutes)" }
                        }
                        if today.source == "generated" && !today.active {
                            Button("Generate again") {
                                Task { _ = await model.choose("/api/another", Nothing()) }
                            }
                        }
                        if today.made && !today.active {  // made today: keep it among saved
                            Button(saved ? "Saved" : "Save") {
                                name = today.plan.title
                                naming = true
                            }
                            .disabled(saved)
                        }
                    }
                    .font(.emberBody(700))
                    .foregroundStyle(Color.accent)
                    .frame(minHeight: 40)
                }
                .onAppear { style = today.style }
                .alert("Save as", isPresented: $naming) {
                    TextField("Workout name", text: $name)
                    Button("Save") {
                        Task { saved = await model.choose("/api/save", Named(name: name)) == nil }
                    }
                    Button("Cancel", role: .cancel) {}
                } message: {
                    Text("Saved to your workouts.")
                }
            } else if let problem = model.problem {
                VStack(spacing: 14) {
                    Text(problem).font(.emberBody()).foregroundStyle(Color.muted)
                        .multilineTextAlignment(.center)
                    Button("Try again") { Task { await model.refresh() } }
                        .buttonStyle(RepsButton(primary: true))
                }
                .padding(32)
                .frame(maxHeight: .infinity)
            } else {
                ProgressView().frame(maxHeight: .infinity)
            }
        }
    }
}

/// The plan's card: where it came from, the week's three, the title, the time, and Start.
private struct Hero: View {
    @Environment(AppModel.self) private var model
    let today: Today
    @Binding var style: String
    @Binding var web: String?
    let change: () -> Void

    /// The coach's own, not yet started: its length is chosen here, by fives.
    private var steps: Bool { today.source == "coach" && !today.active }

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack {
                // The title is enough: where it came from isn't said.
                if let kcal = today.todayKcal {
                    Text("≈ \(kcal.formatted()) kcal today").font(.ember(0.8, 700))
                        .foregroundStyle(.white.opacity(0.85))
                }
                Spacer()
                HStack(spacing: 5) {
                    ForEach(0..<3, id: \.self) { done in
                        Capsule().fill(.white.opacity(done < today.doneThisWeek ? 1 : 0.28))
                            .frame(width: 26, height: 7)
                    }
                }
            }
            Text(today.plan.title).font(.emberDisplay(1.9)).lineLimit(1)
                .minimumScaleFactor(0.7)
            HStack(spacing: 13) {
                // The length to the nearest 5 minutes: "30 min" when it is that, else "~25 min".
                // The player's clock is where the seconds are. The coach's own says the
                // minutes its − and + choose, which it fills with whole sets and the warm-up
                // it leaves: rounding what it plays could stay put on a tap.
                let length = today.seconds ?? today.plan.minutes * 60
                let fives = steps ? today.plan.minutes
                    : max(5, Int((Double(length) / 300).rounded()) * 5)
                HStack(alignment: .firstTextBaseline, spacing: 4) {
                    Text(length == fives * 60 ? "\(fives)" : "~\(fives)")
                        .font(.emberDisplay(1.5))
                    Text("min").font(.emberBody())
                }
                Spacer(minLength: 0)
                if steps {
                    stepper
                }
            }
            .frame(minHeight: Measure.touch)
            if !today.byParts && !today.active {  // a class runs by itself: timed
                // How it plays, chosen as you start; remembered for next time.
                Segments(choices: [("guided", "Guided"), ("timed", "Timed")], chosen: $style)
            }
            HStack(spacing: 10) {
                Button(action: change) {
                    HStack(spacing: 7) { Glyph("stack", size: 18); Text("Change") }
                }
                .buttonStyle(OnHero())
                Button {
                    if today.active {
                        Task { await model.play() }  // under way: back to its player
                    } else {
                        Task { await model.start(style: today.byParts ? "timed" : style) }
                    }
                } label: {
                    Text(today.active ? "Resume" : "Start")
                }
                .buttonStyle(OnHero(white: true))
                .disabled(model.busy)
            }
            .padding(.top, 4)
        }
        .foregroundStyle(.white)
        .padding(EdgeInsets(top: 14, leading: 16, bottom: 16, trailing: 16))
        .background(
            LinearGradient(colors: [.hero1, .hero2], startPoint: .topLeading,
                           endPoint: .bottomTrailing),
            in: RoundedRectangle(cornerRadius: 22))
        .shadow(color: .black.opacity(0.08), radius: 9, y: 4)
    }

    private var stepper: some View {
        let (least, most) = (today.minutes.first ?? 30, today.minutes.last ?? 60)
        let minutes = today.plan.minutes
        return HStack(spacing: 6) {
            Button("−") { Task { await model.refresh(minutes: minutes - 5) } }
                .disabled(minutes - 5 < least)
            Button("+") { Task { await model.refresh(minutes: minutes + 5) } }
                .disabled(minutes + 5 > most)
        }
        .buttonStyle(OnHero(square: true))
    }
}

/// A button on the hero: see-through white, or solid white with the hero's dark teal.
private struct OnHero: ButtonStyle {
    var white = false
    var square = false
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(square ? .ember(1.4, 600) : .ember(white ? 1.1 : 0.9375, white ? 700 : 600))
            .frame(width: square ? Measure.touch : nil, height: square ? Measure.touch : 54)
            .frame(maxWidth: square ? nil : .infinity)
            .foregroundStyle(white ? Color.onHeroButton : .white)
            .background(white ? Color.white : Color.white.opacity(0.14),
                        in: RoundedRectangle(cornerRadius: Measure.control))
            .overlay(RoundedRectangle(cornerRadius: Measure.control)
                .strokeBorder(white ? .clear : .white.opacity(0.22)))
            .opacity(enabled ? (configuration.isPressed ? 0.85 : 1) : 0.35)
    }
}

/// Two or three choices in a pill on the hero, the chosen one white.
private struct Segments: View {
    let choices: [(String, String)]
    @Binding var chosen: String

    var body: some View {
        HStack(spacing: 0) {
            ForEach(choices, id: \.0) { key, label in
                Button { chosen = key } label: {
                    Text(label).font(.emberBody(600)).lineLimit(1)
                        .padding(.horizontal, 12)
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .foregroundStyle(key == chosen ? Color.onHeroButton : .white.opacity(0.82))
                        .background(key == chosen ? Color.white : .clear,
                                    in: RoundedRectangle(cornerRadius: 11))
                }
                .buttonStyle(.plain)
            }
        }
        .padding(3)
        .background(.white.opacity(0.14), in: RoundedRectangle(cornerRadius: Measure.control))
        .overlay(RoundedRectangle(cornerRadius: Measure.control)
            .strokeBorder(.white.opacity(0.22)))
    }
}

/// The exercises, in a card that scrolls inside itself; the page itself never scrolls.
private struct Exercises: View {
    let today: Today
    let why: Bool
    @Binding var web: String?
    @State private var tall: CGFloat = 0  // the rows' own height: a short list hugs them

    /// One a day, the same all day.
    private static var cheer: String {
        let all = ["💪", "🔥", "⚡️", "🏋️", "🚴", "🚣", "🥾", "🤸", "🏆", "🙌", "😤", "🎉"]
        let day = Calendar.current.ordinality(of: .day, in: .era, for: .now) ?? 0
        return all[day % all.count]
    }

    var body: some View {
        Panel {
            ScrollView {
                VStack(spacing: 0) {
                    if today.byParts {
                        // A class, or a workout of parts, lists its parts, as a class app does.
                        ForEach(Array(today.parts.enumerated()), id: \.offset) { place, part in
                            if part.kind == "change" || part.kind == "rest" {
                                Tear(words: part.name, time: part.time)
                            } else {
                                let after = place > 0 ? today.parts[place - 1].kind : "change"
                                if after != "change" && after != "rest" {
                                    Color.border.frame(height: 1)
                                }
                                PartRow(part: part) {
                                    if let key = part.key { web = "/how/\(key)" }
                                }
                            }
                        }
                    } else {
                        ForEach(Array(today.rows.enumerated()), id: \.offset) { place, row in
                            if place > 0 {
                                // The pause before it, as the player has it ("Next up").
                                if let pause = today.timeline.first(where: {
                                    $0.kind == "change" && $0.item == row.item.key
                                }) {
                                    Tear(words: pause.label, time: clock_(Double(pause.seconds)))
                                } else {
                                    Color.border.frame(height: 1)
                                }
                            }
                            ExerciseRow(item: row.item, shown: row.shown, why: why) {
                                web = "/how/\(row.item.key.split(separator: "#")[0])"
                            }
                        }
                    }
                    if today.source == "generated" && !today.active {
                        // A one-off, for today only: the pickers, then back to Today.
                        Color.border.frame(height: 1)
                        Button { web = "/generate/add" } label: {
                            HStack(spacing: 13) {
                                Chip(icon: "plus", tone: "cooldown")
                                VStack(alignment: .leading, spacing: 1) {
                                    Text("Add an exercise").font(.emberBody(700))
                                        .foregroundStyle(Color.text)
                                    Text("For today only").font(.ember(0.83))
                                        .foregroundStyle(Color.muted)
                                }
                                Spacer()
                                Glyph("go").foregroundStyle(Color.muted)
                            }
                            .padding(.horizontal, 14).padding(.vertical, 7)
                            .frame(minHeight: 58).contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                }
                .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { tall = $0 }
                // Above the rows, seen only while the list is pulled down past its top.
                .overlay(alignment: .top) {
                    Text(Self.cheer).font(.system(size: 34))
                        .offset(y: -120).accessibilityHidden(true)
                }
                #if DEBUG
                .offset(y: ProcessInfo.processInfo.arguments.contains("-demoPull") ? 140 : 0)  // -demoPull
                #endif
            }
            .scrollBounceBehavior(.always)
            .frame(maxHeight: tall > 0 ? tall : nil)
        }
    }
}

/// A pause between rows ("Next up") or a true rest: a small tear across the list, not a row of
/// its own. What comes next is the row after, so it isn't said.
private struct Tear: View {
    let words: String
    let time: String

    var body: some View {
        HStack(spacing: 8) {
            Perforation()
            Text(words.uppercased()).font(.ember(0.7, 700)).tracking(1)
            Text(time).font(.ember(0.7, 700).monospacedDigit())
            Perforation()
        }
        .foregroundStyle(Color.muted)
        .padding(.horizontal, 14)
        .frame(height: 26)
        .accessibilityElement(children: .combine)
    }
}

private struct Perforation: View {
    var body: some View {
        GeometryReader { box in
            Path { line in
                line.move(to: CGPoint(x: 0, y: box.size.height / 2))
                line.addLine(to: CGPoint(x: box.size.width, y: box.size.height / 2))
            }
            .stroke(Color.border, style: StrokeStyle(lineWidth: 1, dash: [3, 3]))
        }
        .frame(height: 1)
    }
}

/// A part of a class: what, how hard, for how long; a true rest muted and set in.
private struct PartRow: View {
    let part: PartShown
    let open: () -> Void

    var body: some View {
        if part.how == true {  // only one with a how-to is a button: the rest never dim
            Button(action: open) { row }.buttonStyle(.plain)
        } else {
            row
        }
    }

    private var row: some View {
        HStack(spacing: 13) {
            if !part.icon.isEmpty {
                Chip(icon: part.icon, tone: part.tone)
            }
            VStack(alignment: .leading, spacing: 1) {
                Text(part.name).font(.emberBody(part.kind == "work" ? 700 : 600))
                    .foregroundStyle(part.kind == "work" ? Color.text : Color.muted)
                    .lineLimit(1)
                if !part.under.isEmpty {
                    Text(part.under).font(.ember(0.83)).foregroundStyle(Color.muted)
                        .lineLimit(2)  // wraps rather than cutting off what to do
                }
            }
            Spacer(minLength: 8)
            Text(part.time).font(.emberDisplay(1.1).monospacedDigit())
                .foregroundStyle(part.kind == "work" ? Color.text : Color.muted)
            if part.how == true {
                Glyph("go").foregroundStyle(Color.muted)
            }
        }
        .padding(.leading, part.icon.isEmpty ? 24 : 14).padding(.trailing, 14)
        .padding(.vertical, 7)
        .frame(minHeight: 54)
        .contentShape(Rectangle())
    }
}

private struct ExerciseRow: View {
    let item: Item
    let shown: Shown
    let why: Bool
    let open: () -> Void

    /// The rest between its sets, where it has more than one.
    private var restWords: String {
        item.kind != "cardio" && item.rest > 0 && item.sets.count > 1
            ? "\(clock_(Double(item.rest))) rest" : ""
    }

    var body: some View {
        Button(action: open) {
            HStack(spacing: 13) {
                Chip(icon: shown.icon, tone: shown.tone)
                VStack(alignment: .leading, spacing: 1) {
                    Text(item.name).font(.emberBody(700)).foregroundStyle(Color.text)
                        .lineLimit(1)
                    let under = why ? item.why : [shown.load, restWords].filter { !$0.isEmpty }
                        .joined(separator: " · ")
                    if !under.isEmpty {
                        Text(under).font(.ember(0.83)).foregroundStyle(Color.muted)
                            .lineLimit(why ? nil : 1)
                            .multilineTextAlignment(.leading)
                    }
                }
                Spacer(minLength: 8)
                Text(shown.amount).font(.emberDisplay(1.1).monospacedDigit())
                    .foregroundStyle(Color.text)
                if shown.how {
                    Glyph("go").foregroundStyle(Color.muted)
                }
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 7)
            .frame(minHeight: 58)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!shown.how)
    }
}

