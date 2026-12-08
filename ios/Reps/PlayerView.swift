import SwiftUI

/// The workout player, Guided (a set at a time, each logged) or Timed (it plays by itself), in
/// one layout from the top: the track, the heart rate, Current, Next, the controls, the music.
/// The app's bars give way to it; Leave pauses or discards.
struct PlayerView: View {
    let player: Player
    @State private var leaving = false
    @State private var how: SessionItem?
    @Environment(\.horizontalSizeClass) private var size

    var body: some View {
        VStack(spacing: 8) {
            PlayerHead(player: player, leave: { leaving = true })
            if finished {
                Finish(player: player).frame(maxHeight: .infinity)
            } else {
                HeartReading()
                if timed {
                    TimedPlay(player: player, how: $how, step: step)
                } else if let item = player.current {
                    GuidedPlay(player: player, item: item, how: $how, step: step)
                }
            }
            MusicStrip()
        }
        .environment(\.playerScale, size == .regular ? 1.4 : 1)
        .padding(Measure.edge)  // the same margin as every page, on all four sides
        .frame(maxWidth: Measure.column)
        .frame(maxWidth: .infinity)
        .background(Color.page)
        .onAppear { player.begin() }
        .onDisappear { player.end() }
        // An alert, not a sheet of choices: an alert always shows Continue.
        .alert("Leave?", isPresented: $leaving) {
            Button("Continue", role: .cancel) {}
            Button("Pause") { Task { await player.pauseAndLeave() } }
            Button("Discard", role: .destructive) { Task { await player.discard() } }
        }
        .alert(player.told?.title ?? "", isPresented: Binding(
            get: { player.told != nil }, set: { if !$0 { player.told = nil } })) {
            Button("OK") {}
        } message: {
            Text(player.told?.words ?? "")
        }
        .sheet(item: $how) { item in HowSheet(item: item, player: timed ? nil : player) }
    }

    private var timed: Bool { player.session.style == "timed" }

    private func step(_ move: Player.Move) { player.go(move) }

    private var finished: Bool {
        timed ? player.run != nil && player.timedAt == nil : player.current == nil
    }
}

extension EnvironmentValues {
    /// How much larger the player's cards draw on an iPad, whose taller screen has the room:
    /// one measure for them all, so none outgrows the rest and Current keeps room for its clock
    /// on the smallest iPad.
    @Entry var playerScale: CGFloat = 1
}

/// The head: the workout's parts as a track, and Leave.
private struct PlayerHead: View {
    let player: Player
    let leave: () -> Void
    @Environment(\.playerScale) private var scale

    var body: some View {
        HStack(spacing: 10) {
            Track(player: player)
                .accessibilityElement()
                .accessibilityLabel(place)
            if player.unsent > 0 && player.offline {
                Text("\(player.unsent) to send").font(.ember(0.75 * scale)).foregroundStyle(Color.muted)
            }
            Button("Leave", action: leave).font(.ember(0.9375 * scale, 600))
                .foregroundStyle(Color.text).frame(minHeight: 44 * scale)
        }
        .frame(minHeight: 48 * scale)
    }

    private var place: String {
        let items = player.session.items
        guard let now = items.firstIndex(where: { $0.key == player.current?.key }) else {
            return "All done"
        }
        return "\(now + 1) of \(items.count)"
    }
}

/// Every part of the workout, rests included, each as wide as it is long, in its stage's
/// colour (a rest grey): those done full, those to come faint, the one now taller.
private struct Track: View {
    let player: Player
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        let parts = player.session.timeline
        let states = player.trackStates
        let total = CGFloat(max(1, parts.reduce(0) { $0 + $1.seconds }))
        let spacing: CGFloat = parts.count > 60 ? 0 : 1  // a long class's parts run together
        GeometryReader { box in
            let room = box.size.width - spacing * CGFloat(max(0, parts.count - 1))
            HStack(alignment: .center, spacing: spacing) {
                ForEach(Array(parts.enumerated()), id: \.offset) { place, part in
                    let state = states[place]
                    RoundedRectangle(cornerRadius: 2)
                        .fill(colour(part).opacity(state == .coming ? 0.3 : 1))
                        .frame(width: max(1, room * CGFloat(part.seconds) / total),
                               height: state == .now ? 14 : 8)
                }
            }
            .frame(maxHeight: .infinity)
            .animation(still ? nil : .easeOut(duration: 0.25), value: states)
        }
        .frame(height: 16)
    }

    private func colour(_ part: TimelinePart) -> Color {
        guard part.kind == "work" else { return .tone("rest") }
        return .tone(player.item(of: part)?.tone ?? "lifting")
    }
}

