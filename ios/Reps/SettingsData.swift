import Foundation

/// /api/settings: each setting's value and its choices. Saving an area sends its values back;
/// reps checks them as first-time setup's (all saved, or none).
nonisolated struct SettingsData: Decodable, Equatable {
    var values: Values
    let choices: Choices
    let topBpm: Int
}

nonisolated struct Values: Codable, Equatable {
    var goals: [String]
    var reps: Int
    var hold: Bool
    var days: [Int]
    var minutes: Int
    var dayMinutes: [String: Int]
    var warmUp: Int
    var intervals: Bool
    var experience: String
    var bodyKg: Double?
    var avoid: [String]
    var hurts: [String]
    var libraries: [String]
    var sounds: String
    var rest: Int
    var awake: Bool
    var maxHr: Int
    var born: Int?  // year; 0, not set
    var sex: String?  // for calories: female, male, or ""
    var equipment: [String]
    var style: String
    var makes: [String: String]?  // each machine's make, where said: "Concept2 RowErg"
}

nonisolated struct Choices: Decodable, Equatable {
    let coachReps: String?  // what "Coach's choice" means for their goals: "6–12"
    let goals: [Choice]
    let reps: [Int]
    let days: [String]
    let minutes: [Int]
    let warmUp: [Choice]
    let experience: [Choice]
    let avoid: [Choice]
    let hurts: [Choice]
    let libraries: [Choice]
    let sounds: [Choice]
    let rest: [Choice]
    let style: [Choice]
    let equipment: [Choice]
    let sex: [Choice]?
}

/// A choice as reps sends it: [key, words] or [key, name, about]; a key may be a number.
nonisolated struct Choice: Decodable, Equatable, Hashable {
    let key: String
    let words: String
    var about = ""

    init(from decoder: Decoder) throws {
        var list = try decoder.unkeyedContainer()
        if let number = try? list.decode(Int.self) {
            key = String(number)
        } else {
            key = try list.decode(String.self)
        }
        words = try list.decode(String.self)
        about = (try? list.decode(String.self)) ?? ""
    }

    var number: Int { Int(key) ?? 0 }
}

/// What each area saves: its own settings.
nonisolated struct CoachSaved: Encodable {
    let goals: [String], reps: Int, hold: Bool, days: [Int], minutes: Int
    let dayMinutes: [String: Int], warmUp: Int, intervals: Bool, experience: String
    let bodyKg: String, avoid: [String], hurts: [String], libraries: [String]

    init(_ given: Values) {
        goals = given.goals; reps = given.reps; hold = given.hold; days = given.days
        minutes = given.minutes; dayMinutes = given.dayMinutes; warmUp = given.warmUp
        intervals = given.intervals; experience = given.experience
        bodyKg = given.bodyKg.map { $0.formatted() } ?? ""  // kept as stored: nothing asks it
        avoid = given.avoid; hurts = given.hurts; libraries = given.libraries
    }
}

nonisolated struct WorkoutSaved: Encodable {
    let sounds: String, rest: Int, awake: Bool, maxHr: String
    let bodyLb: String, born: String, sex: String
}

nonisolated struct EquipmentSaved: Encodable {
    let equipment: [String]
    let makes: [String: String]
}
