import Foundation

/// /api/me: who is signed in, and how they like a workout to play.
nonisolated struct Me: Decodable, Equatable {
    let person: String
    let version: String
    let api: Int
    let style: String
    let sounds: String
    let rest: Int
    let awake: Bool
    let maxHr: Int
}

/// /api/today: the plan Today shows, and where it came from.
nonisolated struct Today: Decodable, Equatable {
    let source: String  // coach, saved, generated or class
    let asParts: Bool?  // a class, or a described workout: listed part by part, played Timed
    var byParts: Bool { asParts ?? (source == "class") }
    let seconds: Int?  // its true length, as the player counts it
    let workout: SavedWorkout?
    let plan: Plan
    let timeline: [Part]
    let shown: [Shown]  // each item as a list says it
    let parts: [PartShown]  // each part as a list says it (a class, or a workout of parts)
    let view: String  // list or timed
    let style: String  // how it plays, as last chosen: guided or timed
    let minutes: [Int]  // the least and most the coach's plan may be set to
    let active: Bool
    let made: Bool  // made today (generated or described): Today offers to keep it
    let doneThisWeek: Int
    let todayKcal: Int?  // today's calories, roughly; none without readings

    /// Each item with how a list shows it.
    var rows: [(item: Item, shown: Shown)] { Array(zip(plan.items, shown)) }
    /// Whether it has a weight to set: what Adjust offers.
    var lifts: Bool { plan.items.contains { $0.kind == "load" } }
}

nonisolated struct SavedWorkout: Decodable, Equatable {
    let id: Int
    let name: String
    let counts: Bool
}

nonisolated struct Plan: Decodable, Equatable {
    let kind: String
    let title: String
    let minutes: Int
    let items: [Item]
}

/// One exercise or block, as the coach prescribed it.
nonisolated struct Item: Decodable, Equatable, Identifiable {
    let key: String
    let name: String
    let kind: String  // load, reps, time or cardio
    let sets: [[Double]]  // [load, reps or seconds]
    let rest: Int
    let perSide: Bool
    let dumbbells: Int
    let why: String
    let cue: String

    var id: String { key }

    /// What it's done with: "10 lb", "Each side", or nothing.
    var load: String {
        guard kind == "load", let first = sets.first, first[0] > 0 else {
            return perSide ? "Each side" : ""
        }
        return "\(first[0].formatted()) lb"
    }

    /// The sets in a few characters: "3×8", "9 8 8", "3×30 s" or "20 min".
    var amounts: String {
        let each = sets.map { Int($0[1]) }
        if kind == "cardio" {
            return "\(each.reduce(0, +) / 60) min"
        }
        let unit = kind == "time" ? " s" : ""
        if let first = each.first, each.allSatisfy({ $0 == first }), each.count > 1 {
            return "\(each.count)×\(first)\(unit)"
        }
        return each.map(String.init).joined(separator: " ") + unit
    }
}

/// An item as a list shows it: its load line, its sets, its icon and stage colour.
nonisolated struct Shown: Decodable, Equatable {
    let load: String
    let amount: String
    let icon: String
    let tone: String
    let how: Bool
}

/// A part of the timeline as a list shows it.
nonisolated struct PartShown: Decodable, Equatable {
    let kind: String  // work or rest
    let name: String
    let under: String
    let time: String
    let icon: String
    let tone: String
    let key: String?  // what it is, for its how-to
    let how: Bool?  // whether it has one to open
}

/// One step of the timeline Timed plays: getting ready, a set, a rest, a part of a class.
nonisolated struct Part: Decodable, Equatable {
    let item: String
    let kind: String  // change, work or rest
    let label: String
    let name: String
    let seconds: Int
    let detail: String
    let count: String
}

nonisolated struct SignIn: Encodable {
    let user: String
    let password: String
}

nonisolated struct Token: Decodable {
    let token: String
    let person: String
}

nonisolated struct Start: Encodable {
    let minutes: Int?
    let style: String  // guided or timed: how it plays, chosen on Today
}

nonisolated struct Beat: Encodable {
    let bpm: Int
}

/// What homehub says to a reading: whether a workout is still under way, and the calories it
/// has come to (none without weight, year born and sex).
nonisolated struct HeartSent: Decodable {
    let active: Bool
    let kcal: Int?
}

/// /api/change: what today could be.
nonisolated struct ChangeData: Decodable, Equatable {
    let today: TodayChoice
    let chosen: String  // "coach", "workout-<id>", "class-<key>", or "made"
    let classes: [ClassRow]
    let workouts: [SavedRow]
    let create: CreateChoices
}

nonisolated struct TodayChoice: Decodable, Equatable {
    let source: String
    let title: String
    let minutes: Int
}

nonisolated struct ClassRow: Decodable, Equatable, Identifiable {
    let key: String
    let name: String
    let about: String
    let minutes: Int
    let machines: [String]
    let icon: String
    let tone: String

    var id: String { key }
}

nonisolated struct SavedRow: Decodable, Equatable, Identifiable {
    let id: Int
    let name: String
    let minutes: Int
    let about: String
    let ready: Bool
}

nonisolated struct CreateChoices: Decodable, Equatable {
    let focuses: [Choice]
    let efforts: [Choice]
    let minutes: [Int]
    let formats: [Choice]
    let machines: [Choice]
    let styles: [Choice]
    let areas: [Choice]
    let cardio: [Choice]
    let classes: [Choice]
    let classInfo: [ClassInfo]
}

/// What a class takes in Create: the machines it suits that you have (one, or any in turn if
/// mixed); a body area if it chooses.
nonisolated struct ClassInfo: Decodable, Equatable {
    let key: String
    let name: String
    let kind: String
    let about: String
    let mixed: Bool
    let minutes: Int  // as written, for this person
    let machines: [String]
    let chooses: Bool
}

nonisolated struct PickSaved: Encodable {
    let workout: Int?

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(workout, forKey: .workout)  // null: back to the coach's
    }

    enum CodingKeys: String, CodingKey { case workout }
}

nonisolated struct PickClass: Encodable {
    let `class`: String
    let minutes: Int
    let effort: String
    let area: String
    let cardio: [String]
    var keep = false  // from Workouts: saved, and today left as it is
}

nonisolated struct CreateWorkout: Encodable {
    let focus: String
    let minutes: Int
    let effort: String
    let format: String
    let machine: String
    let style: String
    var keep = false
}

nonisolated struct Words: Encodable {
    let words: String
    var keep = false
}

nonisolated struct Said: Decodable {
    let said: String?
}