/// The heart rate, in a card of its own between the track and Current, and beside it the
/// workout's calories so far, always "≈": an estimate from heart rate. Tapped when it isn't
/// reading, it starts; a tap never stops it mid-workout.
private struct HeartReading: View {
    @Environment(AppModel.self) private var model
    @Environment(\.horizontalSizeClass) private var size

    var body: some View {
        let reading = model.heart.bpm.map(String.init) ?? "–"
        // An iPad's taller player has room for it larger, read at a glance from the floor.
        let scale = size == .regular ? 1.7 : 1.0
        HStack(spacing: 10 * scale) {
            HStack(spacing: 10 * scale) {
                Beating(bpm: model.heart.bpm, side: 34 * scale)
                Text(reading).font(.emberDisplay(2.6 * scale).monospacedDigit()).rolling(reading)
            }
            .foregroundStyle(model.heart.bpm == nil ? Color.muted.opacity(0.62) : Color.flatout)
            if let kcal = model.kcal {
                Spacer().frame(width: 18 * scale)
                let burned = String(kcal)
                HStack(alignment: .firstTextBaseline, spacing: 5 * scale) {
                    Text("≈").font(.emberDisplay(1.6 * scale)).foregroundStyle(Color.muted)
                    Text(burned).font(.emberDisplay(2.6 * scale).monospacedDigit())
                        .foregroundStyle(Color.text).rolling(burned)
                    Text("kcal").font(.ember(0.9 * scale, 700)).foregroundStyle(Color.muted)
                }
            }
        }
        .frame(maxWidth: .infinity).frame(height: 72 * scale)
        .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.radius))
        .contentShape(Rectangle())
        .onTapGesture {
            if !model.heart.running { Task { await model.checkHeart() } }
        }
        .accessibilityLabel((model.heart.bpm.map { "Heart rate \($0)" } ?? "No heart rate")
                            + (model.kcal.map { ", about \($0) calories" } ?? ""))
    }
}

/// The heart, beating at the rate read: a quick swell, and an echo of it that grows and fades.
/// Still with no reading, or where less motion is asked for.
struct Beating: View {
    let bpm: Int?
    let side: CGFloat
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        if let bpm, bpm > 0, !still {
            TimelineView(.animation) { context in
                let beats = context.date.timeIntervalSinceReferenceDate * Double(bpm) / 60
                let phase = beats - beats.rounded(.down)  // 0 at each beat, to 1 at the next
                ZStack {
                    heart.scaleEffect(1 + phase * 0.8).opacity(0.45 * (1 - phase))
                    heart.scaleEffect(1 + 0.12 * max(0, 1 - phase * 5))  // the first fifth
                }
            }
        } else {
            heart
        }
    }

    private var heart: some View {
        Image("icon-heart-fill").renderingMode(.template).resizable().frame(width: side, height: side)
    }
}

/// Current or Next: a card tinted by its stage's colour (a rest grey). Current is large, with
/// a strip of what's left along its foot; tapped, it opens how to do it. A rest, though it opens
/// the same, wears no question mark: there is nothing to do in it.
private struct StagePanel<Inside: View>: View {
    let label: String
    let tone: String
    var status = ""  // beside the label: Rest, Paused, a phase
    var left: Double? = nil
    var length: Double = 1
    var large = false
    var open: (() -> Void)? = nil
    var marked = true
    var ticks: Int? = nil  // the sets logged: each one more is ticked
    @ViewBuilder let inside: Inside
    @Environment(\.playerScale) private var scale

    var body: some View {
        if let open {
            Button(action: open) { card }.buttonStyle(Pressed())
        } else {
            card
        }
    }

    private var card: some View {
        let colour = Color.tone(tone)
        return VStack(alignment: .leading, spacing: large ? 8 : 3) {
            HStack(spacing: 8) {
                Text(label.uppercased()).font(.ember(0.75 * scale, 700)).tracking(1)
                    .foregroundStyle(Color.muted)
                if !status.isEmpty {
                    Text(status.uppercased()).font(.ember(0.75 * scale, 700)).tracking(1)
                        .foregroundStyle(Color.text)
                }
                Spacer()
                if open != nil && marked { HowMark(colour: colour) }
            }
            inside
        }
        .foregroundStyle(Color.text)
        .padding(.horizontal, 16 * scale).padding(.vertical, 12 * scale)
        // Every card keeps its place and size as the workout moves on: Current takes the room
        // there is, Next a fixed height.
        .frame(maxWidth: .infinity, alignment: .topLeading)
        .frame(height: large ? nil : 92 * scale, alignment: .topLeading)
        .frame(maxHeight: large ? .infinity : nil, alignment: .topLeading)
        .background(colour.opacity(0.16), in: RoundedRectangle(cornerRadius: Measure.radius))
        .overlay(alignment: .bottom) {
            if let left {
                GeometryReader { box in
                    let width = box.size.width * max(0, min(1, left / max(1, length)))
                    colour.frame(width: width, height: Measure.countdown)
                        .animation(.linear(duration: Player.tickSeconds), value: width)
                        .frame(maxHeight: .infinity, alignment: .bottom)
                }
            }
        }
        .overlay { if let ticks { SetTick(count: ticks) } }
        .clipShape(RoundedRectangle(cornerRadius: Measure.radius))
    }
}

