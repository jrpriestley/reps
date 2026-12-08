import Foundation
import Observation
import UIKit

/// A clock: a rest, a held block's time, or (Timed) the whole run. Kept on the phone, so a
/// workout survives the app closing.
nonisolated struct Clock: Codable, Equatable {
    var key: String? = nil  // a held block's item
    var until: Date
    var length: Double
    var paused: Double? = nil  // seconds left, while stopped
    var rung = false
    var ticked = 0  // the last of the final three seconds that ticked
    var part: Int? = nil  // in intervals, the part last shown

    func left(at now: Date) -> Double { paused ?? until.timeIntervalSince(now) }
}

nonisolated struct Run: Codable, Equatable {
    var start: Date
    var gap: Double = 0  // seconds paused, or skipped ahead (negative)
    var paused: Date? = nil
    var skipped: [Int] = []
    var ticked = 0
    var shown = -1  // the part last shown, to sound each change once
}

/// The weight, reps and machine settings on the steppers, for the set or block on screen.
nonisolated struct Choosing: Equatable {
    let id: String
    var load: Double
    var amount: Int
    var incline: Double
}

/// The workout player. Every change is kept on the phone first,
/// then sent; homehub counts each once, so losing the connection loses nothing.
@MainActor @Observable
final class Player {
    private(set) var session: SessionData
    private(set) var outbox: [SessionEvent] = []
    private(set) var now = Date.now
    /// How often the clocks move; a countdown's strip glides between, so it moves smoothly.
    static let tickSeconds = 0.1
    private(set) var offline = false
    var choosing: Choosing?
    private(set) var rest: Clock?
    private(set) var held: Clock?
    private(set) var run: Run?
    var justLogged: String?
    /// Shown to the person: what went wrong, or a word they should have.
    var told: (title: String, words: String)?
    let beeper: Beeper

    private let api = API.live
    private let token: String?
    private let leave: () -> Void
    private var sending = false
    private var loops: [Task<Void, Never>] = []

    static let sendEvery: Duration = .seconds(4)
    static let nearSeconds = 10.0
    static let lastSeconds = 3.0

    init(_ session: SessionData, token: String?, leave: @escaping () -> Void) {
        self.session = session
        self.token = token
        self.leave = leave
        beeper = Beeper(level: session.sounds)
        outbox = kept("outbox") ?? []
        outbox.forEach(applyLocally)
        rest = kept("rest")
        held = kept("held")
        run = kept("run")
        if held?.paused == nil {
            markResumed()  // nothing was stopped part way, so it goes on from here
        }
    }

    func begin() {
        UIApplication.shared.isIdleTimerDisabled = session.awake
        loops = [
            Task { [weak self] in
                while !Task.isCancelled {
                    self?.tick()
                    try? await Task.sleep(for: .seconds(Self.tickSeconds))
                }
            },
            Task { [weak self] in
                while !Task.isCancelled {
                    await self?.send()
                    try? await Task.sleep(for: Self.sendEvery)
                }
            },
        ]
    }

    func end() {
        loops.forEach { $0.cancel() }
        UIApplication.shared.isIdleTimerDisabled = false
    }

    // Kept on the phone ---------------------------------------------------------

    private func storeKey(_ name: String) -> String { "reps-\(name)-\(session.id)" }

    private func keep(_ name: String, _ value: some Encodable) {
        UserDefaults.standard.set(try? JSONEncoder().encode(value), forKey: storeKey(name))
    }

    private func kept<Value: Decodable>(_ name: String) -> Value? {
        guard let data = UserDefaults.standard.data(forKey: storeKey(name)) else { return nil }
        return try? JSONDecoder().decode(Value.self, from: data)
    }

    private func forget() {
        for name in ["outbox", "rest", "held", "run"] {
            UserDefaults.standard.removeObject(forKey: storeKey(name))
        }
    }

    @discardableResult
    func record(_ event: SessionEvent) -> SessionEvent {
        recorded?.append(event)
        outbox.append(event)
        keep("outbox", outbox)
        applyLocally(event)
        Task { await send() }
        return event
    }

