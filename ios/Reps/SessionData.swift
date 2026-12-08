import Foundation

/// /api/session: the workout under way.
nonisolated struct SessionData: Decodable {
    let id: Int
    let title: String
    var items: [SessionItem]
    var sets: [LoggedSet]
    var states: [String: ItemState]
    var paused: Bool
    let style: String  // guided or timed
    let timeline: [TimelinePart]
    let sounds: String  // loud, quiet or off
    let awake: Bool
}

extension SessionData {
    /// The same workout, played another way: for the demo's screenshots.
    func styled(_ style: String) -> SessionData {
        SessionData(id: id, title: title, items: items, sets: sets, states: states,
                    paused: paused, style: style, timeline: timeline, sounds: sounds,
                    awake: awake)
    }
}

nonisolated struct SessionItem: Decodable, Identifiable {
    let key: String
    let name: String
    let kind: String  // load, reps, time or cardio
    let sets: [[Double]]  // [load, reps or seconds]
    let rest: Int
    let perSide: Bool?
    let dumbbells: Int?
    let why: String?
    let cue: String?
    let last: String?
    let work: Int?
    let off: Int?
    let incline: Double?
    let timed: Int?
    let loads: [Double]
    let swappable: Bool
    let tone: String
    let levels: [String]
    let pace: PaceSteps?
    let how: HowTo?

    var id: String { key }
    var target: [(load: Double, amount: Int)] { sets.map { ($0[0], Int($0[1])) } }
    var intervals: Bool { (work ?? 0) > 0 }
}

nonisolated struct PaceSteps: Decodable {
    let unit: String  // watts or speed
    let loads: [Double]
    let steepest: [Double]?
}

nonisolated struct HowTo: Decodable {
    let steps: [String]
    let watch: String
    let photos: [String]
}

nonisolated struct LoggedSet: Codable, Equatable {
    let cid: String
    let item: String
    let n: Int
    let load: Double
    let amount: Int
    var incline: Double? = nil
}

nonisolated struct ItemState: Codable, Equatable {
    var rir: Int?
    var skipped: Int?
    var hurt: Int?
}

nonisolated struct TimelinePart: Decodable {
    let item: String
    let kind: String  // change, work or rest
    let label: String
    let name: String
    let seconds: Int
    let detail: String
    let count: String
    let log: PartLog?
    let setting: PartSetting?  // a step of a stretch on one machine: its own speed and incline
    let hard: Bool?  // hard work: Current turns red
}

nonisolated struct PartSetting: Decodable {
    let load: Double
    let incline: Double
}

nonisolated struct PartLog: Decodable {
    let n: Int
    let load: Double
    let amount: Int
    let incline: Double
    let last: Bool
}

/// One change made on the phone, kept here first and then sent; homehub counts each once.
nonisolated struct SessionEvent: Codable, Equatable {
    var cid = SessionEvent.newID()
    let type: String  // set, unset, rir, unrir, skip, unskip, hurt, pause, resume, finish
    var item: String?
    var n: Int?
    var load: Double?
    var amount: Int?
    var incline: Double?
    var value: Int?
    var target: String?
    var at: Double?

    static func newID() -> String {
        (0..<12).map { _ in String(format: "%02x", UInt8.random(in: 0...255)) }.joined()
    }
}

nonisolated struct EventBatch: Encodable {
    let session: Int
    let events: [SessionEvent]
}

nonisolated struct Kept: Decodable {
    let kept: [String]
}

nonisolated struct SessionOnly: Encodable {
    let session: Int
}

nonisolated struct SwapAsked: Encodable {
    let session: Int
    let item: String
}