/// A set done: a tick springs up in the middle of Current and fades. A set taken back shows none.
private struct SetTick: View {
    let count: Int
    @State private var shown = false
    @State private var latest = 0
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        Image(systemName: "checkmark.circle.fill")
            .font(.system(size: 84, weight: .bold))
            .symbolRenderingMode(.palette)
            .foregroundStyle(Color.onAccent, Color.accent)
            .scaleEffect(shown || still ? 1 : 0.6)
            .opacity(shown ? 1 : 0)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
            .onChange(of: count) { before, now in
                guard now > before else { return }
                latest += 1
                let mine = latest
                withAnimation(still ? nil : .spring(duration: 0.25, bounce: 0.45)) { shown = true }
                Task {
                    try? await Task.sleep(for: .seconds(0.55))
                    guard mine == latest else { return }
                    withAnimation(still ? nil : .easeOut(duration: 0.25)) { shown = false }
                }
            }
    }
}

/// Current's question mark: Ember's, bold, on a disc of the stage's colour, sitting in the
/// label's line without making it taller.
private struct HowMark: View {
    let colour: Color
    @Environment(\.playerScale) private var scale

    var body: some View {
        Text("?").font(.ember(0.9 * scale, 700))
            .foregroundStyle(Color.text)
            .frame(width: 26 * scale, height: 26 * scale)
            .background(colour.opacity(0.32), in: Circle())
            .padding(.vertical, -6 * scale)
            .accessibilityLabel("How to do it")
    }
}

/// A part's or a set's words, and its clock: the words give way, the clock is never cut.
private struct PartWords: View {
    let title: String
    var detail = ""
    var count = ""
    var clock: String? = nil
    var large = false
    @Environment(\.horizontalSizeClass) private var size
    @Environment(\.playerScale) private var scale

    var body: some View {
        // An iPad's Current has room to spare: its clock, twice the size, in the middle of it.
        if large && size == .regular, let clock {
            VStack(alignment: .leading, spacing: 0) {
                words.frame(maxWidth: .infinity, alignment: .leading)
                Spacer(minLength: 8)
                Text(clock).font(.emberDisplay(6.4).monospacedDigit())
                    .lineLimit(1).fixedSize()
                    .rolling(clock, down: true)
                    .frame(maxWidth: .infinity)
                Spacer(minLength: 8)
            }
            .frame(maxHeight: .infinity)
        } else {
            HStack(alignment: .top, spacing: 10) {
                words
                Spacer(minLength: 8)
                if let clock {
                    Text(clock).font(.emberDisplay(large ? 3.2 : 1.3 * scale).monospacedDigit())
                        .lineLimit(1).fixedSize()
                        .rolling(clock, down: true, on: large)
                }
            }
        }
    }

    private var words: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.emberDisplay((large ? 1.6 : 1.15) * scale)).lineLimit(1)
                .minimumScaleFactor(0.6)
            if !detail.isEmpty {
                Text(detail).font(large ? .emberDisplay(1.2 * scale) : .ember(0.9 * scale, 600))
                    .lineLimit(1).minimumScaleFactor(0.6)
            }
            if !count.isEmpty {
                Text(count).font(.ember(0.85 * scale)).foregroundStyle(Color.muted).lineLimit(1)
            }
        }
    }
}

/// The −/+ for what the set is done with: weight and reps, or level, watts, speed and incline.
/// Guided and Timed both log what these say.
private struct Adjust: View {
    let player: Player
    let item: SessionItem
    var timed = false
    var step: TimelinePart? = nil  // Timed's part now: a step of a stretch has its own setting