    private func applyLocally(_ event: SessionEvent) {
        let item = event.item ?? ""
        switch event.type {
        case "set" where !session.sets.contains { $0.cid == event.cid }:
            session.sets.append(LoggedSet(cid: event.cid, item: item, n: event.n ?? 0,
                                          load: event.load ?? 0, amount: event.amount ?? 0,
                                          incline: event.incline))
        case "unset":
            session.sets.removeAll { $0.cid == event.target }
            session.states[item, default: ItemState()].rir = nil
        case "rir": session.states[item, default: ItemState()].rir = event.value
        case "unrir": session.states[item, default: ItemState()].rir = nil
        case "skip": session.states[item, default: ItemState()].skipped = 1
        case "unskip": session.states[item, default: ItemState()].skipped = 0
        case "hurt": session.states[item, default: ItemState()].hurt = 1
        case "pause", "resume": session.paused = event.type == "pause"
        default: break
        }
    }

    /// Send what's waiting. A refused one is set aside rather than hold up the rest.
    func send() async {
        guard !sending, !outbox.isEmpty else { return }
        sending = true
        defer { sending = false }
        let batch = Array(outbox.prefix(50))
        do {
            let answer: Kept = try await api.post(
                "/api/events", EventBatch(session: session.id, events: batch), token: token)
            offline = false
            let gone = Set(answer.kept)
            outbox.removeAll { gone.contains($0.cid) }
            keep("outbox", outbox)
        } catch Problem.refused {
            // One homehub won't take: send singly to find it and let it go. Only a refusal
            // lets an event go; one that couldn't get through waits for the next send.
            for event in batch {
                do {
                    let _: Kept = try await api.post(
                        "/api/events", EventBatch(session: session.id, events: [event]),
                        token: token)
                    outbox.removeAll { $0.cid == event.cid }
                } catch Problem.refused {
                    outbox.removeAll { $0.cid == event.cid }
                } catch {
                    offline = true
                    break
                }
            }
            keep("outbox", outbox)
        } catch {
            offline = true  // sent again shortly
        }
    }

    var unsent: Int { outbox.count }

    // What's done -------------------------------------------------------------

    func sets(of item: SessionItem) -> [LoggedSet] {
        session.sets.filter { $0.item == item.key }.sorted { $0.n < $1.n }
    }

    func state(of item: SessionItem) -> ItemState { session.states[item.key] ?? ItemState() }

    func needsEffort(_ item: SessionItem) -> Bool {
        item.kind != "cardio" && sets(of: item).count >= item.sets.count && state(of: item).rir == nil
    }

    /// Whether its effort moves the weight next time: a timed circuit's seconds and a machine's
    /// minutes say nothing of it.
    func asksEffort(_ item: SessionItem) -> Bool {
        item.kind != "cardio" && (item.timed ?? 0) == 0
    }

    /// Timed: the exercise a rest asks the effort of, as the rest straight after its last set.
    /// It stays to be changed until the rest is over.
    func effortAsked(at place: Int) -> SessionItem? {
        let timeline = session.timeline
        guard timeline.indices.contains(place), timeline[place].kind != "work",
              let last = timeline[..<place].lastIndex(where: { $0.kind == "work" }),
              timeline[last].log?.last == true, let item = item(of: timeline[last]),
              asksEffort(item), sets(of: item).count >= item.sets.count
        else { return nil }
        return item
    }

    /// The efforts not answered, of exercises all done: the finish asks them before it goes.
    var effortsUnanswered: [SessionItem] {
        session.items.filter { asksEffort($0) && needsEffort($0) }
    }

    func isDone(_ item: SessionItem) -> Bool {
        let state = state(of: item)
        if (state.skipped ?? 0) > 0 || (state.hurt ?? 0) > 0 { return true }
        return sets(of: item).count >= item.sets.count && !needsEffort(item)
    }

    var current: SessionItem? { session.items.first { !isDone($0) } }

    /// The exercise a part of the timeline belongs to; none for a rest or a change.
    func item(of part: TimelinePart?) -> SessionItem? {
        session.items.first { $0.key == part?.item }
    }

    // Guided: one set at a time -------------------------------------------------

    /// The steppers for the set on screen: a weight changed on one set stays for the rest.
    /// Only reads: it's asked while the screen is drawn, and a change then would draw it
    /// again, endlessly. The steppers' moves keep what they change in ``choosing``.
    func choice(for item: SessionItem) -> Choosing {
        if let looked, looked.item.key == item.key {
            let set = looked.set
            return Choosing(id: "seen-\(set.cid)", load: set.load, amount: set.amount,
                            incline: set.incline ?? 0)
        }
        let number = sets(of: item).count
        let id = item.kind == "cardio" ? item.key : "\(item.key)-\(number)"
        if let choosing, choosing.id == id { return choosing }
        if item.kind == "cardio" {
            return Choosing(id: id, load: item.target[0].load, amount: 0,
                            incline: item.incline ?? 0)
        }
        let target = item.target[min(number, item.sets.count - 1)]
        var load = target.load
        if item.kind == "load", let before = sets(of: item).last, number > 0,
           before.load != item.target[number - 1].load {
            load = before.load
        }
        return Choosing(id: id, load: load, amount: target.amount, incline: 0)
    }