    var body: some View {
        let chosen = player.choice(for: item, at: step)
        VStack(spacing: 8) {  // one above the other: each its full width
            if item.kind == "cardio" {
                if !item.levels.isEmpty {
                    let level = Int(chosen.load)
                    Stepper(value: item.levels.indices.contains(level - 1) ? item.levels[level - 1] : "",
                            small: item.intervals ? "level, hard parts" : "level",
                            less: { player.moveLevel(item, by: -1) },
                            more: { player.moveLevel(item, by: 1) })
                }
                if let pace = item.pace {
                    if pace.unit == "watts" {
                        Stepper(value: "\(Int(chosen.load)) W",
                                small: item.intervals ? "hard parts" : "average",
                                less: { player.movePace(item, by: -1) },
                                more: { player.movePace(item, by: 1) })
                    } else {
                        Stepper(value: chosen.load > 0 ? String(format: "%.1f", chosen.load) : "–",
                                small: chosen.load > 0 ? "mph" : "own pace",
                                less: { player.movePace(item, by: -1) },
                                more: { player.movePace(item, by: 1) })
                        Stepper(value: String(Int(chosen.incline)), small: "incline",
                                less: { player.moveIncline(item, by: -1) },
                                more: { player.moveIncline(item, by: 1) })
                    }
                }
            } else {
                if item.kind == "load" || ((item.timed ?? 0) > 0 && chosen.load > 0) {
                    Stepper(value: pounds(chosen.load),
                            small: item.dumbbells == 2 ? "each dumbbell" : "one dumbbell",
                            less: { player.moveLoad(item, by: -1) },
                            more: { player.moveLoad(item, by: 1) })
                }
                if !(timed && item.kind == "time") {  // Timed's clock sets a hold's seconds
                    let seconds = item.kind == "time"
                    Stepper(value: String(chosen.amount), small: seconds ? "seconds" : "reps",
                            less: { player.moveAmount(item, by: seconds ? -5 : -1) },
                            more: { player.moveAmount(item, by: seconds ? 5 : 1) })
                }
            }
        }
    }
}

/// A − value + stepper, across the card.
private struct Stepper: View {
    let value: String
    let small: String
    let less: () -> Void
    let more: () -> Void
    @Environment(\.playerScale) private var scale

    var body: some View {
        HStack(spacing: 4) {
            button("−", "Less", less)
            VStack(spacing: 0) {
                Text(value).font(.emberDisplay(1.9 * scale).monospacedDigit()).lineLimit(1)
                    .minimumScaleFactor(0.5)
                Text(small).font(.ember(0.8 * scale)).foregroundStyle(Color.muted).lineLimit(1)
            }
            .frame(maxWidth: .infinity)
            button("+", "More", more)
        }
        .foregroundStyle(Color.text)
        .accessibilityElement(children: .contain)
        .accessibilityLabel("\(small) \(value)")
    }

    private func button(_ sign: String, _ name: String, _ act: @escaping () -> Void) -> some View {
        Button(action: act) {
            Text(sign).font(.ember(1.5 * scale, 600))
                .frame(width: 72 * scale, height: 56 * scale)
                .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.control))
                .overlay(RoundedRectangle(cornerRadius: Measure.control)
                    .strokeBorder(Color.border))
        }
        .buttonStyle(Pressed())
        .accessibilityLabel(name)
    }
}

nonisolated func clock_(_ seconds: Double) -> String {
    let whole = max(0, Int(seconds.rounded(.up)))
    return "\(whole / 60):" + String(format: "%02d", whole % 60)
}

/// A part's stage colour: work by its exercise's stage, a rest or a change grey.
private func tone(_ part: TimelinePart?, _ item: SessionItem?) -> String {
    part?.kind == "work" ? item?.tone ?? "lifting" : "rest"
}

/// Current's colour: a hard part's is flat out, whatever its stage's.
private func currentTone(_ part: TimelinePart?, _ item: SessionItem?) -> String {
    part?.hard == true ? "flatout" : tone(part, item)
}

// Timed ----------------------------------------------------------------------------------

private struct TimedPlay: View {
    let player: Player
    @Binding var how: SessionItem?
    let step: (Player.Move) -> Void

    var body: some View {
        let timeline = player.session.timeline
        let at = player.timedAt
        let place = at?.place ?? 0
        let part = at?.part ?? timeline.first
        let item = player.item(of: part)
        let next = timeline.indices.contains(place + 1) ? timeline[place + 1] : nil
        VStack(spacing: 8) {
            if let part {
                let left = at?.left ?? Double(part.seconds)
                StagePanel(label: "Current", tone: currentTone(part, item),
                           status: player.run?.paused != nil ? "Paused" : "",
                           left: left, length: Double(part.seconds), large: true,
                           open: item?.how != nil ? { how = item } : nil,
                           marked: part.kind != "rest", ticks: player.session.sets.count) {
                    PartWords(title: part.kind == "work" ? part.name : part.label,
                          detail: part.kind == "change" ? part.name : part.detail,
                          count: part.count, clock: clock_(left), large: true)
                    Spacer(minLength: 0)
                    if part.kind == "work", let item {
                        Adjust(player: player, item: item, timed: true, step: part)
                    } else if let asked = player.effortAsked(at: place) {
                        EffortButtons(player: player, item: asked, named: true)
                    }
                }
            }
            if let next {
                let nextItem = player.item(of: next)
                StagePanel(label: "Next", tone: tone(next, nextItem)) {
                    // Only the next part: a rest's or a change's words would name the one after.
                    PartWords(title: next.kind == "work" ? next.name : next.label,
                          detail: next.kind == "work" ? next.detail : "",
                          clock: clock_(Double(next.seconds)))
                }
            } else {
                StagePanel(label: "Next", tone: "rest") { PartWords(title: "Done") }
            }
            timedControls(tone: tone(part, item))
        }
    }

    private func timedControls(tone: String) -> some View {
        let started = player.run != nil
        let playing = started && player.run?.paused == nil
        let gone = max(0, player.runSeconds - Double(player.readySeconds))
        return Controls(
            back: Control("backward.end.fill", "Back", enabled: started) { step(.back) },
            centre: Control(playing ? "pause.fill" : "play.fill", playing ? "Pause" : "Play") {
                if !started { player.startRun() }
                else if playing { player.pauseRun() }
                else { player.resumeRun() }
            },
            forward: Control("forward.end.fill", "Skip", enabled: started) { step(.next) },
            share: player.length > 0 ? gone / Double(player.length) : 0,
            left: clock_(gone), right: clock_(Double(player.length)), tone: tone, player: player)
    }
}

// Guided ---------------------------------------------------------------------------------

private struct GuidedPlay: View {
    let player: Player
    let item: SessionItem
    @Binding var how: SessionItem?
    let step: (Player.Move) -> Void

    var body: some View {
        if let looked = player.looked {
            lookedBack(looked.set, looked.item)
        } else {
            underWay
        }
    }

    private var resting: Bool {
        (player.rest?.left(at: player.now) ?? 0) > 0 && player.held == nil
    }

    // A set done, looked back at: as logged, its steppers saving it again; the part under way
    // below as Now, its clock running.
    private func lookedBack(_ set: LoggedSet, _ was: SessionItem) -> some View {
        let clock = clockShown
        let timedSet = was.kind == "cardio" || was.kind == "time"
        return VStack(spacing: 8) {
            StagePanel(label: "Current", tone: was.tone, status: "Done", large: true,
                       open: { how = was }) {
                PartWords(title: was.name,
                          detail: was.kind == "cardio" ? "Done"
                            : "Set \(set.n + 1) of \(was.sets.count) · done",
                          clock: timedSet ? clock_(Double(set.amount)) : nil, large: true)
                Spacer(minLength: 0)
                Adjust(player: player, item: was)
            }
            StagePanel(label: "Now", tone: resting ? "rest" : item.tone) {
                PartWords(title: resting ? "Rest" : item.name, clock: clock.words)
            }
            controls
        }
    }

    private var underWay: some View {
        let done = player.sets(of: item).count
        let resting = self.resting
        let clock = clockShown
        return VStack(spacing: 8) {
            // A rest is a part of its own, as in Timed: grey, its clock, nothing to set.
            StagePanel(label: "Current", tone: resting ? "rest" : guidedTone,
                       status: resting ? "" : status(resting),
                       left: clock.left, length: clock.length, large: true,
                       open: { how = item }, marked: !resting,
                       ticks: player.session.sets.count) {
                PartWords(title: resting ? "Rest" : item.name,
                      detail: resting ? "" : item.kind == "cardio" ? (item.cue ?? "")
                        : "Set \(min(done + 1, item.sets.count)) of \(item.sets.count)",
                      count: resting || item.kind == "cardio" ? "" : extra,
                      clock: clock.words, large: true)
                Spacer(minLength: 0)
                if player.needsEffort(item) {
                    EffortButtons(player: player, item: item)
                } else if !resting {
                    Adjust(player: player, item: item)
                }
            }
            let timeline = player.session.timeline
            if let place = player.guidedPlace, timeline.indices.contains(place + 1) {
                // The part straight after this one, as Timed shows it: after a set, its rest.
                let next = timeline[place + 1]
                StagePanel(label: "Next", tone: tone(next, player.item(of: next))) {
                    PartWords(title: next.kind == "work" ? next.name : next.label,
                              detail: next.kind == "work" ? next.detail : "",
                              clock: clock_(Double(next.seconds)))
                }
            } else {
                StagePanel(label: "Next", tone: "rest") { PartWords(title: "Done") }
            }
            controls
        }
    }

    // What the clock says: a hold's or a block's time, else a rest running (the one after the
    // exercise before too: a block's or a hold's own time then would read as the rest's), else
    // the block's or the hold's time to come, else nothing.
    private var clockShown: (words: String?, left: Double?, length: Double) {
        if let held = player.held, held.key == item.key {
            if player.hasParts(item), let at = player.phase(item) {
                return (clock_(at.left), at.left, Double(at.part.seconds))
            }
            let left = max(0, held.left(at: player.now))
            return (clock_(left), left, held.length)
        }
        if let rest = player.rest, player.held == nil, rest.left(at: player.now) > 0 {
            let left = rest.left(at: player.now)
            return (clock_(left), left, rest.length)
        }
        if item.kind == "cardio" { return (clock_(Double(item.target[0].amount)), nil, 1) }
        if item.kind == "time" {
            return (clock_(Double(player.choice(for: item).amount)), nil, 1)
        }
        return (nil, nil, 1)
    }