    /// A step of a stretch is done at its own setting, moved as far as the steppers have moved
    /// the stretch's: harder by one on one step is harder by one on the rest.
    func choice(for item: SessionItem, at step: TimelinePart?) -> Choosing {
        var chosen = choice(for: item)
        guard let setting = step?.setting, looked == nil else { return chosen }
        let usual = item.target[0].load
        if !item.levels.isEmpty {
            chosen.load = max(1, min(Double(item.levels.count), setting.load + chosen.load - usual))
        } else if let pace = item.pace, !pace.loads.isEmpty {
            let nearest = { (load: Double) in
                pace.loads.indices.min { abs(pace.loads[$0] - load) < abs(pace.loads[$1] - load) }!
            }
            let place = nearest(setting.load) + nearest(chosen.load) - nearest(usual)
            chosen.load = pace.loads[max(0, min(pace.loads.count - 1, place))]
            let incline = setting.incline + chosen.incline - (item.incline ?? 0)
            chosen.incline = max(0, min(steepest(item, chosen.load), incline))
        }
        return chosen
    }

    func moveLoad(_ item: SessionItem, by step: Int) {
        var chosen = choice(for: item)
        guard let place = item.loads.firstIndex(of: chosen.load),
              item.loads.indices.contains(place + step) else { return }
        chosen.load = item.loads[place + step]
        put(chosen, item)
    }

    func moveLevel(_ item: SessionItem, by step: Int) {
        var chosen = choice(for: item)
        chosen.load = max(1, min(Double(item.levels.count), chosen.load + Double(step)))
        put(chosen, item)
    }

    func movePace(_ item: SessionItem, by step: Int) {
        guard let pace = item.pace else { return }
        var chosen = choice(for: item)
        let place = max(0, min(pace.loads.count - 1,
                               (pace.loads.firstIndex(of: chosen.load) ?? 0) + step))
        chosen.load = pace.loads[place]
        chosen.incline = min(chosen.incline, steepest(item, chosen.load))
        put(chosen, item)
    }

    func moveIncline(_ item: SessionItem, by step: Int) {
        var chosen = choice(for: item)
        chosen.incline = max(0, min(steepest(item, chosen.load), chosen.incline + Double(step)))
        put(chosen, item)
    }

    /// A stepper's change: to the set on screen, or, on a set looked back at, saved to it.
    private func put(_ chosen: Choosing, _ item: SessionItem) {
        if let looked, looked.item.key == item.key {
            relog(looked.set, item, chosen)
        } else {
            choosing = chosen
        }
    }

    /// The faster, the less steep the treadmill may be.
    func steepest(_ item: SessionItem, _ load: Double) -> Double {
        guard let pace = item.pace, let place = pace.loads.firstIndex(of: load) else { return 0 }
        return pace.steepest?[place] ?? 0
    }

    func moveAmount(_ item: SessionItem, by step: Int) {
        var chosen = choice(for: item)
        chosen.amount = max(1, chosen.amount + step)
        put(chosen, item)
    }

    func logSet(_ item: SessionItem) {
        let chosen = choice(for: item)
        passed.removeAll()  // from here, ⏮ looks back at the set
        stopHold()
        let number = (sets(of: item).last?.n).map { $0 + 1 } ?? 0
        record(SessionEvent(type: "set", item: item.key, n: number, load: chosen.load,
                            amount: chosen.amount, incline: 0))
        startRest(item.rest)
        beeper.play(.log)
        justLogged = item.key
        choosing = nil
    }

    func logBlock(_ item: SessionItem) {
        let chosen = choice(for: item)
        passed.removeAll()
        let seconds = item.target[0].amount
        let left = held?.key == item.key ? max(0, held!.left(at: now)) : 0
        let amount = max(1, Int((Double(seconds) - left).rounded()))
        stopHold()
        let load = !item.levels.isEmpty || item.pace != nil ? chosen.load : 0
        record(SessionEvent(type: "set", item: item.key, n: 0, load: load, amount: amount,
                            incline: item.pace != nil ? chosen.incline : 0))
        choosing = nil
        let gap = restAfter(item)
        if gap > 0 { startRest(gap) }
    }