    /// A block's hard phase is flat out, whatever the block's own colour.
    private var guidedTone: String {
        guard player.hasParts(item), let at = player.phase(item) else { return item.tone }
        return currentTone(at.part, item)
    }

    private func status(_ resting: Bool) -> String {
        if player.held?.paused != nil { return "Paused" }
        if let held = player.held, held.key == item.key, player.hasParts(item),
           let at = player.phase(item) { return at.part.label }
        if item.kind == "cardio" || item.kind == "time" { return "" }
        return resting ? "Rest" : ""
    }

    private var extra: String {
        let pair = item.dumbbells == 2 ? "Two dumbbells" : item.dumbbells == 1 ? "One dumbbell" : ""
        return [pair, item.perSide == true ? "Each side" : "",
                item.last.map { $0.isEmpty ? "" : "last time \($0)" } ?? ""]
            .filter { !$0.isEmpty }.joined(separator: " · ")
    }

    // The controls as Timed's: back, play or pause, next; the sets done along the foot.
    private var controls: some View {
        let started = player.run != nil
        let playing = started && player.run?.paused == nil
        let total = player.session.items.reduce(0) { $0 + $1.sets.count }
        let done = min(total, player.session.sets.count)
        return Controls(
            back: Control("backward.end.fill", "Back", enabled: started) { step(.back) },
            centre: Control(playing ? "pause.fill" : "play.fill", playing ? "Pause" : "Play") {
                player.playGuided()
            },
            forward: Control("forward.end.fill", "Next", enabled: started) { step(.next) },
            share: total > 0 ? Double(done) / Double(total) : 0,
            left: "\(done) of \(total) sets", right: "", tone: item.tone, player: player)
    }
}

/// After an exercise's last set: how many more could have been done. It decides what's next.
/// Named where the exercise isn't on the card: Timed's rest after it, and the finish.
private struct EffortButtons: View {
    let player: Player
    let item: SessionItem
    var named = false
    @Environment(\.playerScale) private var scale

    var body: some View {
        let answered = player.state(of: item).rir
        VStack(alignment: .leading, spacing: 6) {
            if named {
                Text(item.name).font(.ember(0.85 * scale, 700)).foregroundStyle(Color.muted)
            }
            Text("How many more could you have done?").font(.ember(scale, 700))
            HStack(spacing: 6) {
                ForEach(0..<5) { left in
                    let chosen = answered == left
                    Button { player.answerEffort(item, left) } label: {
                        Text(left == 4 ? "4+" : String(left)).font(.emberDisplay(1.4 * scale))
                            .foregroundStyle(chosen ? Color.onAccent : Color.text)
                            .frame(maxWidth: .infinity, minHeight: 52 * scale)
                            .background(chosen ? Color.accent : Color.surface,
                                        in: RoundedRectangle(cornerRadius: Measure.control))
                            .overlay(RoundedRectangle(cornerRadius: Measure.control)
                                .strokeBorder(Color.border))
                    }
                    .buttonStyle(Pressed())
                }
            }
        }
    }
}

// The controls ---------------------------------------------------------------------------

private struct Control {
    let symbol: String
    let name: String
    var enabled = true
    let act: () -> Void

    init(_ symbol: String, _ name: String, enabled: Bool = true, act: @escaping () -> Void) {
        self.symbol = symbol
        self.name = name
        self.enabled = enabled
        self.act = act
    }
}

/// The workout's controls, in the music strip's manner: back, the middle one, forward, and
/// the whole workout's progress along the foot in the stage's colour.
private struct Controls: View {
    let back: Control
    let centre: Control
    let forward: Control
    let share: Double
    let left: String
    let right: String
    let tone: String
    let player: Player
    @Environment(\.playerScale) private var scale

    var body: some View {
        VStack(spacing: 6) {
            HStack(spacing: 0) {
                button(back, size: 24 * scale)
                button(centre, size: 34 * scale)
                button(forward, size: 24 * scale)
            }
            // For a few seconds after ⏮ or ⏭, what it did and Undo, in the same line's room.
            HStack {
                if let done = player.undoable {
                    Text(done.words).foregroundStyle(Color.text).lineLimit(1)
                    Spacer()
                    Button("Undo", action: player.takeBack)
                        .font(.ember(0.8 * scale, 700)).foregroundStyle(Color.accent)
                        .padding(.vertical, 14).padding(.leading, 20)
                        .contentShape(Rectangle())
                        .padding(.vertical, -14)  // a finger's room, the line's height
                        .buttonStyle(.plain)
                } else {
                    Text(left).monospacedDigit()
                    Spacer()
                    Text(right).monospacedDigit()
                }
            }
            .font(.ember(0.8 * scale)).foregroundStyle(Color.muted)
            GeometryReader { box in
                ZStack(alignment: .leading) {
                    Capsule().fill(Color.border)
                    Capsule().fill(Color.tone(tone))
                        .frame(width: box.size.width * max(0, min(1, share)))
                        .animation(.linear(duration: Player.tickSeconds), value: share)
                }
            }
            .frame(height: 4)
        }
        .padding(.horizontal, 14).padding(.top, 6).padding(.bottom, 12)
        .background(Color.surface, in: RoundedRectangle(cornerRadius: Measure.radius))
        .overlay(RoundedRectangle(cornerRadius: Measure.radius).strokeBorder(Color.border))
    }