    /// The rest after an exercise: the timeline's change to the next one, as Timed plays it.
    private func restAfter(_ item: SessionItem) -> Int {
        let timeline = session.timeline
        guard let last = timeline.lastIndex(where: { $0.item == item.key && $0.kind != "change" }),
              timeline.indices.contains(last + 1), timeline[last + 1].kind == "change"
        else { return 0 }
        return timeline[last + 1].seconds
    }

    func answerEffort(_ item: SessionItem, _ value: Int) {
        record(SessionEvent(type: "rir", item: item.key, value: value))
    }

    /// The sets done, in the order they were done: exercises in plan order, then set number.
    var doneSets: [LoggedSet] {
        let place = { (set: LoggedSet) in
            self.session.items.firstIndex { $0.key == set.item } ?? 0
        }
        return session.sets.sorted { (place($0), $0.n) < (place($1), $1.n) }
    }

    func skip(_ item: SessionItem) {
        record(SessionEvent(type: "skip", item: item.key))
        stopHold()
    }

    func swap(_ item: SessionItem) async {
        do {
            let fresh: SessionData = try await api.post(
                "/api/swap", SwapAsked(session: session.id, item: item.key), token: token)
            session = fresh
            outbox.forEach(applyLocally)
            choosing = nil
        } catch Problem.refused(let words) {
            told = ("No swap", words)
        } catch {
            told = ("No connection", "Swapping needs homehub; ⏭ skips without it.")
        }
    }

    // Clocks ------------------------------------------------------------------

    func startRest(_ seconds: Int) {
        rest = Clock(until: now.addingTimeInterval(Double(seconds)), length: Double(seconds))
        keep("rest", rest)
    }

    func startHold(_ item: SessionItem, _ seconds: Int) {
        rest = nil
        held = Clock(key: item.key, until: now.addingTimeInterval(Double(seconds)),
                     length: Double(seconds))
        beeper.play(.on)
        keep("held", held)
    }

    func stopHold() {
        held = nil
        keep("held", held)
        markResumed()
    }

    /// Stop the clocks running, a hold's or a block's and a rest's, and say the workout paused.
    func pauseClock() {
        for which in ["held", "rest"] {
            guard var clock = which == "held" ? held : rest, clock.paused == nil,
                  clock.left(at: now) > 0 else { continue }
            clock.paused = clock.left(at: now)
            if which == "held" { held = clock } else { rest = clock }
            keep(which, clock)
        }
        if !session.paused {
            record(SessionEvent(type: "pause", at: now.timeIntervalSince1970))
        }
    }

    func resumeClock() {
        for which in ["held", "rest"] {
            guard var clock = which == "held" ? held : rest, let left = clock.paused
            else { continue }
            clock.until = now.addingTimeInterval(left)
            clock.paused = nil
            if which == "held" { held = clock } else { rest = clock }
            keep(which, clock)
        }
        markResumed()
    }

    // Guided plays as Timed does: its clock runs from Play, and ⏭ and ⏮ move by parts --------

    /// Play, or pause and play again: the workout's clock, and the hold's or rest's with it.
    func playGuided() {
        guard let going = run else {
            startRun()
            return
        }
        if going.paused != nil {
            resumeRun()
            resumeClock()
        } else {
            pauseRun()
            pauseClock()
        }
    }

    /// The next part: a set done is logged (its rest follows), a rest is cut short, a hold or
    /// a block ends now with what was done, and an effort not given counts as two in reserve.
    /// Looking back at a set, the set after it, then the part under way. Says what it did.
    func nextGuided() -> String? {
        if looking != nil {
            lookForward()
            return nil
        }
        guard let item = current else { return nil }
        if needsEffort(item) {
            answerEffort(item, 2)
            return "Effort: 2 more"
        }
        if held == nil, let clock = rest, clock.left(at: now) > 0 {
            passed.append(.rest(Int(clock.length)))
            rest = nil
            keep("rest", rest)
            return "Rest cut short"
        }
        if item.kind == "cardio" {
            if held?.key == item.key {
                logBlock(item)
                return "Ended \(item.name)"
            }
            passed.append(.skipped(item))
            skip(item)
            return "Skipped \(item.name)"
        }
        let number = sets(of: item).count + 1
        logSet(item)
        return "Logged \(item.name) set \(number)"
    }

    /// What ⏭ went past without logging, newest last: ⏮ goes back to it before looking back at
    /// a set, as it would to a part in Timed. Logging a set clears it.
    enum Passed { case rest(Int), skipped(SessionItem) }
    private(set) var passed: [Passed] = []