    private func button(_ control: Control, size: CGFloat) -> some View {
        Button(action: control.act) {
            Image(systemName: control.symbol).font(.system(size: size, weight: .semibold))
                .frame(maxWidth: .infinity, minHeight: 54 * scale)
                .foregroundStyle(Color.text)
        }
        .buttonStyle(Pressed())
        .disabled(!control.enabled)
        .accessibilityLabel(control.name)
    }
}

/// A press seen: a button dims and settles a touch, quickly; still, where the phone asks.
struct Pressed: ButtonStyle {
    @Environment(\.accessibilityReduceMotion) private var still
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .opacity(enabled ? (configuration.isPressed ? 0.6 : 1) : 0.35)
            .scaleEffect(configuration.isPressed && !still ? 0.97 : 1)
            .animation(still ? nil : .easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

/// The big button, in the stage's colour.
private struct Big: ButtonStyle {
    let tone: String
    var filled = true
    @Environment(\.playerScale) private var scale

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.ember(1.2 * scale, 700))
            .frame(maxWidth: .infinity, minHeight: 64 * scale)
            .foregroundStyle(filled ? Color.onTone : Color.text)
            .background(filled ? Color.tone(tone) : Color.surface,
                        in: RoundedRectangle(cornerRadius: Measure.radius))
            .overlay(RoundedRectangle(cornerRadius: Measure.radius)
                .strokeBorder(filled ? Color.clear : Color.border))
            .brightness(configuration.isPressed ? -0.06 : 0)
    }
}

/// All done: what was done, and Finish; one made today can be saved by a name first.
private struct Finish: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var still
    let player: Player
    @State private var keep = false
    @State private var name = ""
    @State private var counted = false
    @State private var minutes = 0
    @State private var kcal: Int?  // as All done showed: the count goes on, the finish says it once

    var body: some View {
        let done = player.session.items.filter { !player.sets(of: $0).isEmpty }
        VStack(spacing: 10) {
            Text(done.isEmpty ? "Nothing logged" : "All done").font(.emberDisplay(1.55))
                .background { if !done.isEmpty && !still { Burst().frame(width: 360, height: 360) } }
                .frame(maxWidth: .infinity, alignment: .leading)
                .zIndex(1)  // the burst flies over the panels below
            if !done.isEmpty {
                Panel {
                    HStack(spacing: 0) {
                        if minutes > 0 { tally(minutes, "min") }
                        tally(player.session.sets.count, "sets")
                        if let kcal { tally(kcal, "≈ kcal") }
                    }
                    .padding(.vertical, 12)
                }
            }
            RowsPanel {
                ForEach(player.session.items) { item in
                    let sets = player.sets(of: item)
                    HStack {
                        Text(item.name).font(.emberBody(700))
                        Spacer()
                        Text(sets.isEmpty ? "skipped" : item.kind == "cardio"
                             ? "\(max(1, sets[0].amount / 60)) min"
                             : sets.map { String($0.amount) }.joined(separator: "-"))
                            .font(.emberDisplay(1.1).monospacedDigit())
                    }
                    .padding(.horizontal, 14).frame(minHeight: 52)
                }
            }
            Spacer(minLength: 0)
            if let asked = player.effortsUnanswered.first {  // after the last set, no rest asked it
                Panel {
                    EffortButtons(player: player, item: asked, named: true).padding(14)
                }
            }
            if model.today?.made == true {
                Panel {
                    VStack(alignment: .leading, spacing: 6) {
                        CheckRow(words: "Save it among my workouts", on: keep) { keep.toggle() }
                        if keep {
                            TextField("Workout name", text: $name).font(.ember(1)).boxed()
                        }
                    }
                    .padding(.horizontal, 14).padding(.vertical, 6)
                }
            }
            Button("Finish") {
                Task {
                    if keep {  // saved first: once finished, today's pick has done its work
                        _ = await model.choose("/api/save", Named(name: name))
                    }
                    await player.finish()
                }
            }
            .buttonStyle(Big(tone: "cooldown"))
        }
        .onAppear {
            name = player.session.title
            // Timed played its whole length; Guided took as long as it took.
            let seconds = player.session.style == "timed" ? Double(player.length)
                : player.runSeconds - Double(player.readySeconds)
            minutes = Int((seconds / 60).rounded())
            kcal = model.kcal
            player.celebrate()
            withAnimation(still ? nil : .easeOut(duration: 0.9)) { counted = true }
        }
    }

    private func tally(_ value: Int, _ unit: String) -> some View {
        VStack(spacing: 2) {
            Counting(value: counted ? Double(value) : 0)
                .font(.emberDisplay(2).monospacedDigit()).foregroundStyle(Color.text)
            Text(unit).font(.ember(0.8, 700)).foregroundStyle(Color.muted)
        }
        .frame(maxWidth: .infinity)
    }
}