    /// Back: the hold, block or rest under way starts again; in its first seconds, or on a set,
    /// back to what ⏭ went past (a rest cut short, an exercise skipped), else the set before is
    /// looked at, never taken away.
    func backGuided() -> String? {
        if looking == nil, let item = current, let clock = held, clock.key == item.key,
           clock.length - clock.left(at: now) >= Self.backAgainSeconds {
            startHold(item, Int(clock.length))
            if clock.paused != nil { held?.paused = clock.length; keep("held", held) }
            return "Started \(item.name) again"
        }
        if looking == nil, held == nil, let clock = rest, clock.left(at: now) > 0,
           clock.length - clock.left(at: now) >= Self.backAgainSeconds {
            startRest(Int(clock.length))
            if clock.paused != nil { rest?.paused = clock.length; keep("rest", rest) }
            return "Rest started again"
        }
        if looking == nil, let last = passed.popLast() {
            stopHold()
            switch last {
            case .rest(let seconds):
                startRest(seconds)
                if run?.paused != nil { rest?.paused = Double(seconds); keep("rest", rest) }
                return "Back to Rest"
            case .skipped(let item):
                record(SessionEvent(type: "unskip", item: item.key))
                rest = nil
                keep("rest", rest)
                return "Back to \(item.name)"
            }
        }
        lookBack()
        return nil
    }

    // Looking back at a set done --------------------------------------------------------

    /// In Guided, a logged set looked at again, by its id; nil while on the part under way.
    private(set) var looking: String?

    var looked: (set: LoggedSet, item: SessionItem)? {
        guard let id = looking, let set = session.sets.first(where: { $0.cid == id }),
              let item = session.items.first(where: { $0.key == set.item }) else { return nil }
        return (set, item)
    }

    private func lookBack() {
        let done = doneSets
        let at = looking.flatMap { id in done.firstIndex { $0.cid == id } } ?? done.count
        guard at > 0 else { return }
        looking = done[at - 1].cid
    }

    private func lookForward() {
        let done = doneSets
        guard let id = looking, let at = done.firstIndex(where: { $0.cid == id }),
              at + 1 < done.count else {
            looking = nil
            return
        }
        looking = done[at + 1].cid
    }

    /// A set looked back at, saved again with new numbers: its effort stays.
    private func relog(_ set: LoggedSet, _ item: SessionItem, _ chosen: Choosing) {
        let effort = state(of: item).rir
        record(SessionEvent(type: "unset", item: item.key, target: set.cid))
        let again = record(SessionEvent(type: "set", item: item.key, n: set.n, load: chosen.load,
                                        amount: chosen.amount, incline: chosen.incline))
        if let effort { record(SessionEvent(type: "rir", item: item.key, value: effort)) }
        looking = again.cid
    }

    /// The timeline's part for a set done: its work part, or a block's first.
    func partPlace(of set: LoggedSet) -> Int? {
        let timeline = session.timeline
        let works = timeline.indices.filter {
            timeline[$0].item == set.item && timeline[$0].kind == "work"
        }
        guard let first = works.first else { return nil }
        return session.items.first { $0.key == set.item }?.kind == "cardio"
            ? first : works[min(set.n, works.count - 1)]
    }

    // ⏮ and ⏭ in either style, each to be taken back for a few seconds ------------------

    enum Move { case back, next }

    /// What a ⏮ or ⏭ did, and how the clocks stood before it, to take it back.
    struct Undoable {
        let words: String
        let until: Date
        let run: Run?
        let held: Clock?
        let rest: Clock?
        let choosing: Choosing?
        let passed: [Passed]
        let events: [SessionEvent]
    }

    private(set) var undoable: Undoable?
    static let undoSeconds = 5.0
    /// The events a move records, gathered while it runs.
    private var recorded: [SessionEvent]?

    func go(_ move: Move) {
        let before = (run: run, held: held, rest: rest, choosing: choosing, passed: passed)
        recorded = []
        let words = switch (move, session.style == "timed") {
        case (.back, true): backPart()
        case (.next, true): skipPart()
        case (.back, false): backGuided()
        case (.next, false): nextGuided()
        }
        let events = recorded ?? []
        recorded = nil
        guard let words else { return }
        undoable = Undoable(words: words, until: now.addingTimeInterval(Self.undoSeconds),
                            run: before.run, held: before.held, rest: before.rest,
                            choosing: before.choosing, passed: before.passed, events: events)
    }

    /// Undo: the clocks as they stood, and what was logged reversed, newest first.
    func takeBack() {
        guard let done = undoable else { return }
        undoable = nil
        for event in done.events.reversed() {
            switch event.type {
            case "set": record(SessionEvent(type: "unset", item: event.item, target: event.cid))
            case "skip": record(SessionEvent(type: "unskip", item: event.item))
            case "unskip": record(SessionEvent(type: "skip", item: event.item))
            case "rir": record(SessionEvent(type: "unrir", item: event.item))
            default: break
            }
        }
        run = done.run
        held = done.held
        rest = done.rest
        choosing = done.choosing
        passed = done.passed
        keep("run", run)
        keep("held", held)
        keep("rest", rest)
        looking = nil
    }

    /// While Guided plays, a hold or a block starts by itself once its rest is over, and is
    /// logged by itself when its time is up.
    private func tickGuided() {
        guard let going = run, going.paused == nil, let item = current, !needsEffort(item),
              item.kind == "cardio" || item.kind == "time" else { return }
        if held?.key != item.key {
            guard (rest?.left(at: now) ?? 0) <= 0 else { return }
            startHold(item, item.kind == "cardio" ? item.target[0].amount
                      : choice(for: item).amount)
        } else if let clock = held, clock.paused == nil, clock.left(at: now) <= 0 {
            if item.kind == "cardio" { logBlock(item) } else { logSet(item) }
        }
    }

    private func markResumed() {
        if session.paused {
            record(SessionEvent(type: "resume", at: Date.now.timeIntervalSince1970))
        }
    }

    // Intervals and the Timed style share the timeline's parts ---------------------

    func parts(of item: SessionItem) -> [TimelinePart] {
        session.timeline.filter { $0.item == item.key && $0.kind != "change" }
    }

    func hasParts(_ item: SessionItem) -> Bool { item.kind == "cardio" && parts(of: item).count > 1 }

    /// Where a run of parts is after so many seconds: the part, its place, what's left of it.
    func partAt(_ parts: [TimelinePart], _ gone: Double) -> (part: TimelinePart, place: Int, left: Double)? {
        var start = 0.0
        for (place, part) in parts.enumerated() {
            if gone < start + Double(part.seconds) {
                return (part, place, start + Double(part.seconds) - gone)
            }
            start += Double(part.seconds)
        }
        return nil
    }

    /// A held block's phase in its intervals, or nil before it starts and after it ends.
    func phase(_ item: SessionItem) -> (part: TimelinePart, place: Int, left: Double)? {
        guard let clock = held, clock.key == item.key, clock.left(at: now) > 0 else { return nil }
        return partAt(parts(of: item), Double(item.target[0].amount) - clock.left(at: now))
    }

    // Timed: the whole workout plays by itself -----------------------------------

    var runSeconds: Double {
        guard let run else { return 0 }
        let paused = run.paused.map { now.timeIntervalSince($0) } ?? 0
        return now.timeIntervalSince(run.start) - run.gap - paused
    }

    var timelineTotal: Int { session.timeline.reduce(0) { $0 + $1.seconds } }
    /// The "Get ready" before the first part: not said in a workout's length (Today's either).
    var readySeconds: Int {
        session.timeline.first.map { $0.label == "Get ready" ? $0.seconds : 0 } ?? 0
    }
    var length: Int { timelineTotal - readySeconds }

    var timedAt: (part: TimelinePart, place: Int, left: Double)? {
        run == nil ? nil : partAt(session.timeline, runSeconds)
    }

    #if DEBUG
    func demoRun(at seconds: Double, live: Bool) {
        run = Run(start: now.addingTimeInterval(-seconds), paused: live ? nil : now)
    }
    #endif

    func startRun() {
        run = Run(start: now)
        keep("run", run)
        beeper.play(.on)
    }

    func pauseRun() {
        guard var going = run else { return }
        going.paused = now
        run = going
        keep("run", run)
        if !session.paused {
            record(SessionEvent(type: "pause", at: now.timeIntervalSince1970))
        }
    }

    func resumeRun() {
        guard var going = run, let since = going.paused else { return }
        going.gap += now.timeIntervalSince(since)
        going.paused = nil
        run = going
        keep("run", run)
        markResumed()
    }