/// A whole number counting up to its value as it animates.
private struct Counting: View, Animatable {
    var value: Double
    var animatableData: Double {
        get { value }
        set { value = newValue }
    }

    var body: some View { Text(String(Int(value.rounded()))) }
}

/// The finish's burst: the stages' colours flying out from the middle and fading, once.
private struct Burst: View {
    @State private var start = Date.now
    @State private var over = false
    private static let length = 1.2
    private static let colours: [Color] = [.lifting, .warmup, .flatout, .steady, .cooldown]

    var body: some View {
        TimelineView(.animation(paused: over)) { context in
            let gone = min(1, context.date.timeIntervalSince(start) / Self.length)
            Canvas { canvas, size in
                guard gone < 1 else { return }
                let middle = CGPoint(x: size.width / 2, y: size.height / 2)
                let travel = 1 - pow(1 - gone, 3)  // fast out, settling
                for spark in 0..<30 {
                    let angle = Double(spark) / 30 * 2 * .pi + Double(spark % 3) * 0.13
                    let reach = (110 + Double(spark * 37 % 70)) * travel
                    let side = 9 * (1 - gone * 0.6)
                    let at = CGPoint(x: middle.x + cos(angle) * reach - side / 2,
                                     y: middle.y + sin(angle) * reach - side / 2)
                    canvas.opacity = 1 - gone * gone
                    canvas.fill(Path(roundedRect: CGRect(origin: at, size: CGSize(width: side, height: side)),
                                     cornerRadius: side / 3),
                                with: .color(Self.colours[spark % Self.colours.count]))
                }
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .task {
            try? await Task.sleep(for: .seconds(Self.length + 0.1))
            over = true
        }
    }
}

/// How to do it: the guide's steps, what to watch for, and its photos. In Guided, the exercise
/// can be swapped from here; skipping is ⏭'s.
private struct HowSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let item: SessionItem
    let player: Player?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(item.how?.photos ?? [], id: \.self) { path in
                        SignedImage(path: path, token: model.token)
                            .clipShape(RoundedRectangle(cornerRadius: 12))
                    }
                    ForEach(Array((item.how?.steps ?? []).enumerated()), id: \.offset) { n, step in
                        HStack(alignment: .top, spacing: 8) {
                            Text("\(n + 1).").font(.emberBody(700))
                            Text(step).font(.emberBody())
                        }
                    }
                    if let watch = item.how?.watch, !watch.isEmpty {
                        Text("\(Text("Watch for:").bold()) \(watch)").font(.emberBody())
                    } else if item.how != nil {
                        Text("From free-exercise-db: not checked by reps.").font(.ember(0.85))
                            .foregroundStyle(Color.muted)
                    }
                    if let why = item.why, !why.isEmpty {
                        Text(why).font(.ember(0.9)).foregroundStyle(Color.muted)
                    }
                    if let player, item.swappable && player.sets(of: item).isEmpty {
                        Button("Swap") {
                            Task {
                                await player.swap(item)
                                dismiss()
                            }
                        }
                        .buttonStyle(RepsButton())
                        .padding(.top, 8)
                    }
                }
                .foregroundStyle(Color.text)
                .padding(16)
            }
            .background(Color.page)
            .navigationTitle(item.name)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { Button("OK") { dismiss() } }
        }
    }
}

/// A photo from homehub, which asks for the sign-in.
struct SignedImage: View {
    let path: String
    let token: String?
    @State private var image: UIImage?

    var body: some View {
        Group {
            if let image {
                Image(uiImage: image).resizable().scaledToFit()
            } else {
                Color.surface2.frame(height: 180)
            }
        }
        .task {
            var asked = URLRequest(url: API.live.base.appending(path: String(path.drop { $0 == "/" })))
            if let token { asked.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
            if let (data, _) = try? await URLSession.shared.data(for: asked) {
                image = UIImage(data: data)
            }
        }
    }
}

/// Pounds, as the dial says them: "12.5 lb".
func pounds(_ load: Double) -> String { "\(load.formatted()) lb" }