    /// Back to this part's start; already at its start (in its first two seconds), back to the
    /// part before, as a music player's ⏮ does. A part gone back to plays again and keeps the
    /// set it logged: never logged twice. Says what it did.
    func backPart() -> String? {
        guard var going = run, let at = timedAt else { return nil }
        var place = at.place
        var back = Double(at.part.seconds) - at.left  // how far into this part
        if back < Self.backAgainSeconds && place > 0 {
            place -= 1
            back += Double(session.timeline[place].seconds)
        }
        going.gap += back
        going.skipped.removeAll { $0 >= place }
        going.shown = place - 1  // its start sounds again
        run = going
        keep("run", run)
        let part = session.timeline[place]
        let name = part.kind == "work" ? part.name : part.label
        return place == at.place ? "Started \(name) again" : "Back to \(name)"
    }

    static let backAgainSeconds = 2.0

    enum TrackState { case done, now, coming }

    /// Where each part of the timeline stands: Timed by the run's clock, else by its exercise.
    var trackStates: [TrackState] {
        let parts = session.timeline
        if session.style == "timed" {
            guard let at = timedAt else {
                return Array(repeating: run == nil ? .coming : .done, count: parts.count)
            }
            return parts.indices.map { $0 < at.place ? .done : $0 == at.place ? .now : .coming }
        }
        guard let place = guidedPlace else {
            return Array(repeating: current == nil ? .done : .coming, count: parts.count)
        }
        // Looking back at a set: it is the one marked, the part under way left as to come.
        let marked = looked.flatMap { partPlace(of: $0.set) } ?? place
        return parts.indices.map {
            $0 == marked ? .now : $0 < place ? .done : .coming
        }
    }

    /// Guided's one part now: the set to do, the rest after the last one while it runs (the
    /// exercise before's last included), or a block's part (its interval, once under way).
    var guidedPlace: Int? {
        guard let item = current else { return nil }
        let timeline = session.timeline
        let mine = timeline.indices.filter {
            timeline[$0].item == item.key && timeline[$0].kind != "change"
        }
        guard let first = mine.first else { return nil }
        let resting = (rest?.left(at: now) ?? 0) > 0 && held == nil
        // The rest from the exercise before, still running: the part before this one's first.
        let before = { (place: Int) in
            resting && place > 0 && timeline[place - 1].kind != "work" ? place - 1 : place
        }
        if item.kind == "cardio" {
            if hasParts(item), let at = phase(item) { return mine[min(at.place, mine.count - 1)] }
            return before(first)
        }
        let works = mine.filter { timeline[$0].kind == "work" }
        guard !works.isEmpty else { return before(first) }
        let done = sets(of: item).count
        if done == 0 { return before(works[0]) }
        if resting, done > 0, done - 1 < works.count {
            let after = works[done - 1] + 1
            if timeline.indices.contains(after), timeline[after].kind != "work" { return after }
        }
        return works[min(done, works.count - 1)]
    }

    /// To the next part now. A set of reps is done, as Guided's ⏭ has it: moving on early is
    /// finishing early, logged here so Undo takes it back. Anything with its own clock (a hold,
    /// a machine, a timed circuit) is skipped, not logged. Says what it did.
    func skipPart() -> String? {
        guard var going = run, let at = timedAt else { return nil }
        let item = item(of: at.part)
        let done = at.part.log != nil && (item.map { counted($0) } ?? false)
        if !done { going.skipped.append(at.place) }
        going.gap -= at.left
        run = going
        keep("run", run)
        if done {
            logEnded(at.place + 1)
            return "Done: \(at.part.name)"
        }
        return "Skipped \(at.part.kind == "work" ? at.part.name : at.part.label)"
    }

    /// Whether a set is counted in reps, not timed: ended early, it was still done.
    private func counted(_ item: SessionItem) -> Bool {
        (item.kind == "load" || item.kind == "reps") && (item.timed ?? 0) == 0
    }

    /// Every part that has ended is logged once: after a sleep or a relaunch too. As planned,
    /// unless the steppers changed it for this set (or, on a machine, this block).
    private func logEnded(_ place: Int) {
        for (number, part) in session.timeline.prefix(place).enumerated() {
            guard let log = part.log, !(run?.skipped.contains(number) ?? false),
                  let item = item(of: part),
                  !sets(of: item).contains(where: { $0.n == log.n }) else { continue }
            var load = log.load, amount = log.amount, incline = log.incline
            let id = item.kind == "cardio" ? item.key : "\(item.key)-\(sets(of: item).count)"
            if let chosen = choosing, chosen.id == id {
                load = chosen.load
                if item.kind == "cardio" { incline = chosen.incline }
                if item.kind == "load" || item.kind == "reps" { amount = chosen.amount }
                choosing = nil
            }
            record(SessionEvent(type: "set", item: item.key, n: log.n, load: load,
                                amount: amount, incline: incline))
            if log.last && item.kind != "cardio" && !asksEffort(item) && state(of: item).rir == nil {
                record(SessionEvent(type: "rir", item: item.key, value: 2))
            }
        }
    }

    /// An effort whose rest ran out unanswered counts as two in reserve, as Guided's ⏭ has it.
    /// At the workout's end it waits for the finish, which asks it.
    private func settleEfforts(_ place: Int) {
        let timeline = session.timeline
        for (number, part) in timeline.prefix(place).enumerated() where part.log?.last == true {
            guard let item = item(of: part), asksEffort(item), needsEffort(item) else { continue }
            let over = timeline[(number + 1)...].firstIndex { $0.kind == "work" } ?? timeline.count
            if place >= over {
                record(SessionEvent(type: "rir", item: item.key, value: 2))
            }
        }
    }

    // Each tenth of a second: the clocks, their sounds, and Timed's logging -------------

    private func tick() {
        now = .now
        if let done = undoable, now >= done.until { undoable = nil }
        if session.style == "timed" {
            tickTimed()
            return
        }
        tickGuided()
        if let item = current, hasParts(item), var clock = held, clock.key == item.key,
           let at = phase(item) {
            if clock.part != at.place {
                if clock.part != nil { beeper.play(at.part.kind == "work" ? .on : .off) }
                clock.part = at.place
                clock.ticked = 0
            }
            if clock.paused == nil { countDown(&clock, at.left) }
            held = clock
        }
        for which in ["held", "rest"] {
            guard var clock = which == "held" ? held : rest else { continue }
            let left = clock.left(at: now)
            if left > 0, clock.paused == nil, which == "rest" || !(current.map(hasParts) ?? false) {
                countDown(&clock, left)
            }
            if left <= 0, !clock.rung {
                clock.rung = true
                beeper.play(.end)
            }
            if which == "held" { held = clock } else { rest = clock }
            if clock.rung { keep(which, clock) }
        }
    }

    private func tickTimed() {
        guard var going = run else { return }
        let at = timedAt
        logEnded(at?.place ?? session.timeline.count)
        if let at { settleEfforts(at.place) }
        let place = at?.place ?? session.timeline.count
        if place != going.shown {
            if going.shown >= 0 {
                beeper.play(at == nil ? .end : at!.part.kind == "work" ? .on : .off)
            }
            going.shown = place
            going.ticked = 0
        }
        if let at, going.paused == nil {
            let second = Int(at.left.rounded(.up))
            if Double(second) <= Self.lastSeconds, second > 0, going.ticked != second {
                going.ticked = second
                beeper.play(.tick)
            }
        }
        if going != run { run = going }
    }

    /// A tick for each of the last three seconds.
    private func countDown(_ clock: inout Clock, _ left: Double) {
        let second = Int(left.rounded(.up))
        if Double(second) <= Self.lastSeconds, second > 0, clock.ticked != second {
            clock.ticked = second
            beeper.play(.tick)
        }
    }

    // Finishing and leaving --------------------------------------------------------

    /// All done shows: the rising chime, once, after any sound still playing, while the
    /// player is on screen to let it ring out.
    func celebrate() {
        guard !celebrated, !session.sets.isEmpty else { return }
        celebrated = true
        beeper.play(.done, after: true)
    }

    private var celebrated = false

    /// Finish: what's done goes to homehub (nothing done: the session goes).
    func finish() async {
        if session.sets.isEmpty {
            await discard()
            return
        }
        for item in effortsUnanswered {
            record(SessionEvent(type: "rir", item: item.key, value: 2))
        }
        record(SessionEvent(type: "finish"))
        for _ in 0..<5 where !outbox.isEmpty {
            await send()
            if !outbox.isEmpty { try? await Task.sleep(for: .milliseconds(800)) }
        }
        if !outbox.isEmpty {
            told = ("Not sent yet", "Your sets are safe on this phone. Stay near the Wi-Fi.")
            return
        }
        beeper.linger()
        forget()
        leave()
    }

    /// Pause: the clock stops and the session waits for later.
    func pauseAndLeave() async {
        pauseClock()
        if run != nil { pauseRun() }
        await send()
        leave()
    }

    func discard() async {
        do {
            let _: Nothing = try await api.post("/api/discard", SessionOnly(session: session.id),
                                                token: token)
            forget()
            leave()
        } catch {
            told = ("No connection", "Discarding needs homehub.")
        }
    }
}
